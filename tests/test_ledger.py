import threading
import time
from datetime import timedelta

import httpx
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from app import clock, db
from app.db import LedgerEntry
from app.ledger import Ledger, Receipt, matches, reconcile
from app.tms import BACKGROUND, CUSTOMER, TmsClient, TmsRejected
from app.tms.fake import FakeTms, fake_client
from app.tms.quota import Quota


def weekday(offset=1):
    day = clock.now().date() + timedelta(days=offset)
    return (day if day.weekday() != 6 else day + timedelta(days=1)).isoformat()


def booking(slot="evening"):
    return {"date": weekday(), "slot": slot}


@pytest.mark.parametrize(
    "faults,proof",
    [
        ([], "response"),
        (["lost"], "replay"),
        (["error"], "replay"),
        (["lost", "error"], "read"),
        (["error", "error", "lost"], "read"),
        (["lost", "lost", "lost", "lost"], "read"),
    ],
)
def test_one_booking_however_the_response_goes_missing(session, tms, fake, faults, proof):
    awb = fake.add()
    fake.faults = faults
    outcome = Ledger(session, tms).write(awb, "reattempt", booking())
    assert outcome.state == "confirmed"
    assert len(fake.events(awb, "REATTEMPT_SCHEDULED")) == 1
    assert session.get(LedgerEntry, outcome.entry_id).proof == proof


def test_asking_twice_books_once(session, tms, fake):
    awb = fake.add()
    ledger = Ledger(session, tms)
    first, second = ledger.write(awb, "reattempt", booking()), ledger.write(awb, "reattempt", booking())
    assert first.entry_id == second.entry_id
    assert len(fake.events(awb, "REATTEMPT_SCHEDULED")) == 1


def test_changing_back_to_an_earlier_slot_is_a_real_write(session, tms, fake):
    awb = fake.add()
    ledger = Ledger(session, tms)
    for slot in ("evening", "morning", "evening"):
        assert ledger.write(awb, "reattempt", booking(slot)).state == "confirmed"
    assert fake.shipments[awb]["next_attempt"]["slot"] == "evening"


def test_a_200_with_someone_elses_booking_is_not_a_receipt(session, tms, fake):
    """The sandbox answers a reused key with the original booking and a 200."""
    awb = fake.add()
    stale = {"next_attempt": {"date": weekday(), "slot": "morning"}}
    assert not matches("reattempt", booking("evening"), stale)
    fake._write = lambda request, path: (200, {**fake.shipments[awb], **stale})
    outcome = Ledger(session, tms).write(awb, "reattempt", booking("evening"))
    assert outcome.state == "rejected" and outcome.code == "STATE_MISMATCH" and outcome.receipt is None


def test_receipts_cannot_be_forged():
    with pytest.raises(TypeError):
        Receipt("x", "reattempt", {"next_attempt": booking()})


def test_outage_leaves_an_open_question_that_reconciliation_answers(session, tms, fake):
    awb = fake.add()
    fake.faults = ["lost"] + ["error"] * 500
    fake_read, fake._read = fake._read, lambda *a: (500, {})
    outcome = Ledger(session, tms).write(awb, "reattempt", booking(), budget=0.2)
    assert outcome.state == "unknown" and outcome.receipt is None
    assert Ledger(session, tms).write(awb, "rto", {"reason": "x"}, budget=0.05).state == "busy"
    fake.faults, fake._read = [], fake_read
    reconcile(session, lambda tenant: tms)
    assert session.get(LedgerEntry, outcome.entry_id).state == "confirmed"
    assert len(fake.events(awb, "REATTEMPT_SCHEDULED")) == 1


class Crash(BaseException):
    pass


