"""Behaviour that must hold whatever the wording: silence after STOP, receipts, masking, people."""

import logging
from datetime import datetime, timedelta

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from app import clock, config, db, insight, policy, speech
from app.agent import Agent, shipment_from
from app.db import BrandPolicy, Conversation, Job, Message, OptOut, Shipment
from app.logs import Redact
from app.reader import llm
from app.reader.text import mask
from app.tms.fake import FakeTms, fake_client

MONDAY = datetime(2026, 12, 28, 10, tzinfo=clock.IST)


@pytest.fixture(autouse=True)
def monday():
    with clock.at(MONDAY):
        yield


def begin(s, fake, tms, channel="chat", **ndr):
    awb = fake.add(**ndr)
    agent = Agent(s, tms)
    conv, first = agent.start(shipment_from(s, tms.tenant, fake.ndrs[awb]), channel)
    return agent, conv, awb, first


def talk(agent, conv, *turns):
    out = []
    for t in turns:
        out = [m.text for m in agent.receive(conv.id, t)]
    return out


def test_stop_silences_the_person_not_just_the_shipment(session, tms, fake):
    agent, conv, awb, _ = begin(session, fake, tms, phone="9000000001")
    assert len(talk(agent, conv, "STOP")) == 1
    assert fake.shipments[awb]["opted_out"]
    assert talk(agent, conv, "hello?") == []
    _, second, _, first = begin(session, fake, tms, phone="9000000001")
    assert first == [] and second.state == "opted_out"
    _, _, _, other = begin(session, fake, tms, phone="9000000002")
    assert other


def test_stop_in_sandbox_channels_covers_one_shipment(session, tms, fake):
    agent, conv, *_ = begin(session, fake, tms, channel="eval")
    talk(agent, conv, "STOP")
    assert begin(session, fake, tms, channel="eval")[3]  # same phone number, different test


def test_stop_is_kept_even_if_the_tms_is_down(session, tms, fake, monkeypatch):
    monkeypatch.setattr(config, "WRITE_DEADLINE", 0.05)
    agent, conv, awb, _ = begin(session, fake, tms, phone="9000000003")
    fake.fault_rate = 1.0
    assert talk(agent, conv, "stop")
    assert session.get(OptOut, (tms.tenant, f"awb:{awb}"))
    assert talk(agent, conv, "are you there") == []


def test_stop_while_a_booking_is_in_doubt(session, tms, fake, monkeypatch):
    """The booking never reached the TMS; after STOP it must not be sent late."""
    monkeypatch.setattr(config, "WRITE_DEADLINE", 0.05)
    agent, conv, awb, _ = begin(session, fake, tms)
    talk(agent, conv, "tomorrow evening")
    fake.faults = ["error"] * 1000
    reply = talk(agent, conv, "yes")
    assert "still waiting" in reply[0] and "booked" not in reply[0]
    fake.faults = []
    talk(agent, conv, "STOP")
    assert agent.settle(conv.id)
    assert fake.events(awb, "REATTEMPT_SCHEDULED") == [] and fake.shipments[awb]["opted_out"]


def test_outage_then_recovery_tells_the_customer_once(session, tms, fake, monkeypatch):
    monkeypatch.setattr(config, "WRITE_DEADLINE", 0.05)
    agent, conv, awb, _ = begin(session, fake, tms)
    talk(agent, conv, "tomorrow evening")
    fake.faults = ["lost"] + ["error"] * 1000
    fake_read, fake._read = fake._read, lambda *a: (500, {})
    talk(agent, conv, "yes")
    fake.faults, fake._read = [], fake_read
    assert agent.settle(conv.id)
    commits = session.query(Message).filter_by(conversation_id=conv.id, template="commit_reattempt").all()
    assert len(commits) == 1 and commits[0].receipt_id
    assert len(fake.events(awb, "REATTEMPT_SCHEDULED")) == 1


def test_commitments_need_a_receipt():
    with pytest.raises(TypeError):
        speech.commit({"next_attempt": {"date": "2026-12-29", "slot": "evening"}}, "en")
    with pytest.raises(TypeError):
        speech.say("reattempt", "en", day="x", slot="y")


def test_the_customer_is_told_what_the_tms_recorded_not_what_we_sent(session, tms, fake):
    agent, conv, awb, _ = begin(session, fake, tms)
    talk(agent, conv, "tomorrow evening")
    original = fake._apply
    fake._apply = lambda *a: (lambda r: (r[0], {**r[1], "next_attempt": {"date": "2026-12-30", "slot": "morning"}}))(original(*a))
    assert "booked" not in " ".join(talk(agent, conv, "yes"))
    assert session.get(Conversation, conv.id).owner == "human"


def test_every_template_exists_in_every_language():
    for table in (speech.SAY, speech.COMMIT, speech.FORMAL):
        for key, texts in table.items():
            assert len(texts) == 4 and all(texts), key
            fields = [sorted(part.split("}")[0] for part in t.split("{")[1:]) for t in texts]
            assert all(f == fields[0] for f in fields), key


