"""An in-memory TMS that behaves like the sandbox we probed, and can be told to misbehave.

Used by the tests, by replay (which must never touch real shipments) and by the lab's fault switch.
"""
import json
import random
import threading
import uuid
from datetime import UTC, date, datetime, timedelta

import httpx

from .. import clock


class FakeTms(httpx.BaseTransport):
    def __init__(self, faults: list[str] | None = None, fault_rate: float = 0.0, seed: int = 0):
        self.shipments: dict[str, dict] = {}
        self.ndrs: dict[str, dict] = {}
        self.replies: dict[str, tuple[int, dict]] = {}
        self.calls: list[tuple[str, str]] = []
        self.faults = list(faults or [])  # consumed one per write: lost | error | ok
        self.fault_rate, self.random = fault_rate, random.Random(seed)
        self.unserviceable = {"999999", "799001"}
        self._lock = threading.RLock()

    def add(self, reason="CUSTOMER_NOT_REACHABLE", awb=None, language="en", city="Mumbai", pincode="400013",
            brand="Wakefit", phone="9167021521", name="Kavya Sharma", line1="108, Civil Lines",
            remark="Phone switched off, no answer at door", attempt_no=1) -> str:
        awb = awb or "DLVT" + uuid.uuid4().hex[:8].upper()
        at = datetime.now(UTC).isoformat()
        address = {"line1": line1, "city": city, "pincode": pincode}
        self.ndrs[awb] = {
            "ndr_id": "NDR" + awb, "awb": awb, "brand": brand, "reason_code": reason, "courier_remark": remark,
            "attempt_no": attempt_no, "attempted_at": at, "payment_mode": "COD", "cod_amount": 399,
            "customer": {"name": name, "phone": phone, "preferred_language": language},
            "address": address, "items": [{"sku": "SKU8413", "name": "Kurta", "qty": 1}], "status": "open"}
        self.shipments[awb] = {
            "awb": awb, "brand": brand, "status": "NDR", "payment_mode": "COD", "cod_amount": 399,
            "address": dict(address), "next_attempt": None, "opted_out": False, "payment_link": None,
            "timeline": [{"at": at, "event": "DELIVERY_FAILED", "detail": reason}]}
        return awb

    def events(self, awb: str, name: str) -> list[dict]:
        return [e for e in self.shipments[awb]["timeline"] if e["event"] == name]

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        with self._lock:
            path, method = request.url.path, request.method
            self.calls.append((method, path))
            fault = "ok"
            if method == "POST" and self.faults:
                fault = self.faults.pop(0)
            elif self.fault_rate and self.random.random() < self.fault_rate:
                fault = self.random.choice(["error", "lost", "limit"] if method == "POST" else ["error", "limit"])
            if fault == "limit":
                return httpx.Response(429, headers={"Retry-After": "0"}, json={"error": {"code": "RATE_LIMITED"}})
            if fault == "error":
                return httpx.Response(500, json={"error": {"code": "INTERNAL"}})
            status, body = self._write(request, path) if method == "POST" else self._read(request, path)
            if fault == "lost":
                raise httpx.ReadTimeout("response lost", request=request)
            return httpx.Response(status, json=body)

    def _read(self, request, path):
        parts = path.strip("/").split("/")
        if parts[1] == "pincodes":
            valid = len(parts[2]) == 6 and parts[2].isdigit() and parts[2][0] != "0"
            return 200, {"pincode": parts[2], "valid": valid,
                         "serviceable": valid and parts[2] not in self.unserviceable}
        if parts[1] == "shipments":
            ship = self.shipments.get(parts[2])
            return (200, json.loads(json.dumps(ship))) if ship else (404, {"error": {"code": "NOT_FOUND"}})
        q = request.url.params
        rows = [n for n in self.ndrs.values() if q.get("awb") in (None, n["awb"])
                and q.get("status") in (None, n["status"])]
        page, size = int(q.get("page", 1)), min(int(q.get("per_page", 50)), 50)
        more = len(rows) > page * size
        return 200, {"data": rows[(page - 1) * size:page * size], "page": page, "per_page": size,
                     "total": len(rows), "next_page": page + 1 if more else None}

    def _write(self, request, path):
        if path == "/v1/sandbox/ndr":
            want = json.loads(request.content)
            return 201, self.ndrs[self.add(want["reason_code"], language=want.get("language"))]
        _, _, awb, verb = path.strip("/").split("/")
        body = json.loads(request.content or b"{}")
        key = request.headers.get("Idempotency-Key")
        if key and key in self.replies:
            return self.replies[key]
        reply = self._apply(awb, verb, body)
        if key and reply[0] == 200:
            self.replies[key] = reply
        return reply

    def _apply(self, awb, verb, body):
        ship = self.shipments.get(awb)
        if not ship:
            return 404, {"error": {"code": "NOT_FOUND"}}

        def refuse(code, status=422):
            return status, {"error": {"code": code, "message": code}}

        def log(event, detail=""):
            ship["timeline"].append({"at": datetime.now(UTC).isoformat(), "event": event, "detail": detail})

        if ship["opted_out"] and verb != "opt-out":
            return refuse("OPTED_OUT", 409)
        if verb == "reattempt":
            day, today = date.fromisoformat(body["date"]), clock.now().date()
            if not today <= day <= today + timedelta(days=3):
                return refuse("BAD_DATE")
            if day.weekday() == 6:
                return refuse("SUNDAY")
            if body["slot"] not in ("morning", "afternoon", "evening"):
                return refuse("BAD_SLOT")
            ship.update(status="REATTEMPT_SCHEDULED", next_attempt={"date": body["date"], "slot": body["slot"]})
            self.ndrs[awb]["status"] = "closed"
            log("REATTEMPT_SCHEDULED", f"{body['date']} {body['slot']}")
        elif verb == "address":
            if len(body["pincode"]) != 6 or body["pincode"] in self.unserviceable:
                return refuse("NOT_SERVICEABLE")
            ship["address"] = {k: body.get(k) for k in ("line1", "landmark", "city", "pincode")}
            log("ADDRESS_UPDATED", f"{body['line1']}, {body['pincode']}")
        elif verb == "payment-mode":
            ship.update(payment_mode="PREPAID_PENDING", payment_link=f"https://pay.dellivery.example/{awb}")
            log("PAYMENT_LINK_SENT", ship["payment_link"])
        elif verb == "rto":
            ship.update(status="RTO_CONFIRMED", next_attempt=None)
            log("RTO_CONFIRMED", body.get("reason", ""))
        elif verb == "opt-out":
            ship["opted_out"] = True
            log("CUSTOMER_OPTED_OUT")
        return 200, {k: v for k, v in json.loads(json.dumps(ship)).items() if k not in ("timeline", "brand")}


def fake_client(fake: FakeTms, key: str = "test-key"):
    from .client import TmsClient
    from .quota import Quota
    return TmsClient(key, base_url="http://tms.test", transport=fake, quota=Quota(10_000), backoff=0.001)