@pytest.mark.parametrize("moment", ["before_send", "after_send"])
def test_crash_then_restart_books_once(database, fake, moment):
    awb, key = fake.add(), "crash-" + moment
    tms = fake_client(fake, key)
    real = tms.send

    def dying(*a, **kw):
        if moment == "after_send":
            real(*a, **kw)
        raise Crash

    tms.send = dying
    with pytest.raises(Crash), db.session() as s:
        Ledger(s, tms).write(awb, "reattempt", booking())
    with db.session() as s:  # a new process: nothing in memory survives
        restarted = fake_client(fake, key)
        done = [e for e in reconcile(s, lambda t: restarted, limit=500) if e.awb == awb]
        assert [e.state for e in done] == ["confirmed"]
    assert len(fake.events(awb, "REATTEMPT_SCHEDULED")) == 1


def test_two_workers_racing_book_once(database, fake):
    awb = fake.add()
    tms, results = fake_client(fake, "race"), []
    gate = threading.Barrier(4)

    def work():
        with db.session() as s:
            gate.wait()
            results.append(Ledger(s, tms).write(awb, "reattempt", booking()).state)

    threads = [threading.Thread(target=work) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert "confirmed" in results
    assert len(fake.events(awb, "REATTEMPT_SCHEDULED")) == 1


@settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(
    faults=st.lists(st.sampled_from(["lost", "error", "limit", "ok"]), max_size=9),
    slots=st.lists(st.sampled_from(["morning", "evening"]), min_size=1, max_size=3),
)
def test_any_mix_of_faults_leaves_one_event_per_distinct_change(database, faults, slots):
    fake = FakeTms(faults=faults)
    awb = fake.add()
    tms = fake_client(fake, "prop-" + awb)
    with db.session() as s:
        for slot in slots:
            assert Ledger(s, tms).write(awb, "reattempt", booking(slot)).state == "confirmed"
    changes = 1 + sum(a != b for a, b in zip(slots, slots[1:], strict=False))
    assert len(fake.events(awb, "REATTEMPT_SCHEDULED")) == changes
    assert fake.shipments[awb]["next_attempt"]["slot"] == slots[-1]


def test_rejections_are_final_and_not_retried(session, tms, fake):
    awb = fake.add()
    outcome = Ledger(session, tms).write(awb, "reattempt", {"date": "2020-01-01", "slot": "evening"})
    assert (outcome.state, outcome.code) == ("rejected", "BAD_DATE")
    assert len(fake.calls) == 1


def test_every_page_is_read_once(tms, fake):
    for _ in range(123):
        fake.add()
    assert len({r["ndr_id"] for r in tms.open_ndrs()}) == 123
    assert len(fake.calls) == 3


def test_reads_survive_errors_and_429():
    fake = FakeTms(fault_rate=0.4, seed=3)
    awb = fake.add()
    assert fake_client(fake, "flaky").shipment(awb)["awb"] == awb


def test_429_waits_for_retry_after():
    replies = [httpx.Response(429, headers={"Retry-After": "0.2"}), httpx.Response(200, json={"ok": 1})]
    client = TmsClient("k", base_url="http://t", quota=Quota(100), transport=httpx.MockTransport(lambda r: replies.pop(0)))
    started = time.monotonic()
    assert client.send("GET", "/x") == {"ok": 1}
    assert time.monotonic() - started >= 0.2


def test_4xx_is_not_retried(tms):
    with pytest.raises(TmsRejected) as e:
        tms.shipment("NOPE")
    assert e.value.code == "NOT_FOUND"


def test_quota_is_never_exceeded_and_customers_go_first():
    quota, order = Quota(10, window=0.4), []
    for _ in range(10):
        quota.take(CUSTOMER)

    def want(priority):
        quota.take(priority)
        order.append(priority)

    threads = [threading.Thread(target=want, args=(BACKGROUND,)) for _ in range(2)]
    [t.start() for t in threads]
    time.sleep(0.05)
    late = [threading.Thread(target=want, args=(CUSTOMER,)) for _ in range(3)]
    [t.start() for t in late]
    [t.join() for t in threads + late]
    assert order[:3] == [CUSTOMER] * 3


def test_background_leaves_room_for_customers():
    quota = Quota(10, window=30)
    taken = 0
    while quota.take(BACKGROUND, timeout=0.01):
        taken += 1
    assert taken == 2
    assert quota.take(CUSTOMER, timeout=0.01)