def test_no_template_offers_money():
    import re

    for key, texts in speech.SAY.items():
        if key != "no_promise":
            assert not re.search(r"discount|refund|free|छूट|रिफंड|தள்ளுபடி|ரீஃபண்ட்", " ".join(texts), re.I), key


def test_one_reminder_then_the_desk(session, tms, fake):
    agent, conv, *_ = begin(session, fake, tms)
    assert len(agent.remind(conv.id)) == 1
    assert agent.remind(conv.id) == []
    agent.give_up(conv.id)
    session.refresh(conv)
    assert (conv.owner, conv.outcome) == ("human", "no_reply")
    assert session.query(Message).filter_by(conversation_id=conv.id).count() == 2


def test_no_reminder_once_settled(session, tms, fake):
    agent, conv, *_ = begin(session, fake, tms)
    talk(agent, conv, "tomorrow evening", "yes")
    assert agent.remind(conv.id) == []
    agent.give_up(conv.id)
    assert conv.owner == "agent"


def test_reminders_wait_for_morning(session, tms, fake):
    with clock.at(MONDAY.replace(hour=20)):
        _, conv, *_ = begin(session, fake, tms)
        due = session.query(Job).filter_by(ref=conv.id).one().run_at.astimezone(clock.IST)
    assert (due.day, due.hour) == (29, 9)


@pytest.mark.parametrize("hour,quiet", [(8, True), (9, False), (20, False), (21, True), (2, True)])
def test_quiet_hours(hour, quiet):
    assert policy.in_quiet_hours(policy.DEFAULTS, MONDAY.replace(hour=hour)) is quiet


def test_the_same_delivery_twice_is_answered_once(session, tms, fake):
    agent, conv, *_ = begin(session, fake, tms)
    assert agent.receive(conv.id, "tomorrow evening", "m1")
    assert agent.receive(conv.id, "tomorrow evening", "m1") == []


def test_a_person_takes_over_acts_and_hands_back(session, tms, fake):
    agent, conv, awb, _ = begin(session, fake, tms)
    agent.take_over(conv.id, "Fatima")
    assert talk(agent, conv, "tomorrow evening") == []
    agent.person_says(conv.id, "Fatima", "Hello, this is Fatima.")
    done = agent.person_acts(conv.id, "Fatima", "reattempt", {"date": "2026-12-29", "slot": "evening"})
    assert done.state == "confirmed" and len(fake.events(awb, "REATTEMPT_SCHEDULED")) == 1
    agent.hand_back(conv.id, "Fatima")
    session.refresh(conv)
    assert (conv.owner, conv.state, conv.outcome) == ("agent", "done", "reattempt")
    talk(agent, conv, "make it morning", "yes")
    assert fake.shipments[awb]["next_attempt"]["slot"] == "morning"


def test_stop_works_while_a_person_is_typing(session, tms, fake):
    agent, conv, awb, _ = begin(session, fake, tms)
    agent.take_over(conv.id, "Fatima")
    talk(agent, conv, "STOP")
    assert fake.shipments[awb]["opted_out"]
    with pytest.raises(PermissionError):
        agent.person_says(conv.id, "Fatima", "But wait")


def test_approval_mode_writes_nothing_until_a_person_agrees(session, tms, fake):
    brand = "Approve " + tms.tenant
    session.merge(BrandPolicy(brand=brand, settings={"actions": {"reattempt": "approve"}}))
    agent, conv, awb, _ = begin(session, fake, tms, brand=brand)
    reply = talk(agent, conv, "tomorrow evening", "yes")
    assert "booked" not in reply[0] and not fake.events(awb, "REATTEMPT_SCHEDULED")
    told = agent.approve(conv.id, "Ritu", True)
    assert "booked" in told[0].text and len(fake.events(awb, "REATTEMPT_SCHEDULED")) == 1


def test_action_switched_off_goes_to_a_person(session, tms, fake):
    brand = "Off " + tms.tenant
    session.merge(BrandPolicy(brand=brand, settings={"actions": {"rto": "off"}}))
    agent, conv, awb, _ = begin(session, fake, tms, brand=brand)
    talk(agent, conv, "cancel it", "yes")
    assert conv.owner == "human" and fake.shipments[awb]["status"] == "NDR"


def test_notes_reach_the_courier(session, tms, fake):
    sent, original = [], fake._apply
    fake._apply = lambda awb, verb, body: (sent.append(body), original(awb, verb, body))[1]
    agent, conv, *_ = begin(session, fake, tms)
    talk(agent, conv, "tomorrow evening, call me before coming", "yes")
    assert sent[0]["note"] == "Call before coming"


