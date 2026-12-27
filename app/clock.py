"""One place that knows what time it is, so tests and replays can choose."""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30), "IST")
_frozen: ContextVar[datetime | None] = ContextVar("frozen_now", default=None)


def now() -> datetime:
    return (_frozen.get() or datetime.now(UTC)).astimezone(IST)


@contextmanager
def at(moment: datetime):
    token = _frozen.set(moment)
    try:
        yield
    finally:
        _frozen.reset(token)
