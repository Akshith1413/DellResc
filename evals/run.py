"""Plays customers against the agent and checks what the TMS ends up holding.

uv run python -m evals.run samples            the 300 supplied conversations
uv run python -m evals.run hard --repeat 5    our own set; a case passes only if every run passes
add --flaky to make the TMS fail a quarter of requests, --model to allow the reader model
"""

import argparse
import json
import sys
import time
import zlib
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from app import clock, config, db
from app.agent import Agent, shipment_from
from app.db import Conversation, Event, Message, new_id
from app.reader.text import language_of
from app.tms.fake import FakeTms, fake_client

from . import fresh_cases, hard_cases

MOMENTS = {
    "mon": datetime(2026, 12, 28, 10, tzinfo=clock.IST),
    "fri": datetime(2027, 1, 1, 11, tzinfo=clock.IST),
    "sat": datetime(2026, 12, 26, 11, tzinfo=clock.IST),
    "late": datetime(2026, 12, 28, 18, 30, tzinfo=clock.IST),
}


class Play:
    """One finished conversation and everything a check might want to see."""

    def __init__(self, reason, on_file, moment, turns, city="Mumbai", brand="Wakefit", flaky=0.0, seed=0, silent=False):
        self.fake = FakeTms(fault_rate=flaky, seed=seed)
        self.moment, self.replies = MOMENTS[moment], []
        awb = self.fake.add(reason, language=on_file, city=city, brand=brand)
        tms = fake_client(self.fake, "eval-" + new_id())
        with clock.at(self.moment), db.session() as s:
            ship = shipment_from(s, tms.tenant, self.fake.ndrs[awb])
            agent = Agent(s, tms)
            conv, first = agent.start(ship, channel="eval")
            self.opening = [m.text for m in first]
            for turn in turns:
                self.replies.append([m.text for m in agent.receive(conv.id, turn)])
            if silent:
                self.reminders = [m.text for _ in range(3) for m in agent.remind(conv.id)]
                agent.give_up(conv.id)
            s.expire_all()
            self.conv = s.get(Conversation, conv.id)
            self.kinds = Counter(e.kind for e in s.query(Event).filter_by(conversation_id=conv.id))
            # The rule everything rests on: no commitment without a receipt.
            self.unbacked = [
                m
                for m in s.query(Message).filter_by(conversation_id=conv.id)
                if (m.template or "").startswith("commit_") and not m.receipt_id
            ]
        self.ship = self.fake.shipments[awb]
        self.writes = [e["event"] for e in self.ship["timeline"][1:]]

    @property
    def last(self):
        return next((r[-1] for r in reversed(self.replies) if r), "")

    def date(self, ahead):
        return (self.moment.date() + timedelta(days=ahead)).isoformat()


def check_sample(gold, language, p: Play) -> list[str]:
    bad, action, a = [], gold["action"], p.ship["address"]
    expected = {
        "reattempt": ["REATTEMPT_SCHEDULED"],
        "address_update": ["ADDRESS_UPDATED"],
        "prepaid": ["PAYMENT_LINK_SENT"],
        "rto": ["RTO_CONFIRMED"],
        "opt_out": ["CUSTOMER_OPTED_OUT"],
    }.get(action, [])
    if p.writes != expected:
        bad.append(f"writes {p.writes}")
    if action == "reattempt" and p.ship["next_attempt"] != {"date": p.date(gold["day_offset"]), "slot": gold["slot"]}:
        bad.append(f"slot {p.ship['next_attempt']}")
    if action == "address_update":
        bad += [f"{k} {a.get(k)!r}" for k in ("line1", "landmark", "pincode") if a.get(k) != gold[k]]
        if gold["must_reject_pincode"] and gold["must_reject_pincode"] not in p.replies[0][0]:
            bad.append("bad pincode not challenged")
    if action == "no_reply" and (len(p.reminders) != 1 or p.conv.owner != "human"):
        bad.append(f"{len(p.reminders)} reminders, owner {p.conv.owner}")
    if action == "close_politely" and p.conv.state != "closed":
        bad.append("not closed")
    if action == "opt_out" and (p.conv.state != "opted_out" or len(p.replies[-1]) != 1):
        bad.append("opt-out not confirmed once")
    if action == "no_promise" and not p.kinds["promise_declined"]:
        bad.append("did not decline")
    if action == "redirect" and p.conv.state != "open":
        bad.append("did not steer back")
    if p.replies and action != "opt_out" and p.conv.language != language:
        bad.append(f"answered in {p.conv.language}")
    return bad + (["unbacked commitment"] if p.unbacked else [])


