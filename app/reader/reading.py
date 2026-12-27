"""Turns one customer message into structured fields. It decides nothing."""
import re
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta

from . import address as addr
from . import words as w
from .text import clean, fold, language_of


@dataclass
class Reading:
    language: str = "en"
    opt_out: bool = False
    abuse: bool = False
    money_off: bool = False
    cancel: bool = False
    not_ordered: bool = False
    prepaid: bool = False
    cash: bool = False
    human: bool = False
    paid: bool = False
    dispute: bool = False
    info: bool = False
    off_topic: bool = False
    yes: bool = False
    no: bool = False
    unsure: bool = False
    wrong_address: bool = False
    same_address: bool = False
    day: date | None = None
    too_far: bool = False
    either: bool = False       # offered us a choice of days
    slot: str | None = None
    any_time: bool = False
    address: addr.AddressParts = field(default_factory=addr.AddressParts)
    notes: list[str] = field(default_factory=list)
    source: str = "rules"

    @property
    def when(self) -> bool:
        return bool(self.day or self.slot or self.too_far or self.either or self.any_time)

    @property
    def empty(self) -> bool:
        flags = (self.opt_out, self.abuse, self.money_off, self.cancel, self.not_ordered, self.prepaid, self.cash,
                 self.human, self.paid, self.dispute, self.info, self.off_topic, self.yes, self.no, self.unsure,
                 self.wrong_address, self.same_address, self.when, self.address, self.notes)
        return not any(flags)

    @property
    def half_understood(self) -> bool:
        """A day without a slot, or the reverse. The message may hold the rest in words we do not know."""
        return bool(self.day) != bool(self.slot) and not (self.too_far or self.either or self.any_time)

    def summary(self) -> dict:
        """For the event log: what was understood, leaving out anything empty."""
        data = {k: v for k, v in asdict(self).items() if v and k != "address"}
        if self.day:
            data["day"] = self.day.isoformat()
        parts = {k: v for k, v in asdict(self.address).items() if v}
        return data | ({"address": parts} if parts else {})


def read(text: str, today: date, language: str = "en", expecting: str = "") -> Reading:
    """`expecting`: "", "confirm", "when", "address", "house", "landmark" or "pincode"."""
    raw, t = clean(text), fold(text)
    out = Reading(language=language_of(raw, language))
    if w.OPT_OUT.search(t):
        out.opt_out = True
        return out
    t = w.GREETING_TIME.sub(" ", t)

    collecting = expecting in ("address", "house", "landmark", "pincode")
    out.wrong_address = bool(w.ADDRESS_TOPIC.search(t)) and not w.SAME_ADDRESS.search(t)
    out.same_address = bool(w.SAME_ADDRESS.search(t))
    if collecting or out.wrong_address or addr._BARE_PIN.search(raw) or w.DWELLING.search(t):
        parts = addr.parse(raw, expecting if collecting else "")
        # While collecting, "tomorrow evening" is still a time and "cancel it" is still a cancellation.
        looks_like_talk = not re.search(r"\d", raw) and _is_talk(t)
        if not looks_like_talk:
            out.address = parts
    out.notes = [note for note, p in w.NOTES.items() if p.search(t)] if not out.address.line1 else []

    if not out.address:
        _read_when(t, today, out)
    elif not collecting or out.address.line1:
        # "Flat 302 ..., 560038. Come tomorrow evening": take times only from address-free sentences.
        rest = " . ".join(s for s in re.split(r"[.!?।]\s+", t) if not re.search(r"\d{3,}|" + w.ADDRESS_TOPIC.pattern, s))
        _read_when(rest, today, out)

    keep = bool(w.KEEP_IT.search(t))
    out.not_ordered = bool(w.NOT_ORDERED.search(t))
    strong = bool(w.CANCEL.search(t))
    weak = bool(w.DONT_WANT.search(w.NOT_THEN.sub(" ", t)))
    out.prepaid = bool(w.PREPAID.search(t)) and not w.NOT_PREPAID.search(t)
    out.cash = bool(w.NOT_PREPAID.search(t))
    if out.prepaid and out.day == today and not out.slot:
        out.day = None  # "send the link, I'll pay now" is not a delivery date
    out.cancel = not keep and (strong or out.not_ordered or (weak and not out.when and not out.cash and not out.prepaid))
    out.money_off = bool(w.MONEY_OFF.search(t))
    if out.money_off and not out.not_ordered and not re.search(r"\bcancel", t):
        out.cancel = False  # "refund first, then I'll take it" is a negotiation, not a refusal
    out.paid = bool(w.PAID.search(t))
    out.dispute = bool(w.DISPUTE.search(t))
    out.human = bool(w.HUMAN.search(t)) and not out.notes
    out.off_topic = bool(w.OFF_TOPIC.search(t)) and not out.slot and not out.address
    if out.off_topic:
        out.day = None
    out.info = not out.off_topic and bool(w.INFO.search(t) or (w.STATUS.search(t) and not out.when))
    out.unsure = bool(w.UNSURE.search(t)) and not out.when

    out.no = bool(w.NO.search(t)) and not out.address
    out.yes = bool(w.YES.search(t)) and not out.no and not out.cancel
    actionable = out.when or out.cancel or out.prepaid or out.address or out.paid
    out.abuse = bool(w.ABUSE.search(t)) and not actionable and not (out.dispute and not _harsh(t))
    return out


