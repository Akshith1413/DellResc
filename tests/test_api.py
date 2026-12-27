"""The public surface: the brief's exact contract, access control, and what the model is sent."""
import json
import logging
from types import SimpleNamespace

import anthropic
import httpx
import pytest
from fastapi.testclient import TestClient

from app import clients, config, db
from app.db import DeskUser, LlmCall
from app.main import app
from app.reader import llm, read
from app.tms.fake import fake_client


@pytest.fixture
def web(database, fake, monkeypatch):
    made = {}

    def client(key):
        return made.setdefault(key, fake_client(fake, key))

    monkeypatch.setattr(clients, "for_key", client)
    monkeypatch.setattr(clients, "for_tenant", lambda tenant: next(c for c in made.values() if c.tenant == tenant))
    monkeypatch.setattr(clients, "home", lambda: client("home-key"))
    monkeypatch.setattr(config, "EVAL_HOOKS", True)
    monkeypatch.setattr(config, "CONSOLE_PASSWORD", "")
    return TestClient(app)


def test_the_hooks_follow_the_contract_exactly(web, fake):
    awb = fake.add()
    r = web.post("/api/eval/conversations", json={"awb": awb, "tms_api_key": "k1"})
    assert r.status_code == 200 and set(r.json()) == {"conversation_id", "messages"}
    url = f"/api/eval/conversations/{r.json()['conversation_id']}/messages"
    for text in ("tomorrow evening", "yes"):
        reply = web.post(url, json={"text": text})
        assert reply.status_code == 200 and set(reply.json()) == {"messages"}
        assert all(set(m) == {"text"} for m in reply.json()["messages"])
    # The write is finished before the reply arrives.
    assert fake.shipments[awb]["next_attempt"]["slot"] == "evening"


def test_hooks_survive_a_lost_response(web, fake):
    awb = fake.add()
    cid = web.post("/api/eval/conversations", json={"awb": awb, "tms_api_key": "k2"}).json()["conversation_id"]
    web.post(f"/api/eval/conversations/{cid}/messages", json={"text": "kal shaam"})
    fake.faults = ["lost"]
    said = web.post(f"/api/eval/conversations/{cid}/messages", json={"text": "haan"}).json()["messages"]
    assert "book hai" in said[0]["text"] and len(fake.events(awb, "REATTEMPT_SCHEDULED")) == 1


def test_hooks_are_off_unless_the_flag_is_set(web, fake, monkeypatch):
    monkeypatch.setattr(config, "EVAL_HOOKS", False)
    assert web.post("/api/eval/conversations", json={"awb": fake.add(), "tms_api_key": "k"}).status_code == 404


def test_unknown_shipment_and_conversation(web):
    assert web.post("/api/eval/conversations", json={"awb": "NOPE", "tms_api_key": "k"}).status_code == 404
    assert web.post("/api/eval/conversations/xyz/messages", json={"text": "hi"}).status_code == 404


def test_the_console_needs_the_password(web, monkeypatch):
    monkeypatch.setattr(config, "CONSOLE_PASSWORD", "correct horse")
    assert web.get("/api/console/overview").status_code == 401
    assert web.post("/api/console/login", json={"name": "Fatima", "password": "wrong"}).status_code == 401
    web.cookies.set("desk", "4661.deadbeef")
    assert web.get("/api/console/overview").status_code == 401
    web.cookies.clear()
    assert web.post("/api/console/login", json={"name": "Fatima", "password": "correct horse"}).status_code == 200
    assert web.get("/api/console/me").json()["name"] == "Fatima"


def test_test_conversations_are_not_readable_as_customer_chats(web, fake):
    cid = web.post("/api/eval/conversations", json={"awb": fake.add(), "tms_api_key": "k3"}).json()["conversation_id"]
    assert web.get(f"/api/chat/{cid}").status_code == 404
    assert web.get(f"/api/console/conversations/{cid}").status_code == 404


def test_the_desk_is_asked_before_promising_money(web, fake):
    lab = web.post("/api/console/lab", json={"reason": "CUSTOMER_REFUSED"})
    assert lab.status_code == 200
    url = f"/api/console/conversations/{lab.json()['id']}"
    web.post(url + "/take-over")
    assert web.post(url + "/reply", json={"text": "I'll get you a refund"}).status_code == 409
    assert web.post(url + "/reply", json={"text": "I can't give a refund", "checked": True}).status_code == 200


