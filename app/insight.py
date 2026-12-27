"""Read-only views over the event log: timeline, plain-language explanation, replay, metrics, run board."""

from collections import Counter, defaultdict
from datetime import datetime, timedelta
from statistics import median

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import clock, config, policy
from .agent import RESCUES, Agent, shipment_from
from .db import Conversation, Event, LedgerAttempt, LedgerEntry, LlmCall, Message, Shipment
from .tms.fake import FakeTms, fake_client

ACTION_WORDS = {
    "reattempt": "book a re-attempt",
    "address": "update the address",
    "prepaid": "switch to online payment",
    "rto": "confirm the return",
    "opt_out": "opt the customer out",
}


def timeline(s: Session, ship: Shipment) -> list[dict]:
    """What the courier, the customer, the agent, the desk and the TMS each did, in one list."""
    rows = [
        {
            "at": ship.attempted_at,
            "who": "Courier",
            "what": "Delivery failed",
            "detail": f"{_words(ship.reason)}. Remark: {ship.ndr.get('courier_remark') or 'none'}",
        }
    ]
    for e in s.scalars(select(Event).where(Event.tenant == ship.tenant, Event.awb == ship.awb).order_by(Event.id)):
        text = _describe(e)
        if text:
            who = {"agent": "Agent", "customer": "Customer"}.get(e.actor, e.actor)
            rows.append({"at": e.at, "who": who, "what": text[0], "detail": text[1]})
    for entry in s.scalars(select(LedgerEntry).where(LedgerEntry.tenant == ship.tenant, LedgerEntry.awb == ship.awb)):
        if entry.state == "confirmed":
            how = {
                "response": "The TMS replied straight away",
                "replay": "First reply was lost; repeated safely with the same key",
                "read": "Reply was lost; found on record by reading the shipment",
            }[entry.proof]
            rows.append({"at": entry.settled_at, "who": "TMS", "what": f"On record: {ACTION_WORDS[entry.action]}", "detail": how})
    return sorted(rows, key=lambda r: r["at"] or datetime.min.replace(tzinfo=clock.IST))


def _describe(e: Event) -> tuple[str, str] | None:
    d = e.data
    return {
        "contacted": ("First message sent", ""),
        "language_changed": ("Switched language", f"{d.get('was')} to {d.get('now')}"),
        "attempt_disputed": ("Disputed the failed attempt", "The customer's account differs from the courier's"),
        "pincode_rejected": (
            "Pincode not accepted",
            f"{d.get('pincode')}: {'not served' if d.get('why') == 'not_served' else 'not a valid pincode'}",
        ),
        "proposed": ("Read back for confirmation", _steps(d.get("steps", []))),
        "promise_declined": ("Declined a discount or refund request", ""),
        "write_rejected": ("TMS refused the update", str(d.get("code", ""))),
        "approval_requested": ("Waiting for desk approval", _steps(d.get("steps", []))),
        "approved": ("Approved", _steps(d.get("steps", []))),
        "declined": ("Declined", _steps(d.get("steps", []))),
        "handed_to_desk": ("Handed to the desk", d.get("why", "")),
        "taken_over": ("Took over", d.get("why", "")),
        "handed_back": ("Handed back to the agent", ""),
        "desk_replied": ("Replied to the customer", ""),
        "reminded": ("Sent the one reminder", ""),
        "opted_out": ("Asked us to stop", "No further messages will be sent"),
        "closed_politely": ("Closed politely", ""),
    }.get(e.kind)


def _steps(steps: list[dict]) -> str:
    out = []
    for s in steps:
        p = s["payload"]
        out.append(
            {
                "reattempt": lambda p=p: f"re-attempt on {p['date']}, {p['slot']}" + (f" ({p['note']})" if p.get("note") else ""),
                "address": lambda p=p: f"address {p['line1']}, {p['landmark'] or 'no landmark'}, {p['pincode']}",
                "prepaid": lambda: "online payment",
                "rto": lambda: "return to sender",
            }[s["action"]]()
        )
    return "; ".join(out)


def _words(code: str) -> str:
    return (code or "unknown").replace("_", " ").capitalize()


def ledger_rows(s: Session, ship: Shipment) -> list[dict]:
    q = select(LedgerEntry).where(LedgerEntry.tenant == ship.tenant, LedgerEntry.awb == ship.awb).order_by(LedgerEntry.created_at)
    out = []
    for e in s.scalars(q):
        tries = s.scalars(select(LedgerAttempt).where(LedgerAttempt.entry_id == e.id).order_by(LedgerAttempt.id)).all()
        out.append(
            {
                "id": e.id,
                "action": e.action,
                "payload": e.payload,
                "state": e.state,
                "proof": e.proof,
                "error": e.error,
                "key": e.idempotency_key,
                "actor": e.actor,
                "at": e.created_at,
                "settled_at": e.settled_at,
                "attempts": [{"kind": t.kind, "result": t.result, "ms": t.ms, "at": t.at} for t in tries],
            }
        )
    return out


