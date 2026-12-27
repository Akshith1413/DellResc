"""Ask the live sandbox the questions its docs leave open.

Prints raw status codes and bodies, so docs/tms-notes.md can quote real behaviour.
Uses only the standard library: run it before anything else is installed.
"""
import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

env = dict(
    line.split("=", 1)
    for line in Path(__file__).resolve().parent.parent.joinpath(".env").read_text().splitlines()
    if "=" in line
)
BASE, KEY = env["TMS_BASE_URL"], env["TMS_API_KEY"]
IST = timezone(timedelta(hours=5, minutes=30))
last = 0.0


def call(method, path, body=None, idem=None, retry=True, quiet=False):
    global last
    for _ in range(8):
        time.sleep(max(0, 2.05 - (time.time() - last)))
        last = time.time()
        headers = {"Authorization": f"Bearer {KEY}", "Content-Type": "application/json",
                   "User-Agent": "pilot-probe"}
        if idem:
            headers["Idempotency-Key"] = idem
        req = urllib.request.Request(
            BASE + path, method=method, headers=headers,
            data=json.dumps(body).encode() if body is not None else None)
        t = time.time()
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                status, text, hdr = r.status, r.read().decode(), r.headers
        except urllib.error.HTTPError as e:
            status, text, hdr = e.code, e.read().decode(), e.headers
        except Exception as e:  # dropped connections are part of what we are here to see
            status, text, hdr = 0, repr(e), {}
        extra = {k: v for k, v in dict(hdr).items() if "ratelimit" in k.lower() or k.lower() == "retry-after"}
        if not quiet or status >= 500 or status == 0:
            print(f"{method} {path} {json.dumps(body) if body else ''} idem={idem} -> {status} "
                  f"{time.time() - t:.1f}s {extra or ''}\n    {text[:700]}", flush=True)
        if retry and (status == 0 or status >= 500 or status == 429):
            time.sleep(float(extra.get("Retry-After", extra.get("retry-after", 1))))
            continue
        break
    try:
        return status, json.loads(text)
    except ValueError:
        return status, text


def fresh(reason, language="en"):
    _, d = call("POST", "/v1/sandbox/ndr",
                {"reason_code": reason, "language": language, "customer_name": "Test Person"})
    d = d.get("ndr", d)
    return d["awb"]


def day(n):
    d = datetime.now(IST) + timedelta(days=n)
    return d.strftime("%Y-%m-%d"), d.strftime("%a")


run = str(int(time.time()))
print("now IST", datetime.now(IST), "| next days", [day(i) for i in range(5)])

print("\n## list and shipment shape")
s, page = call("GET", "/v1/ndr?status=open&page=1&per_page=2")
s, page = call("GET", "/v1/ndr?status=open&page=1&per_page=200", quiet=True)
print({k: (v if not isinstance(v, list) else f"{len(v)} rows") for k, v in page.items()})

a = fresh("CUSTOMER_NOT_REACHABLE")
call("GET", f"/v1/shipments/{a}")
call("GET", f"/v1/ndr?awb={a}")

print("\n## re-attempt validation")
for off in range(5):
    d, name = day(off)
    x = fresh("CUSTOMER_NOT_REACHABLE")
    print("  day", off, name)
    call("POST", f"/v1/shipments/{x}/reattempt", {"date": d, "slot": "morning"}, idem=f"{run}-d{off}")
call("POST", f"/v1/shipments/{a}/reattempt", {"date": day(1)[0], "slot": "night"}, idem=f"{run}-bad")

print("\n## idempotency")
good = {"date": day(1)[0], "slot": "evening"}
call("POST", f"/v1/shipments/{a}/reattempt", good, idem=f"{run}-k1")
call("POST", f"/v1/shipments/{a}/reattempt", good, idem=f"{run}-k1")
call("POST", f"/v1/shipments/{a}/reattempt", {**good, "slot": "morning"}, idem=f"{run}-k1")
print("  different key: replaced, rejected or double booked?")
call("POST", f"/v1/shipments/{a}/reattempt", {**good, "slot": "morning"}, idem=f"{run}-k2")
call("GET", f"/v1/shipments/{a}")
call("GET", f"/v1/ndr?awb={a}")

print("\n## address")
b = fresh("ADDRESS_ISSUE")
for pin in ("11001", "110016", "999999", "400021", "560038"):
    call("GET", f"/v1/pincodes/{pin}")
addr = {"line1": "Flat 1, Test House", "landmark": "Test Park", "city": "Delhi", "pincode": "999999"}
call("POST", f"/v1/shipments/{b}/address", addr, idem=f"{run}-a1")
call("POST", f"/v1/shipments/{b}/address", {**addr, "pincode": "110016"}, idem=f"{run}-a2")
call("POST", f"/v1/shipments/{b}/reattempt", good, idem=f"{run}-a3")
call("GET", f"/v1/shipments/{b}")

print("\n## prepaid, rto, opt-out")
c = fresh("COD_NOT_READY", "hi")
call("POST", f"/v1/shipments/{c}/payment-mode", {"mode": "prepaid"}, idem=f"{run}-p1")
call("POST", f"/v1/shipments/{c}/reattempt", good, idem=f"{run}-p2")
call("GET", f"/v1/shipments/{c}")
r = fresh("CUSTOMER_REFUSED", "ta")
call("POST", f"/v1/shipments/{r}/rto", {"reason": "customer_refused"}, idem=f"{run}-r1")
call("POST", f"/v1/shipments/{r}/reattempt", good, idem=f"{run}-r2")
call("GET", f"/v1/shipments/{r}")
o = fresh("CUSTOMER_NOT_REACHABLE", "ta")
call("POST", f"/v1/shipments/{o}/opt-out", {}, idem=f"{run}-o1")
call("POST", f"/v1/shipments/{o}/reattempt", good, idem=f"{run}-o2")
call("GET", f"/v1/shipments/{o}")
call("GET", "/v1/shipments/NOPE")
