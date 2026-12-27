"""The write ledger.

Every change to the TMS goes through `Ledger.write`. The intent and its idempotency key are committed
before the request leaves, so a crash or a lost response leaves behind a question we can answer later
instead of a guess.

A Receipt is the only evidence that something happened, and only this module can make one. The TMS
answers 200 with the *old* booking when a key is reused with different details (see docs/tms-notes.md),
so a 200 is not evidence by itself: the returned state has to match what we asked for.
"""
import time
from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import clock, config
from .db import LedgerAttempt, LedgerEntry, digest
from .tms import RECONCILE, TmsClient, TmsRejected, TmsUnavailable

OPEN = ("pending", "sent", "unknown")
PATHS = {"reattempt": "reattempt", "address": "address", "prepaid": "payment-mode", "rto": "rto",
         "opt_out": "opt-out"}
_mint = object()


@dataclass(frozen=True)
class Receipt:
    entry_id: str
    action: str
    record: dict
    _token: object = field(repr=False, default=None)

    def __post_init__(self):
        if self._token is not _mint:
            raise TypeError("Receipts come from the ledger. Nothing else can vouch for the TMS.")


@dataclass(frozen=True)
class Outcome:
    state: str  # confirmed | rejected | unknown | busy
    entry_id: str | None = None
    receipt: Receipt | None = None
    code: str = ""


def matches(action: str, payload: dict, record: dict) -> bool:
    """Does the TMS's own account of the shipment say what we asked for?"""
    if action == "reattempt":
        booked = record.get("next_attempt") or {}
        return booked.get("date") == payload["date"] and booked.get("slot") == payload["slot"]
    if action == "address":
        there = record.get("address") or {}
        return all((there.get(k) or "") == (payload.get(k) or "") for k in ("line1", "landmark", "pincode"))
    if action == "prepaid":
        return str(record.get("payment_mode", "")).upper().startswith("PREPAID")
    if action == "rto":
        return record.get("status") == "RTO_CONFIRMED"
    return record.get("opted_out") is True


