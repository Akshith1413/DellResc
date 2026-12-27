"""Background work: finding new NDRs, contacting customers, reminders, and finishing interrupted writes.

All of it is driven by rows in Postgres, so a restart picks up exactly where the last process stopped.
"""

import logging
import threading
import time
from datetime import timedelta

from sqlalchemy import func, select

from . import clients, clock, config, db, policy
from .agent import Agent, shipment_from
from .db import Conversation, Job, Shipment
from .ledger import reconcile
from .tms import TmsRejected, TmsUnavailable

log = logging.getLogger(__name__)
ACTIVE = ("open", "confirming", "approval", "human")


def ingest(limit: int | None = None) -> int:
    """Copy open NDRs from the TMS. The webhook drops events, so this is the source of truth."""
    tms, new = clients.home(), 0
    with db.session() as s:
        known = set(s.scalars(select(Shipment.awb).where(Shipment.tenant == tms.tenant)))
        for n, row in enumerate(tms.open_ndrs()):
            if row["awb"] not in known:
                shipment_from(s, tms.tenant, row)
                new += 1
            if n % 50 == 49:
                s.commit()
            if limit and n + 1 >= limit:
                break
        s.commit()
    log.info("ingest finished, %d new", new)
    return new


def ingest_one(awb: str) -> bool:
    """A webhook is only a hint. We fetch the NDR ourselves, so a forged call cannot invent one."""
    tms = clients.home()
    row = tms.ndr(awb)
    if row is None:
        return False
    with db.session() as s:
        shipment_from(s, tms.tenant, row)
        s.commit()
    return True


def contact_new(batch: int = 10) -> int:
    """Open conversations for the freshest failures first: they are the ones a courier can still act on."""
    tms, now, opened = clients.home(), clock.now(), 0
    with db.session() as s:
        if config.MAX_ACTIVE_CONVERSATIONS:
            busy = s.scalar(
                select(func.count())
                .select_from(Conversation)
                .where(Conversation.tenant == tms.tenant, Conversation.channel == "chat", Conversation.state.in_(ACTIVE))
            )
            batch = min(batch, config.MAX_ACTIVE_CONVERSATIONS - busy)
        if batch <= 0:
            return 0
        spoken_to = select(Conversation.awb).where(Conversation.tenant == tms.tenant)
        waiting = s.scalars(
            select(Shipment)
            .where(Shipment.tenant == tms.tenant, Shipment.awb.not_in(spoken_to))
            .order_by(Shipment.attempted_at.desc())
            .limit(batch)
        ).all()
        for ship in waiting:
            if not policy.in_quiet_hours(policy.for_brand(s, ship.brand), now):
                Agent(s, tms).start(ship)
                opened += 1
    return opened


def run_due_jobs(only_ref: str | None = None) -> int:
    done = 0
    while True:
        with db.session() as s:
            q = select(Job).where(Job.state == "waiting", Job.run_at <= clock.now())
            if only_ref:
                q = q.where(Job.ref == only_ref)
            job = s.scalars(q.order_by(Job.run_at).limit(1).with_for_update(skip_locked=True)).first()
            if job is None:
                return done
            job.state, job.tries = "running", job.tries + 1
            s.commit()
            try:
                finished = _run(s, job)
            except Exception:
                log.exception("job %s (%s) failed", job.id, job.kind)
                s.rollback()
                finished = False
            if finished or job.tries >= 200:
                job.state = "done" if finished else "failed"
            else:
                job.state = "waiting"
                job.run_at = clock.now() + timedelta(seconds=min(20 * job.tries, 300))
            s.commit()
            done += 1


def _run(s, job: Job) -> bool:
    conv = s.get(Conversation, job.ref)
    agent = Agent(s, clients.for_tenant(conv.tenant))
    if job.kind == "remind":
        agent.remind(conv.id)
    elif job.kind == "give_up":
        agent.give_up(conv.id)
    elif job.kind == "settle":
        return agent.settle(conv.id)
    return True


def recover() -> None:
    """After a crash: jobs that were running go back in the queue."""
    with db.session() as s:
        for job in s.scalars(select(Job).where(Job.state == "running")):
            job.state = "waiting"
        s.commit()


class Worker(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True, name="worker")
        self.stopping = threading.Event()

    def run(self) -> None:
        recover()
        sync = threading.Thread(target=self._sync, daemon=True, name="sync")
        if config.TMS_API_KEY and config.POLL_TMS:
            sync.start()
        while not self.stopping.wait(2):
            try:
                run_due_jobs()
                with db.session() as s:
                    reconcile(s, clients.for_tenant, stale_after=90)
            except Exception:
                log.exception("worker pass failed")

    def _sync(self) -> None:
        last_poll = 0.0
        while not self.stopping.wait(5):
            try:
                if time.monotonic() - last_poll > config.POLL_SECONDS or not last_poll:
                    last_poll = time.monotonic()
                    ingest()
                contact_new()
            except (TmsUnavailable, TmsRejected) as e:
                log.warning("sync postponed: %s", e)
            except Exception:
                log.exception("sync failed")
