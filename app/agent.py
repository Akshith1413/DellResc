"""The conversation. Reads a message, applies the policy, writes through the ledger, and answers.

The model may help read a message. It never chooses an action, and it never writes a reply.
"""

import logging
import threading
from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from . import clock, policy, speech
from .db import Conversation, Job, Message, OptOut, Shipment, digest, record
from .ledger import Ledger, Outcome, Receipt
from .reader import Reading, llm, read
from .reader import words as w
from .reader.address import CITY_BY_PREFIX, with_house
from .reader.text import fold
from .tms import TmsClient, TmsUnavailable

log = logging.getLogger(__name__)
RESCUES = ("reattempt", "address", "prepaid")
REGIONAL = {"Chennai": "ta", "Coimbatore": "ta", "Mumbai": "hi", "Delhi": "hi", "Lucknow": "hi", "Patna": "hi", "Jaipur": "hi"}
_locks: dict[str, threading.RLock] = defaultdict(threading.RLock)


def opted_out(db: Session, ship: Shipment, channel: str) -> bool:
    return any(db.get(OptOut, (ship.tenant, s)) for s in _subjects(ship, channel))


def _subjects(ship: Shipment, channel: str) -> list[str]:
    """STOP covers the person. The exception is the sandbox, which gives every test customer the same
    phone number: there, one STOP would silence all the others, so it covers the shipment."""
    subjects = [f"awb:{ship.awb}"]
    phone = (ship.ndr.get("customer") or {}).get("phone")
    if phone and channel == "chat":
        subjects.append(f"phone:{digest(phone)[:32]}")
    return subjects


