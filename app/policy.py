"""The rules of the business. No language, no model, no network."""
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy.orm import Session

from .db import BrandPolicy

WINDOW_DAYS = 3
SLOTS = ("morning", "afternoon", "evening")
# The TMS takes a same-day slot at any hour. We stop once the slot has begun, because a courier
# cannot honour it. Dellivery has not given us its real cut-offs, so these are our assumption.
SAME_DAY_CUTOFF = {"morning": 9, "afternoon": 12, "evening": 17}
MAX_CHANGES = 2

DEFAULTS = {
    "tone": "friendly",
    "languages": ["en", "hinglish", "hi", "ta"],
    "actions": {"reattempt": "auto", "address": "auto", "prepaid": "auto", "rto": "auto"},  # auto | approve | off
    "quiet_from": 21, "quiet_to": 9,
    "reminder_minutes": 120, "handover_minutes": 120,
    "contact": "support@dellivery.example",
}


def for_brand(db: Session, brand: str, override: dict | None = None) -> dict:
    row = db.get(BrandPolicy, brand)
    merged = {**DEFAULTS, **(row.settings if row else {}), **(override or {})}
    merged["actions"] = {**DEFAULTS["actions"], **merged["actions"]}
    return merged


def available(now: datetime) -> dict[date, list[str]]:
    """Every day and slot we may offer right now."""
    out = {}
    for n in range(WINDOW_DAYS + 1):
        day = now.date() + timedelta(days=n)
        if day.weekday() == 6:
            continue
        slots = [s for s in SLOTS if n > 0 or now.hour < SAME_DAY_CUTOFF[s]]
        if slots:
            out[day] = slots
    return out


@dataclass
class SlotCheck:
    day: date | None = None
    slot: str | None = None
    problem: str | None = None  # template key explaining why the request was moved
    options: dict[date, list[str]] = field(default_factory=dict)


def check_slot(day: date | None, slot: str | None, too_far: bool, now: datetime) -> SlotCheck:
    """Keep what is possible, and move the rest to the nearest thing that is."""
    options = available(now)
    if too_far and day is None:
        return SlotCheck(None, slot, "too_far", options)
    if day is None:
        return SlotCheck(None, slot, None, options)
    fits = [d for d in options if slot is None or slot in options[d]]
    if day in fits:
        return SlotCheck(day, slot, None, options)
    if day > now.date() + timedelta(days=WINDOW_DAYS):
        problem, moved = "too_far", fits[-1]
    else:
        problem = "no_sunday" if day.weekday() == 6 else "slot_passed"
        moved = next((d for d in fits if d > day), fits[-1])
    return SlotCheck(moved, slot, problem, options)


def in_quiet_hours(settings: dict, now: datetime) -> bool:
    start, end = settings["quiet_from"], settings["quiet_to"]
    if start == end:
        return False
    return (start <= now.hour or now.hour < end) if start > end else start <= now.hour < end


def next_contact_time(settings: dict, now: datetime) -> datetime:
    if not in_quiet_hours(settings, now):
        return now
    opening = now.replace(hour=settings["quiet_to"], minute=0, second=0, microsecond=0)
    return opening if opening > now else opening + timedelta(days=1)