def explain(s: Session, conv: Conversation) -> dict:
    """For the moment someone asks "why did you book that?". Every line quotes a stored fact."""
    messages = s.scalars(select(Message).where(Message.conversation_id == conv.id).order_by(Message.id)).all()
    entries = s.scalars(select(LedgerEntry).where(LedgerEntry.conversation_id == conv.id).order_by(LedgerEntry.created_at)).all()
    lines = []
    for entry in entries:
        said = [m for m in messages if m.author == "customer" and m.at <= entry.created_at]
        asked = [m for m in messages if (m.template or "").startswith("check_") and m.at <= entry.created_at]
        told = next((m for m in messages if m.receipt_id == entry.id), None)
        story = []
        if asked and entry.action != "opt_out":
            before = [m for m in said if m.id < asked[-1].id]
            if before:
                story.append(f'The customer wrote: "{before[-1].text}"')
            story.append(f'The agent read back: "{asked[-1].text}"')
            if said and said[-1].id > asked[-1].id:
                story.append(f'The customer confirmed: "{said[-1].text}"')
        elif said:
            story.append(f'The customer wrote: "{said[-1].text}"')
        if entry.actor != "agent":
            story.append(f"{entry.actor} made or approved this change.")
        tries = s.scalar(select(func.count()).select_from(LedgerAttempt).where(LedgerAttempt.entry_id == entry.id))
        if entry.state == "confirmed":
            story.append(
                f"The TMS has it on record after {tries} request{'s' if tries != 1 else ''}, "
                f"under key {entry.idempotency_key[:11]}."
            )
        else:
            story.append(f"The TMS does not have it on record. State: {entry.state}. {entry.error or ''}".strip())
        if told:
            story.append(f'The customer was then told: "{told.text}"')
        lines.append(
            {
                "entry": entry.id,
                "action": ACTION_WORDS[entry.action].capitalize(),
                "detail": _steps([{"action": entry.action, "payload": entry.payload}]) if entry.action != "opt_out" else "",
                "story": story,
            }
        )
    return {"awb": conv.awb, "changes": lines}


def replay(s: Session, conv: Conversation, override: dict | None = None) -> dict:
    """Run the same customer messages again, at the same times, against an in-memory TMS.
    With `override`, answers "what would have happened under a different policy?"."""
    ship = s.get(Shipment, (conv.tenant, conv.awb))
    turns = s.scalars(
        select(Message).where(Message.conversation_id == conv.id, Message.author == "customer").order_by(Message.id)
    ).all()
    fake = FakeTms()
    n, address = ship.ndr, ship.ndr.get("address") or {}
    fake.add(
        ship.reason,
        awb=ship.awb,
        language=(n.get("customer") or {}).get("preferred_language"),
        city=ship.city,
        pincode=ship.pincode,
        brand=ship.brand,
        line1=address.get("line1", ""),
        remark=n.get("courier_remark", ""),
    )
    tms = fake_client(fake, f"replay-{conv.id}-{clock.now().timestamp()}")
    transcript = []
    with clock.at(conv.created_at):
        copy = shipment_from(s, tms.tenant, {**n, "awb": ship.awb})
        agent = Agent(s, tms, {**policy.for_brand(s, ship.brand), **(override or {})})
        ghost, first = agent.start(copy, channel="replay")
        transcript += [{"author": "agent", "text": m.text} for m in first]
    for turn in turns:
        with clock.at(turn.at):
            replies = agent.receive(ghost.id, turn.text)
        transcript.append({"author": "customer", "text": turn.text})
        transcript += [{"author": m.author, "text": m.text} for m in replies]
    result = {
        "transcript": transcript,
        "outcome": ghost.outcome,
        "state": ghost.state,
        "handover": ghost.handover_reason,
        "writes": [f"{e['event']} {e['detail']}".strip() for e in fake.shipments[ship.awb]["timeline"][1:]],
        "original_outcome": conv.outcome,
        "original_state": conv.state,
    }
    _forget(s, tms.tenant, ghost.id)
    return result


def _forget(s: Session, tenant: str, conversation_id: str) -> None:
    from sqlalchemy import delete

    from .db import Job, OptOut

    entries = select(LedgerEntry.id).where(LedgerEntry.tenant == tenant)
    s.execute(delete(LedgerAttempt).where(LedgerAttempt.entry_id.in_(entries)))
    for table, where in (
        (LedgerEntry, LedgerEntry.tenant == tenant),
        (Event, Event.tenant == tenant),
        (OptOut, OptOut.tenant == tenant),
        (Job, Job.ref == conversation_id),
        (Message, Message.conversation_id == conversation_id),
        (Conversation, Conversation.id == conversation_id),
        (Shipment, Shipment.tenant == tenant),
    ):
        s.execute(delete(table).where(where))
    s.commit()