def test_keys_and_phones_stay_out_of_logs(web, fake, caplog):
    caplog.set_level(logging.DEBUG)
    cid = web.post("/api/eval/conversations", json={"awb": fake.add(phone="9123456780"), "tms_api_key": "secret-tms-key"}).json()["conversation_id"]
    web.post(f"/api/eval/conversations/{cid}/messages", json={"text": "my number is 9988776655"})
    ours = "\n".join(r.getMessage() for r in caplog.records if r.name.startswith(("app", "dellresc")))
    assert not any(secret in ours for secret in ("secret-tms-key", "9123456780", "9988776655"))


# --- the model, with a stand-in client -----------------------------------------------------------------

class FakeModel:
    def __init__(self, answer=None, stop="end_turn", error=None):
        self.answer, self.stop, self.error, self.requests = answer, stop, error, []
        self.messages = self

    def create(self, **request):
        self.requests.append(request)
        if self.error:
            raise self.error
        return SimpleNamespace(stop_reason=self.stop, usage=SimpleNamespace(input_tokens=400, output_tokens=30),
                               content=[SimpleNamespace(type="text", text=json.dumps(self.answer))])


def ask(session, monkeypatch, model, text="hmm the 2nd one Kavya 9876543210"):
    from datetime import date
    monkeypatch.setattr(llm, "_client", model)
    today = date(2026, 12, 28)
    return llm.refine(session, text, read(text, today), today, "when", ("Kavya Sharma",), None)


def test_model_answer_is_merged_and_the_request_is_masked(session, monkeypatch):
    model = FakeModel({"intents": ["reschedule"], "day": "2026-12-30", "slot": "evening"})
    r = ask(session, monkeypatch, model)
    assert (str(r.day), r.slot, r.source) == ("2026-12-30", "evening", "model")
    sent = json.dumps(model.requests[0], ensure_ascii=False)
    assert "Kavya" not in sent and "9876543210" not in sent
    call = session.query(LlmCall).order_by(LlmCall.id.desc()).first()
    assert call.sent == model.requests[0]["messages"][0]["content"] and call.tokens_in == 400


@pytest.mark.parametrize("model", [
    FakeModel({"intents": [], "day": None, "slot": None}, stop="refusal"),
    FakeModel({"intents": [], "day": None, "slot": None}, stop="schema_enforcement_failed"),
    FakeModel({"wrong": True}),
    FakeModel(error=anthropic.APIConnectionError(request=httpx.Request("POST", "http://x"))),
])
def test_a_failing_model_never_breaks_the_conversation(session, monkeypatch, model):
    assert ask(session, monkeypatch, model).source == "rules"


def test_nonsense_dates_from_the_model_are_dropped(session, monkeypatch):
    r = ask(session, monkeypatch, FakeModel({"intents": ["reschedule"], "day": "soon", "slot": "midnight"}))
    assert r.day is None and r.slot is None


def test_uptime_monitors_can_check_health(web):
    assert web.get("/healthz").json() == {"ok": True}
    assert web.head("/healthz").status_code == 200


def test_people_can_register_sign_in_and_sign_out(web, monkeypatch):
    monkeypatch.setattr(config, "CONSOLE_PASSWORD", "correct horse")
    me = {"name": "Meena", "email": "Meena@Example.com", "password": "long enough"}
    assert web.post("/api/console/register", json=me).status_code == 403
    monkeypatch.setattr(config, "OPEN_SIGNUP", True)
    assert web.post("/api/console/register", json=me | {"password": "short"}).status_code == 422
    assert web.post("/api/console/register", json=me).json() == {"name": "Meena"}
    assert web.get("/api/console/me").json()["name"] == "Meena"
    assert web.post("/api/console/register", json=me).status_code == 409

    web.post("/api/console/logout")
    assert web.get("/api/console/overview").status_code == 401
    for name, password in (("meena@example.com", "wrong one"), ("nobody@example.com", ""), ("meena@example.com", "correct horse")):
        assert web.post("/api/console/login", json={"name": name, "password": password}).status_code == 401
    assert web.post("/api/console/login", json={"name": "meena@example.com", "password": "long enough"}).status_code == 200

    with db.session() as s:
        assert "long enough" not in s.get(DeskUser, "meena@example.com").password


def test_the_demo_desk_opens_only_when_allowed(web, monkeypatch):
    monkeypatch.setattr(config, "CONSOLE_PASSWORD", "correct horse")
    assert web.post("/api/console/demo").status_code == 403
    monkeypatch.setattr(config, "OPEN_SIGNUP", True)
    assert web.post("/api/console/demo").status_code == 200
    assert web.get("/api/console/overview").status_code == 200