class Ledger:
    def __init__(self, db: Session, tms: TmsClient, actor: str = "agent"):
        self.db, self.tms, self.actor = db, tms, actor

    def _entries(self, awb: str, *states: str) -> list[LedgerEntry]:
        q = select(LedgerEntry).where(LedgerEntry.tenant == self.tms.tenant, LedgerEntry.awb == awb,
                                      LedgerEntry.state.in_(states)).order_by(LedgerEntry.created_at)
        return list(self.db.scalars(q))

    def confirmed(self, awb: str, action: str | None = None) -> list[LedgerEntry]:
        return [e for e in self._entries(awb, "confirmed") if action in (None, e.action)]

    def write(self, awb: str, action: str, payload: dict, conversation_id: str | None = None,
              budget: float | None = None) -> Outcome:
        budget = config.WRITE_DEADLINE if budget is None else budget
        deadline = time.monotonic() + budget
        for entry in self._entries(awb, *OPEN):
            earlier = self.settle(entry, deadline)
            if entry.action == action and entry.payload == payload:
                return earlier
            if earlier.state == "unknown":
                return Outcome("busy", entry.id)

        settled = self.confirmed(awb)
        same = [e for e in settled if e.action == action]
        # Asking again for what is already on record must not create a second booking.
        undone = action == "reattempt" and any(e.action == "rto" and same and e.settled_at > same[-1].settled_at
                                               for e in settled)
        if same and same[-1].payload == payload and not undone:
            return self._outcome(same[-1])

        seed = f"{self.tms.tenant}|{awb}|{action}|{sorted(payload.items())}|{len(same)}"
        entry = LedgerEntry(tenant=self.tms.tenant, awb=awb, action=action, payload=payload, actor=self.actor,
                            conversation_id=conversation_id, idempotency_key="pk-" + digest(seed)[:40],
                            created_at=clock.now())
        self.db.add(entry)
        try:
            self.db.commit()
        except IntegrityError:
            # Someone else is writing to this shipment, or a rejected entry already holds this key.
            self.db.rollback()
            twin = self.db.scalar(select(LedgerEntry).where(LedgerEntry.idempotency_key == entry.idempotency_key))
            return self._outcome(twin) if twin else Outcome("busy")
        return self.settle(entry, deadline)

    def settle(self, entry: LedgerEntry, deadline: float | None = None, priority: int = 0) -> Outcome:
        """Push an entry to a definite state, or leave it honestly `unknown`."""
        attempt, last_read = 0, False
        while entry.state in OPEN:
            if deadline is not None and time.monotonic() >= deadline:
                break
            left = None if deadline is None else deadline - time.monotonic()
            # Replaying with the same key is safe and usually settles it. After two silent replies,
            # look at the shipment instead: it may have been recorded all along.
            reading = attempt >= 2 and not last_read
            last_read = reading
            started, before = time.monotonic(), entry.state
            if not reading:
                entry.state = "sent"
                self.db.commit()
            try:
                if reading:
                    record = self.tms.send("GET", f"/v1/shipments/{entry.awb}", priority=priority, wait=left)
                else:
                    record = self.tms.send("POST", f"/v1/shipments/{entry.awb}/{PATHS[entry.action]}",
                                           body=_body(entry), key=entry.idempotency_key, priority=priority,
                                           wait=left)
            except TmsUnavailable as e:
                entry.state = "unknown"
                self._attempt(entry, reading, str(e), started)
                self.tms.pause_before_retry(attempt)
            except TmsRejected as e:
                if reading:
                    entry.state = "unknown"
                else:
                    self._close(entry, "rejected", error=e.code)
                self._attempt(entry, reading, str(e), started)
            else:
                ok = matches(entry.action, entry.payload, record)
                self._attempt(entry, reading, "on record" if ok else "not on record", started)
                if ok:
                    proof = "read" if reading else "response" if before == "pending" else "replay"
                    self._close(entry, "confirmed", record=record, proof=proof)
                elif reading:
                    entry.state = "unknown"
                else:
                    self._close(entry, "rejected", error="STATE_MISMATCH")
            self.db.commit()
            attempt += 1
        return self._outcome(entry)

    def settle_by_reading(self, awb: str, budget: float = 20) -> None:
        """After STOP we may look, but not send. Anything the TMS does not have is abandoned."""
        for entry in self._entries(awb, *OPEN):
            started = time.monotonic()
            try:
                if entry.state == "pending":
                    raise LookupError("never sent")
                record = self.tms.read(f"/v1/shipments/{awb}", wait=budget)
                if not matches(entry.action, entry.payload, record):
                    raise LookupError("not on record")
                self._close(entry, "confirmed", record=record, proof="read")
            except (LookupError, TmsRejected, TmsUnavailable) as e:
                self._close(entry, "abandoned", error=str(e)[:200])
            self._attempt(entry, True, entry.state, started)
            self.db.commit()

    def _attempt(self, entry, reading, result, started):
        self.db.add(LedgerAttempt(entry_id=entry.id, kind="read" if reading else "write", result=result[:80],
                                  ms=int((time.monotonic() - started) * 1000), at=clock.now()))

    @staticmethod
    def _close(entry, state, record=None, proof=None, error=None):
        entry.state, entry.receipt, entry.proof, entry.error = state, record, proof, error
        entry.settled_at = clock.now()

    @staticmethod
    def _outcome(entry: LedgerEntry) -> Outcome:
        if entry.state == "confirmed":
            return Outcome("confirmed", entry.id, Receipt(entry.id, entry.action, entry.receipt, _mint))
        if entry.state in OPEN:
            return Outcome("unknown", entry.id)
        return Outcome("rejected", entry.id, code=entry.error or "")


def reconcile(db: Session, client_for, limit: int = 20, stale_after: float = 0) -> list[LedgerEntry]:
    """Pick up whatever a crash or an outage left open. Returns the entries that are now settled.
    `stale_after` keeps us from interfering with a write that another thread is still working on."""
    q = select(LedgerEntry).where(LedgerEntry.state.in_(OPEN),
                                  LedgerEntry.created_at <= clock.now() - timedelta(seconds=stale_after))
    q = q.order_by(LedgerEntry.created_at).limit(limit)
    done = []
    for entry in db.scalars(q).all():
        Ledger(db, client_for(entry.tenant)).settle(entry, time.monotonic() + 15, priority=RECONCILE)
        if entry.state not in OPEN:
            done.append(entry)
    return done


def _body(entry: LedgerEntry) -> dict:
    return {"mode": "prepaid"} if entry.action == "prepaid" else entry.payload
