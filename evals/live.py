"""Black-box check against the real TMS sandbox, the way the graders will do it: only the two hooks, then the TMS.

    uv run python -m evals.live --app http://127.0.0.1:8000
"""
import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import httpx

from app import clock, config

NR, AD, FU, CO, RE = ("CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "FUTURE_DELIVERY_REQUESTED", "COD_NOT_READY", "CUSTOMER_REFUSED")
CASES = [
    ("English, new slot", NR, "en", ["tomorrow evening please", "yes"], "slot"),
    ("Hinglish, new slot", FU, "hi", ["kal shaam ko bhej do", "haan"], "slot"),
    ("Hindi, new slot", NR, "hi", ["कल शाम को", "हाँ"], "slot"),
    ("Tamil, new slot", FU, "ta", ["நாளை மாலை", "ஆம்"], "slot"),
    ("English, address with a bad pincode", AD, "en", 
     ["Flat 302, Shanti Apartments, near SBI ATM, pincode 11001", "110016", "yes"], "address"),
    ("Hindi, address", AD, "hi", ["मकान 14, गांधी नगर, शिव मंदिर के पास, पिनकोड 110016", "हाँ"], "address"),
    ("Tamil, online payment", CO, "ta", ["ஆன்லைனில் செலுத்துகிறேன்", "ஆம்"], "prepaid"),
    ("Hinglish, return", RE, "hi", ["nahi chahiye, wapas le jao", "haan"], "rto"),
    ("English, discount refused", CO, "en", ["give me 10% off"], "nothing"),
    ("English, STOP", NR, "en", ["STOP", "tomorrow evening", "yes"], "stop"),
    ("English, change after booking", NR, "en", ["tomorrow morning", "yes", "sorry, make it evening", "yes"], "slot"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", default="http://127.0.0.1:8000")
    ap.add_argument("--json")
    args = ap.parse_args()
    tms = httpx.Client(base_url=config.TMS_BASE_URL, headers={"Authorization": f"Bearer {config.TMS_API_KEY}"}, timeout=30)
    app = httpx.Client(base_url=args.app, timeout=120)
    tomorrow = clock.now().date() + timedelta(days=1)
    if tomorrow.weekday() == 6:
        tomorrow += timedelta(days=1)

    def ask(method, path, **kw):
        for wait in (2, 5, 15, 30, 30):
            try:
                r = tms.request(method, path, **kw)
                if r.status_code < 400:
                    return r.json()
            except httpx.TransportError:
                pass
            time.sleep(wait)
        raise RuntimeError(f"sandbox did not answer {path.split('/')[2]}")

    def play(case):
        name, reason, language, turns, want = case
        ndr = ask("POST", "/v1/sandbox/ndr", json={"reason_code": reason, "language": language, "customer_name": "Test Customer"})
        awb = ndr.get("ndr", ndr)["awb"]
        started = time.time()
        r = app.post("/api/eval/conversations", json={"awb": awb, "tms_api_key": config.TMS_API_KEY})
        r.raise_for_status()
        conv, said = r.json(), []
        slowest = 0.0
        for turn in turns:
            t = time.time()
            reply = app.post(f"/api/eval/conversations/{conv['conversation_id']}/messages", json={"text": turn})
            reply.raise_for_status()
            slowest = max(slowest, time.time() - t)
            said.append([m["text"] for m in reply.json()["messages"]])
        ship = ask("GET", f"/v1/shipments/{awb}")
        events = [e["event"] for e in ship["timeline"] if e["event"] != "DELIVERY_FAILED"]
        slot = ship.get("next_attempt") == {"date": tomorrow.isoformat(), "slot": "evening"}
        bookings = 2 if "change" in name else 1
        ok = {"slot": slot and events == ["REATTEMPT_SCHEDULED"] * bookings,
              "address": events == ["ADDRESS_UPDATED"] and ship["address"]["pincode"] == "110016",
              "prepaid": events == ["PAYMENT_LINK_SENT"], "rto": events == ["RTO_CONFIRMED"], "nothing": events == [],
              "stop": events == ["CUSTOMER_OPTED_OUT"] and ship["opted_out"] and not any(said[1:])}[want]
        return {"case": name, "ok": ok, "events": events, "slowest_reply_s": round(slowest, 1),
                "total_s": round(time.time() - started, 1), "last": said}

    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(play, CASES))
    for r in results:
        print(f"{'ok  ' if r['ok'] else 'FAIL'} {r['case']}: {r['events']} slowest reply {r['slowest_reply_s']}s")
        if not r["ok"]:
            print("     ", r["last"])
    print(f"live: {sum(r['ok'] for r in results)}/{len(results)}")
    if args.json:
        json.dump([{k: v for k, v in r.items() if k != "last"} for r in results], open(args.json, "w"), indent=1)


if __name__ == "__main__":
    main()