def test_replay_changes_nothing_and_shows_the_other_path(session, tms, fake):
    agent, conv, awb, _ = begin(session, fake, tms)
    talk(agent, conv, "tomorrow evening", "yes")
    calls, ships = len(fake.calls), session.query(Shipment).count()
    same = insight.replay(session, conv)
    assert same["outcome"] == "reattempt" and same["writes"] == ["REATTEMPT_SCHEDULED 2026-12-29 evening"]
    other = insight.replay(session, conv, {"actions": {"reattempt": "approve"}})
    assert other["writes"] == [] and other["state"] == "approval"
    assert (len(fake.calls), session.query(Shipment).count()) == (calls, ships)


def test_explanation_quotes_the_conversation(session, tms, fake):
    agent, conv, *_ = begin(session, fake, tms)
    talk(agent, conv, "tomorrow evening", "yes")
    story = " ".join(insight.explain(session, conv)["changes"][0]["story"])
    assert '"tomorrow evening"' in story and '"yes"' in story and "on record" in story


# --- privacy -------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text,secret",
    [
        ("call me on 98765 43210", "43210"),
        ("my number +91-9876543210", "9876543210"),
        ("I'm Kavya Sharma, send it", "Kavya"),
        ("flat 302 gate side", "302"),
        ("B-17 please", "B-17"),
        ("pin 560038", "560038"),
        ("mail kavya@x.com", "kavya@x.com"),
        ("फोन ९८७६५४३२१०", "9876543210"),
        ("house no 5 blue gate", "5"),
        ("This is Ramesh Kumar", "Ramesh"),
        ("mera naam Priya hai", "Priya"),
    ],
)
def test_masking(text, secret):
    assert secret not in mask(text, ("Kavya Sharma",))


def test_nothing_private_reaches_the_model(session, tms, fake, monkeypatch):
    """Play address-heavy and awkward messages with the model switched on, and inspect every request."""
    sent = []

    def capture(db_, text, before, today, question, known, cid):
        sent.append(mask(text, known))
        return before

    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "refine", capture)
    turns = [
        "hmm hmm",
        "Kavya here from Civil Lines",
        "ring 9167021521",
        "Flat 302, Shanti Apartments, near SBI ATM",
        "SBI ATM side",
        "560038",
        "blorp",
        "gate 14B wala",
        "ஷாந்தி அபார்ட்மெண்ட் 302",
        "flat 7 beside temple",
    ]
    for reason in ("CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE"):
        for t in turns:
            agent, conv, *_ = begin(session, fake, tms, channel="eval", reason=reason)
            talk(agent, conv, t)
    assert sent, "the model was never consulted, so this proves nothing"
    for text in sent:
        for secret in ("Kavya", "Civil Lines", "9167021521", "302", "Shanti", "SBI", "560038", "14B", "temple", "ஷாந்தி"):
            assert secret not in text, text


def test_logs_hide_phones_and_keys():
    record = logging.LogRecord("x", 20, "", 0, "call %s with Bearer abc123", ("9876543210",), None)
    Redact().filter(record)
    assert "9876543210" not in record.getMessage() and "abc123" not in record.getMessage()


# --- anything a customer might throw at it --------------------------------------------------------------

PHRASES = [
    "tomorrow evening",
    "yes",
    "no",
    "kal subah",
    "cancel it",
    "STOP",
    "560038",
    "11001",
    "Flat 9, Lake View, near Mall, 400021",
    "UPI link bhejo",
    "discount do",
    "useless idiots",
    "who won the match",
    "नाளை",
    "ஆம்",
    "हाँ",
    "??",
    "Sunday",
    "nobody came",
    "next week",
    "talk to a person",
    "landmark is City Mall",
    "999999",
    "cash ready hai",
    "evening",
    "maine order nahi kiya",
]


@settings(max_examples=70, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(
    turns=st.lists(st.sampled_from(PHRASES), min_size=1, max_size=9),
    seed=st.integers(0, 999),
    reason=st.sampled_from(["CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "COD_NOT_READY", "CUSTOMER_REFUSED"]),
)
def test_invariants_under_any_conversation_and_a_flaky_tms(database, turns, seed, reason):
    fake = FakeTms(fault_rate=0.2, seed=seed)
    tms = fake_client(fake, f"any-{seed}-{hash(tuple(turns))}")
    with clock.at(MONDAY), db.session() as s:
        agent, conv, awb, _ = begin(s, fake, tms, channel="eval", reason=reason)
        stopped = False
        for t in turns:
            replies = agent.receive(conv.id, t)
            assert not (stopped and replies), "spoke after STOP"
            assert len(replies) <= 4
            stopped = stopped or t == "STOP"
        commits = s.query(Message).filter(Message.conversation_id == conv.id, Message.template.like("commit_%")).all()
        assert all(m.receipt_id for m in commits)
        bookings = [e["detail"] for e in fake.events(awb, "REATTEMPT_SCHEDULED")]
        assert all(a != b for a, b in zip(bookings, bookings[1:], strict=False)), "the same slot was booked twice running"
        for e in fake.events(awb, "REATTEMPT_SCHEDULED"):
            day = datetime.fromisoformat(e["detail"].split()[0]).date()
            assert MONDAY.date() <= day <= MONDAY.date() + timedelta(days=3)