class Agent:
    def __init__(self, db: Session, tms: TmsClient, settings: dict | None = None):
        self.db, self.tms, self.override = db, tms, settings

    # --- starting -----------------------------------------------------------------------------------

    def start(self, ship: Shipment, channel: str = "chat", simulated: bool = False) -> tuple[Conversation, list[Message]]:
        customer = ship.ndr.get("customer") or {}
        on_file = customer.get("preferred_language")
        settings = policy.for_brand(self.db, ship.brand, self.override)
        language = self._allowed(on_file if on_file in speech.LANGUAGES else "en", settings)
        conv = Conversation(
            tenant=ship.tenant,
            awb=ship.awb,
            channel=channel,
            language=language,
            state="open",
            simulated=simulated,
            created_at=clock.now(),
            memo={"expecting": "address" if ship.reason == "ADDRESS_ISSUE" else "when"},
        )
        self.db.add(conv)
        self.db.flush()
        self.conv, self.ship, self.settings, self.out = conv, ship, settings, []
        if opted_out(self.db, ship, channel):
            conv.state = "opted_out"
            self.db.commit()
            return conv, []
        question = speech.OPENING.get(ship.reason, "open_not_reachable")
        texts = [self._opening(question, language)]
        # Nothing on file: say it once more in the language most people in that city use.
        second = self._allowed(REGIONAL.get(ship.city, "en"), settings) if on_file is None else language
        if second != language:
            texts.append(self._opening(question, second))
        texts.append(speech.say("stop_line", language))
        self._send("\n\n".join(texts), question, choices=self._choices(ship.reason))
        record(self.db, conv, "contacted", language=language)
        if channel != "eval":
            self._remind_later()
        self.db.commit()
        return conv, self.out

    def _opening(self, key: str, language: str) -> str:
        return speech.say("hello", language, self.settings["tone"], **self._facts()) + " " + speech.say(key, language)

    def _facts(self) -> dict:
        items = self.ship.ndr.get("items") or [{}]
        return {
            "brand": self.ship.brand,
            "item": items[0].get("name") or "parcel",
            "awb": self.ship.awb,
            "tail": self.ship.awb[-4:],
            "amount": self.ship.ndr.get("cod_amount", ""),
        }

    @staticmethod
    def _allowed(language: str, settings: dict) -> str:
        return language if language in settings["languages"] else settings["languages"][0]

    # --- receiving ----------------------------------------------------------------------------------

    def receive(self, conversation_id: str, text: str, client_id: str | None = None) -> list[Message]:
        with _locks[conversation_id]:
            self._load(conversation_id)
            if client_id and self.db.scalar(
                select(Message.id).where(Message.conversation_id == conversation_id, Message.client_id == client_id)
            ):
                return []  # the channel delivered the same message twice
            self.db.add(Message(conversation_id=self.conv.id, author="customer", text=text, client_id=client_id, at=clock.now()))
            self.db.commit()
            if self.conv.state == "opted_out" or not text.strip():
                return []
            if self.conv.owner == "human":
                # STOP still works while a person is typing.
                if w.OPT_OUT.search(fold(text)):
                    self._opt_out()
                    self._save()
                return self.out
            before = len(self.out)
            reading = self._read(text)
            self._answer(reading)
            if len(self.out) == before and self.conv.state not in ("opted_out", "closed"):
                log.error("no reply produced for conversation %s", self.conv.id)
            self._save()
            return self.out

    def _load(self, conversation_id: str) -> None:
        self.conv = self.db.get(Conversation, conversation_id, populate_existing=True)
        self.ship = self.db.get(Shipment, (self.conv.tenant, self.conv.awb))
        self.settings = policy.for_brand(self.db, self.ship.brand, self.override)
        self.memo, self.out = self.conv.memo, []

    def _save(self) -> None:
        self.conv.updated_at = clock.now()
        flag_modified(self.conv, "memo")
        self.db.commit()

    def _read(self, text: str) -> Reading:
        today, expecting = clock.now().date(), self.memo.get("expecting", "")
        reading = read(text, today, self.conv.language, expecting)
        private = (
            expecting in ("address", "house", "landmark", "pincode")
            or reading.wrong_address
            or (w.ADDRESS_SHAPE.search(fold(text)))
        )
        unread = reading.empty or (reading.half_understood and len(text.split()) > 2)
        if unread and not private and self.conv.channel != "replay" and llm.available():
            address = self.ship.ndr.get("address") or {}
            known = ((self.ship.ndr.get("customer") or {}).get("name", ""), address.get("line1", ""), address.get("city", ""))
            reading = llm.refine(self.db, text, reading, today, expecting, known, self.conv.id)
        language = self._allowed(reading.language, self.settings)
        if language != self.conv.language:
            record(self.db, self.conv, "language_changed", was=self.conv.language, now=language)
            self.conv.language = language
        record(self.db, self.conv, "understood", expecting=expecting, **reading.summary())
        return reading

    # --- deciding -----------------------------------------------------------------------------------

    def _answer(self, r: Reading) -> None:
        proposal = self.memo.get("proposal") or []
        self.lead: list[str] = []  # short acknowledgements that go in front of the main reply
        if r.dispute and not self.conv.disputed:
            self.conv.disputed = True
            record(
                self.db,
                self.conv,
                "attempt_disputed",
                actor="customer",
                courier_said=self.ship.reason,
                remark=self.ship.ndr.get("courier_remark"),
            )
            if not r.abuse:
                self.lead.append(self._t("heard_dispute"))
        if r.notes:
            self.memo["notes"] = sorted({*self.memo.get("notes", []), *r.notes})

        if r.opt_out:
            return self._opt_out()
        if r.abuse:
            return self._close_politely()
        if r.human:
            return self._to_human("Customer asked for a person")
        if r.paid:
            return self._to_human("Customer says it is already paid")
        if self.conv.outcome == "rto":
            wants_it = r.when or r.prepaid or r.address
            return self._to_human("Wants the order after confirming the return") if wants_it else self._tell("thanks")
        if r.money_off:
            record(self.db, self.conv, "promise_declined")
            self.lead.append(self._t("no_promise"))
        if r.off_topic:
            return self._redirect()
        if r.cancel:
            if _actions(proposal) == ["rto"]:
                return self._execute(proposal)  # they have now said it twice
            return self._propose_return(r.not_ordered)

        address = self._address(r)
        if address is None:
            return None  # a question about the address has already gone out
        if address or r.prepaid or r.when:
            return self._propose(r, address)
        if proposal:
            if r.yes and not r.money_off:
                return self._execute(proposal)
            if r.no:
                self.memo["proposal"] = []
                self.memo["when"] = {}
                self._expect("address" if "address" in _actions(proposal) else "when")
                if _actions(proposal) == ["rto"]:
                    return self._tell("ask_when", choices=self._slot_choices())
                return self._tell("what_change", choices=self._slot_choices())
        if r.info:
            self.lead.append(self._t("info", **self._facts()))
            return self._ask_again()
        if r.money_off:
            return self._flush("no_promise", choices=self._slot_choices())
        if r.unsure:
            return self._tell("no_rush", days=self._days_text(), choices=self._slot_choices())
        if self.memo.get("done") and (r.yes or r.empty or r.no) and self.memo.get("expecting") != "when":
            return self._tell("thanks")
        if r.no and self.memo.get("expecting") == "when" and not self.memo.get("done"):
            return self._propose_return(False)
        if r.yes or r.dispute or r.cash or r.same_address or r.notes or r.no:
            if self.memo.get("expecting") == "address" and not (r.same_address or r.dispute):
                return self._tell("ask_address")
            self._expect("when")
            return self._ask_when_or_rest()
        return self._unclear()

    def _propose(self, r: Reading, address: dict) -> None:
        """Build one read-back that covers everything asked for so far."""
        old = {step["action"]: step["payload"] for step in self.memo.get("proposal") or [] if step["action"] != "rto"}
        steps = {}
        if address or "address" in old:
            steps["address"] = address or old["address"]
        if (r.prepaid or "prepaid" in old) and not r.cash:
            steps["prepaid"] = {"mode": "prepaid"}

        booked_before = Ledger(self.db, self.tms).confirmed(self.conv.awb, "reattempt")
        kept = self.memo.get("when") or {}
        if not kept and booked_before:  # "make it morning" about a slot a person booked
            kept = {"day": booked_before[-1].payload["date"], "slot": booked_before[-1].payload["slot"]}
        if "reattempt" in old:
            kept = {"day": old["reattempt"]["date"], "slot": old["reattempt"]["slot"]}
        day = r.day or (date.fromisoformat(kept["day"]) if kept.get("day") and not (r.too_far or r.either) else None)
        slot = r.slot or kept.get("slot")
        if r.any_time:
            options = policy.available(clock.now())
            day = day or next(d for d in options if d > clock.now().date())
            slot = slot or options.get(day, ["morning"])[0]
        check = policy.check_slot(day, slot, r.too_far, clock.now())
        if check.problem:
            last = max(check.options)
            self.lead.append(self._t(check.problem, last=speech.day_name(last, self.conv.language)))
        self.memo["when"] = {"day": check.day.isoformat() if check.day else None, "slot": check.slot}

        if check.day and check.slot:
            booked = {"date": check.day.isoformat(), "slot": check.slot}
            if not steps and booked_before and _same_slot(booked_before[-1].payload, booked) and not check.problem:
                # Already on record: repeat the receipt instead of asking again.
                receipt = Ledger(self.db, self.tms).write(self.conv.awb, "reattempt", booked_before[-1].payload).receipt
                self.memo["proposal"] = []
                return self._commit(receipt)
            if booked_before:
                self.memo["changes"] = self.memo.get("changes", 0) + 1
                if self.memo["changes"] > policy.MAX_CHANGES:
                    return self._to_human("Slot changed too many times")
            note = ". ".join(self.memo.get("notes", []))
            steps["reattempt"] = booked | ({"note": note} if note else {})
        elif r.when and not steps:
            self.memo["proposal"] = []
            self._expect("when")
            return self._ask_rest(check)

        self.memo["proposal"] = [{"action": a, "payload": p} for a, p in steps.items()]
        self._expect("confirm")
        key = "check_" + next(iter(steps)) + ("_when" if len(steps) > 1 and "reattempt" in steps else "")
        if list(steps) == ["address", "prepaid"] or list(steps) == ["address", "prepaid", "reattempt"]:
            self.lead.append(self._t("check_prepaid", amount=self._facts()["amount"]).split("?")[0] + "?")
        values = {"amount": self._facts()["amount"]}
        if "address" in steps:
            values["address"] = speech.address_line(steps["address"])
        if "reattempt" in steps:
            values |= {
                "day": speech.day_name(check.day, self.conv.language),
                "slot": speech.slot_name(check.slot, self.conv.language),
            }
        record(self.db, self.conv, "proposed", steps=self.memo["proposal"], moved=check.problem)
        return self._tell(key, choices=[self._yes()], **values)

    def _ask_when_or_rest(self) -> None:
        """Ask only for what is missing. If they gave us a day already, do not make them repeat it."""
        kept = self.memo.get("when") or {}
        if self.memo.get("done") or bool(kept.get("day")) == bool(kept.get("slot")):
            return self._tell("ask_when", choices=self._slot_choices())
        day = date.fromisoformat(kept["day"]) if kept.get("day") else None
        return self._ask_rest(policy.check_slot(day, kept.get("slot"), False, clock.now()))

    def _ask_rest(self, check: policy.SlotCheck) -> None:
        if check.day:
            return self._tell(
                "ask_slot", day=speech.day_name(check.day, self.conv.language), choices=self._slot_choices(check.day)
            )
        if check.slot:
            return self._tell(
                "ask_day",
                slot=speech.slot_name(check.slot, self.conv.language),
                days=self._days_text(check.slot),
                choices=self._slot_choices(slot=check.slot),
            )
        return self._tell("ask_when", choices=self._slot_choices())

    def _propose_return(self, never_ordered: bool) -> None:
        self.memo["proposal"] = [
            {"action": "rto", "payload": {"reason": "customer_did_not_order" if never_ordered else "customer_refused"}}
        ]
        self._expect("confirm")
        record(self.db, self.conv, "proposed", steps=self.memo["proposal"])
        self._tell("check_rto_household" if never_ordered else "check_rto", choices=[self._yes()])

    # --- addresses ----------------------------------------------------------------------------------

    def _address(self, r: Reading) -> dict | None:
        """A complete, serviceable address; {} if the message is not about one; None if we asked for more."""
        parts, draft = r.address, self.memo.get("draft") or {}
        if not parts:
            if r.wrong_address and not (r.when or r.prepaid or r.yes) or (r.no and self.memo.get("expecting") == "address"):
                self.memo["proposal"], self.memo["draft"] = [], {}
                self._expect("address")
                self._tell("ask_address")
                return None
            if draft and self.memo.get("expecting") in ("house", "landmark", "pincode") and (r.yes or r.no or r.empty):
                return self._missing(draft)
            return {}
        filed = self.ship.ndr.get("address") or {}
        previous = next((s["payload"] for s in self.memo.get("proposal") or [] if s["action"] == "address"), None)
        draft = dict(draft or previous or {})
        if parts.line1:
            draft["line1"] = (
                with_house(draft.get("line1") or filed.get("line1", ""), parts.line1) if parts.house_only else parts.line1
            )
            if parts.house_only:
                draft.setdefault("pincode", filed.get("pincode"))
        if parts.landmark or parts.no_landmark:
            draft["landmark"] = parts.landmark
        # Correcting one detail does not mean the rest of the filed address is wrong.
        only_detail = (
            not parts.line1 and not draft.get("line1") and bool(parts.pincode or parts.bad_pincode) != bool(parts.landmark)
        )
        if only_detail and filed.get("line1"):
            draft["line1"] = filed["line1"]
            if parts.landmark:
                draft.setdefault("pincode", filed.get("pincode"))
        if parts.city:
            draft["named_city"] = parts.city
        self.memo["draft"] = draft
        if parts.bad_pincode:
            draft.pop("pincode", None)
            return self._reject_pincode("bad_pincode", parts.bad_pincode)
        if parts.pincode:
            try:
                known = self.tms.pincode(parts.pincode)
            except TmsUnavailable:
                known = {"valid": True, "serviceable": True}  # the TMS checks again when we write
            if not known.get("serviceable"):
                draft.pop("pincode", None)
                return self._reject_pincode("not_served" if known.get("valid") else "bad_pincode", parts.pincode)
            draft["pincode"] = parts.pincode
        return self._missing(draft)

    def _missing(self, draft: dict) -> dict | None:
        for field, ready in (("house", draft.get("line1")), ("landmark", "landmark" in draft), ("pincode", draft.get("pincode"))):
            if not ready:
                self.memo["proposal"] = []
                self._expect(field)
                self._tell("ask_" + field)
                return None
        filed = self.ship.ndr.get("address") or {}
        pincode = draft["pincode"]
        city = CITY_BY_PREFIX.get(pincode[:3]) or draft.get("named_city") or filed.get("city", "")
        self.memo["draft"] = {}
        return {"line1": draft["line1"], "landmark": draft["landmark"], "city": city, "pincode": pincode}

    def _reject_pincode(self, key: str, pincode: str) -> None:
        self.memo["proposal"] = []
        self.memo["bad_pincodes"] = self.memo.get("bad_pincodes", 0) + 1
        record(self.db, self.conv, "pincode_rejected", pincode=pincode, why=key)
        self._expect("pincode")
        if self.memo["bad_pincodes"] > 3:
            self._to_human("Could not get a deliverable pincode")
        else:
            self._tell(key, pincode=pincode)

    # --- acting -------------------------------------------------------------------------------------

    def _execute(self, steps: list[dict], actor: str = "agent", approved: bool = False) -> None:
        self.memo["proposal"] = []
        self._expect("")
        if not approved:
            modes = {self.settings["actions"].get(a, "auto") for a in _actions(steps)}
            if "off" in modes:
                self.memo["proposal"] = steps
                return self._to_human("This brand does not allow the agent to do this")
            if "approve" in modes:
                self.memo["awaiting"] = steps
                self.conv.state = "approval"
                record(self.db, self.conv, "approval_requested", steps=steps)
                return self._tell("needs_approval")
        self._save()  # so the desk sees "sent", not "asked", while we wait for the TMS
        ledger = Ledger(self.db, self.tms, actor)
        for n, step in enumerate(steps):
            outcome = ledger.write(self.conv.awb, step["action"], step["payload"], self.conv.id)
            if outcome.state != "confirmed":
                return self._not_confirmed(outcome, step, steps[n + 1 :])
            self._confirmed(outcome.receipt, actor)
        self._after(steps)

    def _confirmed(self, receipt: Receipt, actor: str = "agent") -> None:
        self.conv.outcome = receipt.action
        self.conv.resolved_at = self.conv.resolved_at or clock.now()
        self.conv.state = "done"
        self.memo["done"] = True
        self.ship.snapshot = {**(self.ship.snapshot or {}), **receipt.record}
        record(self.db, self.conv, "written", actor=actor, action=receipt.action, entry=receipt.entry_id)
        self._commit(receipt)

    def _after(self, steps: list[dict]) -> None:
        """A fixed address or a payment link still needs a day before a courier will move."""
        if "reattempt" in _actions(steps) or "rto" in _actions(steps):
            return
        booked = Ledger(self.db, self.tms).confirmed(self.conv.awb, "reattempt")
        if booked:
            return
        self._expect("when")
        self._tell("ask_when", choices=self._slot_choices())

    def _not_confirmed(self, outcome: Outcome, step: dict, rest: list[dict]) -> None:
        if outcome.state in ("unknown", "busy"):
            self.conv.state = "confirming"
            self.memo["unsettled"] = [step, *rest]
            self._schedule("settle", timedelta(seconds=20))
            return self._tell("holding")
        record(self.db, self.conv, "write_rejected", action=step["action"], code=outcome.code)
        if outcome.code == "OPTED_OUT":
            self.conv.state = "opted_out"
            return None
        if outcome.code == "NOT_SERVICEABLE":
            pincode = step["payload"]["pincode"]
            self.memo["draft"] = {k: v for k, v in step["payload"].items() if k in ("line1", "landmark")}
            return self._reject_pincode("not_served", pincode)
        if outcome.code in ("SUNDAY", "BAD_DATE", "BAD_SLOT"):
            self.memo["when"] = {}
            self._expect("when")
            return self._tell("ask_when", choices=self._slot_choices())
        return self._to_human(f"TMS refused the update ({outcome.code})")

    def settle(self, conversation_id: str) -> bool:
        """Called by the worker: finish what an outage interrupted. True once nothing is left open."""
        with _locks[conversation_id]:
            self._load(conversation_id)
            steps = self.memo.get("unsettled")
            if not steps or self.conv.state == "opted_out":
                return True
            ledger = Ledger(self.db, self.tms)
            while steps:
                outcome = ledger.write(self.conv.awb, steps[0]["action"], steps[0]["payload"], self.conv.id, budget=30)
                if outcome.state in ("unknown", "busy"):
                    self.memo["unsettled"] = steps
                    self._save()
                    return False
                step, steps = steps[0], steps[1:]
                self.memo["unsettled"] = steps
                if outcome.state == "rejected":
                    self.memo["unsettled"] = []
                    self._not_confirmed(outcome, step, [])
                    break
                self._confirmed(outcome.receipt)
                if not steps:
                    self._after([step])
            self._save()
            return True

    def approve(self, conversation_id: str, who: str, yes: bool) -> list[Message]:
        with _locks[conversation_id]:
            self._load(conversation_id)
            steps = self.memo.pop("awaiting", None)
            if not steps:
                return []
            record(self.db, self.conv, "approved" if yes else "declined", actor=who, steps=steps)
            self.conv.state = "open"
            if yes:
                self._execute(steps, actor=who, approved=True)
            else:
                self._take_over(who, "Declined the agent's proposal")
            self._save()
            return self.out

    # --- endings ------------------------------------------------------------------------------------

    def _opt_out(self) -> None:
        # Silence first. The TMS call can fail; our promise to stop cannot depend on it.
        for subject in _subjects(self.ship, self.conv.channel):
            self.db.merge(OptOut(tenant=self.conv.tenant, subject=subject, at=clock.now()))
        self._tell("opted_out")
        self.conv.state, self.conv.outcome = "opted_out", "opt_out"
        self.conv.resolved_at = self.conv.resolved_at or clock.now()
        self.memo |= {"proposal": [], "unsettled": [], "awaiting": None}
        self._cancel_jobs()
        record(self.db, self.conv, "opted_out", actor="customer")
        self.db.commit()
        ledger = Ledger(self.db, self.tms)
        ledger.settle_by_reading(self.conv.awb)
        outcome = ledger.write(self.conv.awb, "opt_out", {}, self.conv.id)
        if outcome.state == "confirmed":
            record(self.db, self.conv, "written", action="opt_out", entry=outcome.entry_id)

    def _close_politely(self) -> None:
        self._cancel_jobs()
        self.memo["proposal"] = []
        self.lead = []
        self._tell("close_politely", contact=self.settings["contact"])
        if not self.conv.outcome:
            self.conv.state, self.conv.outcome = "closed", "closed"
            self.conv.resolved_at = clock.now()
        record(self.db, self.conv, "closed_politely")

    def _to_human(self, why: str) -> None:
        self.lead = [t for t in self.lead if t]
        self.conv.owner, self.conv.handover_reason, self.conv.state = "human", why, "human"
        self._cancel_jobs()
        record(self.db, self.conv, "handed_to_desk", why=why)
        self._tell("handover")

    def _redirect(self) -> None:
        self.memo["strays"] = self.memo.get("strays", 0) + 1
        if self.memo["strays"] >= 4:
            return self._to_human("Keeps going off topic")
        self.lead.append(self._t("redirect", brand=self.ship.brand))
        return self._ask_again()

    def _unclear(self) -> None:
        self.memo["misses"] = self.memo.get("misses", 0) + 1
        if self.memo["misses"] >= 3:
            return self._to_human("Agent could not understand the customer")
        self.lead.append(self._t("unclear"))
        return self._ask_again()

    def _ask_again(self) -> None:
        """Repeat the open question, including any proposal still waiting for a yes."""
        expecting, proposal = self.memo.get("expecting", ""), self.memo.get("proposal") or []
        if proposal:
            last = self.db.scalars(
                select(Message)
                .where(Message.conversation_id == self.conv.id, Message.template.like("check_%"))
                .order_by(Message.id.desc())
            ).first()
            if last and _actions(proposal) == ["rto"]:
                return self._tell("check_rto", choices=[self._yes()])
            if last:
                steps = {s["action"]: s["payload"] for s in proposal}
                when = steps.get("reattempt")
                values = {"amount": self._facts()["amount"], "address": speech.address_line(steps.get("address", {}))}
                if when:
                    values |= {
                        "day": speech.day_name(date.fromisoformat(when["date"]), self.conv.language),
                        "slot": speech.slot_name(when["slot"], self.conv.language),
                    }
                return self._tell(last.template, choices=[self._yes()], **values)
        if expecting in ("address", "house", "landmark", "pincode"):
            return self._tell("ask_" + expecting)
        return self._ask_when_or_rest()

    # --- silence ------------------------------------------------------------------------------------

    def remind(self, conversation_id: str) -> list[Message]:
        """One reminder, ever. After that the desk decides."""
        with _locks[conversation_id]:
            self._load(conversation_id)
            if not self._still_waiting() or self.conv.reminded_at:
                return []
            pending = self.memo.get("proposal")
            question = self._question()
            self._tell(
                "reminder", brand=self.ship.brand, question=question, choices=[self._yes()] if pending else self._slot_choices()
            )
            self.conv.reminded_at = clock.now()
            record(self.db, self.conv, "reminded")
            self._schedule("give_up", timedelta(minutes=self.settings["handover_minutes"]))
            self._save()
            return self.out

    def _question(self) -> str:
        kept, self.out, self.lead = self.out, [], []
        self._ask_again()
        text = self.out[-1].text
        for m in self.out:
            self.db.expunge(m) if m in self.db.new else self.db.delete(m)
        self.out = kept
        return text

    def give_up(self, conversation_id: str) -> None:
        with _locks[conversation_id]:
            self._load(conversation_id)
            if self._still_waiting():
                self.conv.owner, self.conv.state = "human", "human"
                self.conv.handover_reason = "No reply after one reminder"
                self.conv.outcome = self.conv.outcome or "no_reply"
                record(self.db, self.conv, "handed_to_desk", why=self.conv.handover_reason)
                self._save()

    def _still_waiting(self) -> bool:
        if self.conv.owner == "human" or self.conv.state in ("opted_out", "closed", "confirming", "approval"):
            return False
        return bool(self.memo.get("expecting"))

    def _remind_later(self) -> None:
        self._schedule("remind", timedelta(minutes=self.settings["reminder_minutes"]))

    def _schedule(self, kind: str, delay: timedelta) -> None:
        due = clock.now() + delay
        if kind in ("remind", "give_up"):
            due = policy.next_contact_time(self.settings, due) if kind == "remind" else due
        self.db.add(Job(kind=kind, ref=self.conv.id, run_at=due))

    def _cancel_jobs(self) -> None:
        for job in self.db.scalars(select(Job).where(Job.ref == self.conv.id, Job.state == "waiting")):
            job.state = "cancelled"

    # --- people -------------------------------------------------------------------------------------

    def take_over(self, conversation_id: str, who: str) -> None:
        with _locks[conversation_id]:
            self._load(conversation_id)
            if self.conv.state != "opted_out":
                self._take_over(who, self.conv.handover_reason or "Taken over by the desk")
            self._save()

    def _take_over(self, who: str, why: str) -> None:
        self.conv.owner, self.conv.state, self.conv.handover_reason = "human", "human", why
        self.conv.taken_over_at = clock.now()
        self._cancel_jobs()
        record(self.db, self.conv, "taken_over", actor=who, why=why)

    def hand_back(self, conversation_id: str, who: str) -> list[Message]:
        with _locks[conversation_id]:
            self._load(conversation_id)
            if self.conv.state == "opted_out":
                return []
            self._stop_desk_clock()
            self.conv.owner, self.conv.handover_reason = "agent", None
            self.conv.state = "done" if self.conv.outcome in (*RESCUES, "rto") else "open"
            self.memo |= {"misses": 0, "strays": 0, "bad_pincodes": 0}
            record(self.db, self.conv, "handed_back", actor=who)
            self.lead = []
            if self.conv.state == "open":
                self._ask_again()
            self._save()
            return self.out

    def _stop_desk_clock(self) -> None:
        if self.conv.taken_over_at:
            self.conv.desk_seconds += (clock.now() - self.conv.taken_over_at).total_seconds()
            self.conv.taken_over_at = None

    def person_says(self, conversation_id: str, who: str, text: str) -> list[Message]:
        with _locks[conversation_id]:
            self._load(conversation_id)
            if self.conv.state == "opted_out":
                raise PermissionError("This customer opted out. No one may message them.")
            self._post("human", text, None)
            record(self.db, self.conv, "desk_replied", actor=who)
            self._save()
            return self.out

    def person_acts(self, conversation_id: str, who: str, action: str, payload: dict) -> Outcome:
        """A person's changes go through the same ledger as the agent's, with the same protection."""
        with _locks[conversation_id]:
            self._load(conversation_id)
            outcome = Ledger(self.db, self.tms, who).write(self.conv.awb, action, payload, self.conv.id)
            if outcome.receipt and self.conv.state != "opted_out":
                self._stop_desk_clock()
                self.lead = []
                self._confirmed(outcome.receipt, who)
                self.memo |= {"proposal": [], "awaiting": None}
                self._expect("")
                self.conv.state = "human" if self.conv.owner == "human" else "done"
            elif not outcome.receipt:
                record(self.db, self.conv, "write_rejected", actor=who, action=action, code=outcome.code or outcome.state)
            self._save()
            return outcome

    # --- sending ------------------------------------------------------------------------------------

    def _t(self, key: str, **values) -> str:
        return speech.say(key, self.conv.language, self.settings["tone"], **values)

    def _expect(self, what: str) -> None:
        self.memo["expecting"] = what

    def _tell(self, key: str, choices: list | None = None, **values) -> None:
        self._flush(key, self._t(key, **values), choices)

    def _flush(self, key: str, text: str = "", choices: list | None = None) -> None:
        parts = [*self.lead, text] if hasattr(self, "lead") else [text]
        self.lead = []
        self._send(" ".join(p for p in parts if p), key, choices)

    def _commit(self, receipt: Receipt) -> None:
        lead = " ".join(getattr(self, "lead", []))
        self.lead = []
        self._post(
            "agent", (lead + " " + speech.commit(receipt, self.conv.language)).strip(), "commit_" + receipt.action, receipt
        )

    def _send(self, text: str, key: str, choices: list | None = None) -> None:
        self._post("agent", text, key, choices=choices)

    def _post(self, author: str, text: str, key: str | None, receipt: Receipt | None = None, choices: list | None = None) -> None:
        if self.conv.state == "opted_out":
            raise PermissionError("Tried to message a customer who opted out")
        message = Message(
            conversation_id=self.conv.id,
            author=author,
            text=text,
            template=key,
            at=clock.now(),
            receipt_id=receipt.entry_id if receipt else None,
            choices=choices,
        )
        self.db.add(message)
        self.out.append(message)

    # --- quick replies ------------------------------------------------------------------------------

    def _yes(self) -> dict:
        label = {"en": "Yes", "hinglish": "Haan", "hi": "हाँ", "ta": "ஆம்"}[self.conv.language]
        return {"label": label, "send": label}

    def _choices(self, reason: str) -> list | None:
        if reason == "ADDRESS_ISSUE":
            return None
        choices = self._slot_choices()
        if reason == "COD_NOT_READY":
            label = {"en": "Pay online", "hinglish": "Online pay karna hai", "hi": "ऑनलाइन भुगतान", "ta": "ஆன்லைனில் செலுத்த"}
            choices = [{"label": label[self.conv.language], "send": label[self.conv.language]}, *choices[:2]]
        return choices

    def _slot_choices(self, day: date | None = None, slot: str | None = None) -> list[dict]:
        language, out = self.conv.language, []
        for d, slots in policy.available(clock.now()).items():
            for s in slots:
                if day in (None, d) and slot in (None, s):
                    out.append(
                        {
                            "label": f"{speech.day_name(d, language)}, {speech.slot_name(s, language)}",
                            "send": f"{d.day} {d:%b} {s}",
                        }
                    )
        return out[:3]

    def _days_text(self, slot: str | None = None) -> str:
        days = [d for d, slots in policy.available(clock.now()).items() if slot is None or slot in slots]
        return "; ".join(speech.day_name(d, self.conv.language) for d in days)


def _actions(steps: list[dict]) -> list[str]:
    return [s["action"] for s in steps]


def _same_slot(a: dict, b: dict) -> bool:
    return (a["date"], a["slot"]) == (b["date"], b["slot"])


def shipment_from(db: Session, tenant: str, ndr: dict) -> Shipment:
    ship = db.get(Shipment, (tenant, ndr["awb"])) or Shipment(tenant=tenant, awb=ndr["awb"])
    address, attempted = ndr.get("address") or {}, ndr.get("attempted_at")
    ship.ndr_id, ship.brand, ship.reason = ndr.get("ndr_id", ""), ndr.get("brand", ""), ndr.get("reason_code", "")
    ship.attempt_no, ship.city, ship.pincode = ndr.get("attempt_no", 1), address.get("city", ""), address.get("pincode", "")
    ship.attempted_at = datetime.fromisoformat(attempted.replace("Z", "+00:00")) if attempted else None
    ship.ndr = ndr
    db.add(ship)
    return ship