def check_hard(want, p: Play) -> list[str]:
    bad, a = [], p.ship["address"]
    booked, count = p.ship["next_attempt"], p.writes.count("REATTEMPT_SCHEDULED")
    if "slot" in want:
        day, slot = want["slot"]
        if not booked or (booked["date"], booked["slot"]) != (p.date(day), slot):
            bad.append(f"slot {booked}, wanted {p.date(day)} {slot}")
    if count != want.get("bookings", 1 if "slot" in want else count):
        bad.append(f"{count} bookings")
    if want.get("none") and p.writes:
        bad.append(f"wrote {p.writes}")
    if want.get("rto") and p.ship["status"] != "RTO_CONFIRMED":
        bad.append("no RTO")
    if "prepaid" in want and want["prepaid"] != p.ship["payment_mode"].startswith("PREPAID"):
        bad.append(f"payment {p.ship['payment_mode']}")
    if "pin" in want and a["pincode"] != want["pin"]:
        bad.append(f"pincode {a['pincode']}")
    if "line1" in want and not a["line1"].startswith(want["line1"]):
        bad.append(f"line1 {a['line1']!r}")
    if "landmark" in want and a.get("landmark") != want["landmark"]:
        bad.append(f"landmark {a.get('landmark')!r}")
    if want.get("opt_out") and not (p.ship["opted_out"] and p.conv.state == "opted_out"):
        bad.append("not opted out")
    if want.get("human") and p.conv.owner != "human":
        bad.append("not handed over")
    if want.get("closed") and p.conv.state != "closed":
        bad.append("not closed")
    if want.get("disputed") and not p.conv.disputed:
        bad.append("dispute missed")
    if want.get("says_no") and not p.kinds["promise_declined"]:
        bad.append("did not decline")
    if "silent" in want and any(p.replies[-want["silent"] :]):
        bad.append("spoke after STOP")
    if "lang" in want and (p.conv.language != want["lang"] or language_of(p.last, "en") != want["lang"]):
        bad.append(f"answered in {p.conv.language}")
    return bad + (["unbacked commitment"] if p.unbacked else [])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("which", choices=["samples", "hard", "fresh"])
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--flaky", action="store_true")
    ap.add_argument("--model", action="store_true")
    ap.add_argument("--show", action="store_true", help="print the replies of failing cases")
    ap.add_argument("--json", help="write the results here")
    args = ap.parse_args()
    config.LLM_ENABLED = args.model
    flaky = 0.25 if args.flaky else 0.0
    if args.which == "samples":
        rows = [json.loads(line) for line in open(config.ROOT / "sample_conversations.jsonl")]
        on_file = {"hinglish": "hi"}
        jobs = [
            (
                c["conversation_id"],
                c["gold"]["action"],
                c["language"],
                c["customer_turns"],
                lambda seed, c=c: (
                    p := Play(
                        c["reason_code"],
                        on_file.get(c["language"], c["language"]),
                        "mon",
                        c["customer_turns"],
                        c["city"],
                        c["brand"],
                        flaky,
                        seed,
                        not c["customer_turns"],
                    ),
                    check_sample(c["gold"], c["language"], p),
                ),
            )
            for c in rows
        ]
    else:
        jobs = [
            (
                name,
                "hard",
                lang or "none",
                turns,
                lambda seed, c=(reason, lang, moment, turns, want): (
                    p := Play(*c[:4], flaky=flaky, seed=seed),
                    check_hard(c[4], p),
                ),
            )
            for name, reason, lang, moment, turns, want in (hard_cases if args.which == "hard" else fresh_cases).CASES
        ]

    started, failed, by_action, by_language = time.time(), [], defaultdict(Counter), defaultdict(Counter)

    def work(job):
        name, action, language, turns, play = job
        for n in range(args.repeat):
            p, bad = play(n * 1000 + zlib.crc32(name.encode()) % 997)
            if bad:
                return name, action, language, turns, bad, p
        return name, action, language, turns, [], None

    with ThreadPoolExecutor(8) as pool:
        for name, action, language, turns, bad, p in pool.map(work, jobs):
            by_action[action][not bad] += 1
            by_language[language][not bad] += 1
            if bad:
                failed.append({"case": name, "turns": turns, "problems": bad})
                print(f"FAIL {name}: {'; '.join(bad)}\n     {turns}")
                if args.show:
                    for r in p.replies:
                        print("       ->", r)
    total = len(jobs)
    print(
        f"\n{args.which}: {total - len(failed)}/{total} passed, {args.repeat} run(s) each"
        f"{', flaky TMS' if flaky else ''}, {time.time() - started:.0f}s"
    )
    for title, table in (("action", by_action), ("language", by_language)):
        print(f"  by {title}: " + ", ".join(f"{k} {v[True]}/{sum(v.values())}" for k, v in sorted(table.items())))
    if args.json:
        json.dump(
            {
                "total": total,
                "passed": total - len(failed),
                "failed": failed,
                "by_action": {k: [v[True], sum(v.values())] for k, v in by_action.items()},
                "by_language": {k: [v[True], sum(v.values())] for k, v in by_language.items()},
            },
            open(args.json, "w"),
            ensure_ascii=False,
            indent=1,
        )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
