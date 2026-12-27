"""Thirty requests a minute is the scarcest thing in this system, so it is spent by priority."""
import heapq
import itertools
import threading
import time
from collections import deque

CUSTOMER, RECONCILE, BACKGROUND = 0, 1, 2
# Background work stops this many requests short, so a customer never queues behind a sync.
RESERVED = {CUSTOMER: 0, RECONCILE: 2, BACKGROUND: 8}


class Quota:
    def __init__(self, per_window: int, window: float = 60.0):
        self.per_window, self.window = per_window, window
        self._spent: deque[float] = deque()
        self._blocked_until = 0.0
        self._waiting: list[tuple[int, int]] = []
        self._ticket = itertools.count()
        self._cond = threading.Condition()

    def _wait_needed(self, priority: int, now: float) -> float:
        while self._spent and self._spent[0] <= now - self.window:
            self._spent.popleft()
        allowed = max(1, self.per_window - RESERVED[priority])
        wait = self._blocked_until - now
        if len(self._spent) >= allowed:
            wait = max(wait, self._spent[len(self._spent) - allowed] + self.window - now)
        return wait

    def take(self, priority: int = CUSTOMER, timeout: float | None = None) -> bool:
        """Block until a request may be sent. Returns False if `timeout` passes first."""
        deadline = None if timeout is None else time.monotonic() + timeout
        me = (priority, next(self._ticket))
        with self._cond:
            heapq.heappush(self._waiting, me)
            try:
                while True:
                    now = time.monotonic()
                    wait = self._wait_needed(priority, now)
                    if self._waiting[0] == me and wait <= 0:
                        self._spent.append(now)
                        return True
                    if deadline is not None and now >= deadline:
                        return False
                    pause = wait if wait > 0 else 1.0
                    if deadline is not None:
                        pause = min(pause, deadline - now)
                    self._cond.wait(max(pause, 0.005))
            finally:
                self._waiting.remove(me)
                heapq.heapify(self._waiting)
                self._cond.notify_all()

    def pause(self, seconds: float) -> None:
        """The server said 429. It counts requests we cannot see, so believe it."""
        with self._cond:
            self._blocked_until = max(self._blocked_until, time.monotonic() + seconds)

    def used(self) -> int:
        with self._cond:
            self._wait_needed(CUSTOMER, time.monotonic())
            return len(self._spent)


_quotas: dict[str, Quota] = {}
_lock = threading.Lock()


def quota_for(tenant: str, per_window: int) -> Quota:
    with _lock:
        return _quotas.setdefault(tenant, Quota(per_window))