def metrics(s: Session, tenant: str, brand: str | None = None) -> dict:
    q = select(Conversation, Shipment).join(
        Shipment, (Shipment.tenant == Conversation.tenant) & (Shipment.awb == Conversation.awb)
    )
    q = q.where(Conversation.tenant == tenant, Conversation.channel == "chat")
    if brand:
        q = q.where(Shipment.brand == brand)
    rows = s.execute(q).all()
    rescued = [r for r in rows if r[0].outcome in RESCUES]
    resolved = [r for r in rows if r[0].resolved_at]
    ids = [c.id for c, _ in rows]
    messages = (
        s.scalar(select(func.count()).select_from(Message).where(Message.conversation_id.in_(ids), Message.author != "customer"))
        or 0
    )
    tokens = s.execute(
        select(
            func.coalesce(func.sum(LlmCall.tokens_in), 0), func.coalesce(func.sum(LlmCall.tokens_out), 0), func.count(LlmCall.id)
        ).where(LlmCall.conversation_id.in_(ids))
    ).one()
    model = float(tokens[0] * config.LLM_USD_IN + tokens[1] * config.LLM_USD_OUT) / 1e6 * config.INR_PER_USD
    desk_minutes = sum(c.desk_seconds for c, _ in rows) / 60
    spend = messages * config.INR_PER_MESSAGE + model + desk_minutes * (config.INR_PER_DESK_MINUTE or 0)

    def group(key):
        table = defaultdict(Counter)
        for c, ship in rows:
            table[key(c, ship)].update(contacted=1, rescued=c.outcome in RESCUES)
        return [
            {"name": k or "Not on file", "contacted": v["contacted"], "rescued": v["rescued"]}
            for k, v in sorted(table.items(), key=lambda kv: -kv[1]["contacted"])
        ]

    seen = select(func.count()).select_from(Shipment).where(Shipment.tenant == tenant)
    return {
        "open_ndrs": s.scalar(seen.where(Shipment.brand == brand) if brand else seen),
        "contacted": len(rows),
        "replied": len(
            {
                m
                for m in s.scalars(
                    select(Message.conversation_id)
                    .where(Message.conversation_id.in_(ids), Message.author == "customer")
                    .distinct()
                )
            }
        ),
        "resolved": len(resolved),
        "rescued": len(rescued),
        "rescued_pct": round(100 * len(rescued) / len(rows), 1) if rows else None,
        "outcomes": Counter(c.outcome or "in progress" for c, _ in rows),
        "minutes_to_resolve": _median((c.resolved_at - c.created_at) for c, _ in resolved),
        "minutes_to_first_contact": _median((c.created_at - ship.attempted_at) for c, ship in rows if ship.attempted_at),
        "disputed": sum(c.disputed for c, _ in rows),
        "with_desk": sum(c.owner == "human" for c, _ in rows),
        "simulated": sum(c.simulated for c, _ in rows),
        "cost": {
            "messages": messages,
            "message_inr": round(messages * config.INR_PER_MESSAGE, 2),
            "model_calls": tokens[2],
            "model_inr": round(model, 4),
            "desk_minutes": round(desk_minutes, 1),
            "desk_rate": config.INR_PER_DESK_MINUTE,
            "per_rescue": round(spend / len(rescued), 2) if rescued else None,
        },
        "by_reason": group(lambda c, ship: _words(ship.reason)),
        "by_language": group(lambda c, ship: c.language),
        "by_brand": group(lambda c, ship: ship.brand),
        "disputes": [
            {"brand": b, "city": c, "remark": r, "count": n}
            for (b, c, r), n in Counter(
                (ship.brand, ship.city, ship.ndr.get("courier_remark")) for c, ship in rows if c.disputed
            ).most_common(20)
        ],
    }


def _median(deltas) -> float | None:
    minutes = [d.total_seconds() / 60 for d in deltas]
    return round(median(minutes), 1) if minutes else None


def board(s: Session, tenant: str) -> list[dict]:
    """The courier's next four days, as the TMS holds them."""
    today = clock.now().date()
    days = {(today + timedelta(days=n)).isoformat(): {slot: [] for slot in policy.SLOTS} for n in range(policy.WINDOW_DAYS + 1)}
    q = select(LedgerEntry, Shipment).join(Shipment, (Shipment.tenant == LedgerEntry.tenant) & (Shipment.awb == LedgerEntry.awb))
    current: dict[str, tuple] = {}
    for e, ship in s.execute(
        q.where(
            LedgerEntry.tenant == tenant, LedgerEntry.action.in_(("reattempt", "rto")), LedgerEntry.state == "confirmed"
        ).order_by(LedgerEntry.settled_at)
    ):
        current[e.awb] = (e, ship)
    for e, ship in current.values():
        if e.action == "reattempt" and e.payload["date"] in days:
            days[e.payload["date"]][e.payload["slot"]].append(
                {
                    "awb": e.awb,
                    "brand": ship.brand,
                    "city": ship.city,
                    "conversation_id": e.conversation_id,
                    "prepaid": str((ship.snapshot or {}).get("payment_mode", "")).startswith("PREPAID"),
                }
            )
    return [{"date": d, "sunday": datetime.fromisoformat(d).weekday() == 6, "slots": slots} for d, slots in days.items()]