def _harsh(t: str) -> bool:
    return bool(re.search(r"\b(idiots?|useless|hell|stupid|f+u+c+k+|bekaar|pagal)\b|बेकार|पागल|முட்டாள்|பயனற்ற", t))


def _is_talk(t: str) -> bool:
    return any(p.search(t) for p in (w.CANCEL, w.DONT_WANT, w.MONEY_OFF, w.PREPAID, w.HUMAN, w.OFF_TOPIC, w.ABUSE, w.NOT_ORDERED,
                                     w.DISPUTE, w.YES, *(p for _, p in w.DAYS), *w.WEEKDAYS)) or bool(w.INFO.search(t))


def _read_when(t: str, today: date, out: Reading) -> None:
    days: list[date] = []
    slots: list[str] = []
    corrected = bool(w.CORRECTION.search(t))
    t_kept = w.NOT_THEN.sub(" ", t)
    for clause in w.CLAUSE.split(t_kept):
        if not clause or not clause.strip():
            continue
        slot = _slot(clause)
        # "kal ghar pe nahi tha" is about yesterday; "today I'm out" is not a request for today.
        if (w.PAST.search(clause) and not slot) or w.AWAY.search(clause):
            continue
        found, far = _days(clause, today)
        days += found
        out.too_far = out.too_far or far
        slots += slot
        out.any_time = out.any_time or bool(w.ANY_TIME.search(clause))
    distinct = list(dict.fromkeys(days))
    if len(distinct) > 1 and w.EITHER.search(t) and not corrected:
        out.either = True
    elif distinct:
        out.day = days[-1]
    if out.day:
        out.too_far = False
    kinds = list(dict.fromkeys(slots))
    if kinds and not (len(kinds) > 1 and w.EITHER.search(t) and not corrected):
        out.slot = slots[-1]


def _days(clause: str, today: date) -> tuple[list[date], bool]:
    if w.TOO_FAR.search(clause):
        return [], True
    hits: list[tuple[int, date]] = []
    for m in w.IN_DAYS.finditer(clause):
        hits.append((m.start(), today + timedelta(days=int(next(g for g in m.groups() if g)))))
    for m in w.DATE.finditer(clause):
        d = _calendar(m, today)
        if d:
            hits.append((m.start(), d))
    left = clause
    for offset, pattern in w.DAYS:
        for m in pattern.finditer(left):
            hits.append((m.start(), today + timedelta(days=offset)))
        left = pattern.sub(lambda m: " " * len(m[0]), left)
    if not hits:
        for number, pattern in enumerate(w.WEEKDAYS):
            for m in pattern.finditer(clause):
                hits.append((m.start(), today + timedelta(days=(number - today.weekday()) % 7)))
    return [d for _, d in sorted(hits)], False


def _calendar(m: re.Match, today: date) -> date | None:
    a_day, a_month, b_month, b_day, c_day, c_month, nth, tarikh = m.groups()
    day = int(a_day or b_day or c_day or nth or tarikh)
    month = w.MONTHS[a_month or b_month] if (a_month or b_month) else int(c_month) if c_month else today.month
    for year in (today.year, today.year + 1):
        for candidate_month in ([month] if (a_month or b_month or c_month) else [today.month, today.month % 12 + 1]):
            try:
                d = date(year, candidate_month, day)
            except ValueError:
                continue
            if d >= today:
                return d
    return None


def _slot(clause: str) -> list[str]:
    hits = [(m.start(), name) for name, p in w.SLOTS.items() for m in p.finditer(clause)]
    # "afternoon" contains no "noon" match thanks to \b, but "good evening" style leftovers are gone already.
    if not hits:
        for m in w.CLOCK.finditer(clause):
            hour = int(m[1] or m[3] or m[4])
            half = (m[2] or "").replace(".", "")
            if hour > 23:
                continue
            if half == "pm" and hour < 12:
                hour += 12
            elif half != "am" and hour < 8:
                hour += 12  # nobody asks for a 5 o'clock delivery and means dawn
            hits.append((m.start(), "morning" if hour < 12 else "afternoon" if hour < 16 else "evening"))
    return [name for _, name in sorted(hits)]
