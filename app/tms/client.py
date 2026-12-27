"""Talks to the Dellivery TMS. Reads are retried here; writes are retried by the ledger,
because only the ledger knows whether repeating one is safe."""
import random
import time
from collections.abc import Iterator

import httpx

from .. import config
from ..db import digest
from .quota import BACKGROUND, CUSTOMER, quota_for


class TmsUnavailable(Exception):
    """No usable answer. For a write, this means the outcome is unknown, not that it failed."""


class TmsRejected(Exception):
    def __init__(self, status: int, code: str, message: str = ""):
        super().__init__(f"{status} {code}")
        self.status, self.code, self.message = status, code, message


class TmsClient:
    def __init__(self, api_key: str, base_url: str | None = None, transport: httpx.BaseTransport | None = None,
                 quota=None, backoff: float = 0.5):
        self.tenant = digest(api_key)[:16]
        self.quota = quota or quota_for(self.tenant, config.TMS_RATE_PER_MINUTE)
        self.backoff = backoff
        self.lose_next: set[str] = set()  # the lab's fault switch: AWBs whose next write reply vanishes
        self._http = httpx.Client(
            base_url=base_url or config.TMS_BASE_URL, transport=transport, timeout=config.TMS_TIMEOUT,
            headers={"Authorization": f"Bearer {api_key}", "User-Agent": "ndr-rescue/1.0"})

    def send(self, method: str, path: str, *, priority: int = CUSTOMER, body: dict | None = None,
             key: str | None = None, params: dict | None = None, wait: float | None = None) -> dict:
        """One attempt. A 429 means the server did nothing, so it is waited out here and repeated."""
        deadline = None if wait is None else time.monotonic() + wait
        while True:
            left = None if deadline is None else deadline - time.monotonic()
            if (left is not None and left <= 0) or not self.quota.take(priority, left):
                raise TmsUnavailable("no quota before the deadline")
            try:
                r = self._http.request(method, path, json=body, params=params,
                                       headers={"Idempotency-Key": key} if key else None)
            except httpx.HTTPError as e:
                raise TmsUnavailable(type(e).__name__) from e
            if method == "POST" and r.status_code < 400 and self.lose_next:
                awb = path.split("/")[3]
                if awb in self.lose_next:
                    self.lose_next.discard(awb)
                    time.sleep(4)  # a lost reply looks like a timeout, not like an instant error
                    raise TmsUnavailable("reply lost by the fault switch")
            if r.status_code == 429:
                self.quota.pause(_retry_after(r))
                continue
            if r.status_code >= 500:
                raise TmsUnavailable(f"HTTP {r.status_code}")
            try:
                data = r.json()
            except ValueError as e:
                raise TmsUnavailable("unreadable response") from e
            if r.status_code >= 400:
                err = data.get("error") if isinstance(data, dict) else None
                err = err if isinstance(err, dict) else {"code": str(err or "ERROR")}
                raise TmsRejected(r.status_code, err.get("code", "ERROR"), err.get("message", ""))
            return data

    def read(self, path: str, *, params: dict | None = None, priority: int = CUSTOMER, tries: int = 6,
             wait: float | None = None) -> dict:
        for attempt in range(tries):
            try:
                return self.send("GET", path, params=params, priority=priority, wait=wait)
            except TmsUnavailable:
                if attempt == tries - 1:
                    raise
                self.pause_before_retry(attempt)
        raise AssertionError("unreachable")

    def pause_before_retry(self, attempt: int) -> None:
        time.sleep(random.uniform(0.5, 1.0) * min(self.backoff * 2 ** attempt, 8))

    def shipment(self, awb: str, priority: int = CUSTOMER) -> dict:
        return self.read(f"/v1/shipments/{awb}", priority=priority)

    def ndr(self, awb: str) -> dict | None:
        rows = self.read("/v1/ndr", params={"awb": awb}).get("data") or []
        return next((r for r in rows if r.get("awb") == awb), None)

    def open_ndrs(self, priority: int = BACKGROUND) -> Iterator[dict]:
        """Every open NDR once, even if rows shift between pages while we read."""
        page, seen = 1, set()
        while page:
            data = self.read("/v1/ndr", params={"status": "open", "page": page, "per_page": 50},
                             priority=priority)
            for row in data.get("data", []):
                if row["ndr_id"] not in seen:
                    seen.add(row["ndr_id"])
                    yield row
            following = data.get("next_page")
            page = following if following and following > page else None

    def pincode(self, pincode: str) -> dict:
        cached = _pincodes.get(pincode)
        if cached and time.monotonic() - cached[0] < 6 * 3600:
            return cached[1]
        data = self.read(f"/v1/pincodes/{pincode}")
        _pincodes[pincode] = (time.monotonic(), data)
        return data


_pincodes: dict[str, tuple[float, dict]] = {}


def _retry_after(r: httpx.Response) -> float:
    try:
        return min(max(float(r.headers.get("Retry-After", 2)), 0.05), 60)
    except ValueError:
        return 2.0
