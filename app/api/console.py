import hashlib
import hmac
import json
import logging
import os
import random
import re
import threading
from datetime import timedelta

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from .. import clients, clock, config, db, insight, policy, worker
from ..agent import Agent, shipment_from
from ..db import BrandPolicy, Conversation, DeskUser, Job, LlmCall, Message, Shipment
from ..ledger import Outcome
from ..reader import words
from ..reader.text import fold
from ..tms import TmsRejected, TmsUnavailable
from .chat import public_message

log = logging.getLogger(__name__)


def _token(name: str) -> str:
    secret = (config.APP_SECRET or "local-development-only") + config.CONSOLE_PASSWORD
    return hmac.new(secret.encode(), name.encode(), hashlib.sha256).hexdigest()


def desk_user(desk: str | None = Cookie(None)) -> str:
    if not config.CONSOLE_PASSWORD:
        return "Desk"
    name, _, token = (desk or "").rpartition(".")
    if not name or not hmac.compare_digest(token, _token(name)):
        raise HTTPException(401, "Please sign in")
    return bytes.fromhex(name).decode()


login = APIRouter(prefix="/api/console")
router = APIRouter(prefix="/api/console", dependencies=[Depends(desk_user)])


class Login(BaseModel):
    name: str = Field(min_length=1, max_length=120)  # an account's email, or any name with the desk password
    password: str = Field("", max_length=200)


class Register(BaseModel):
    name: str = Field(min_length=1, max_length=30)
    email: str = Field(max_length=120, pattern=r"^\s*[^@\s]+@[^@\s]+\.[^@\s]+\s*$")
    password: str = Field(min_length=8, max_length=200)


def _scrypt(password: str, salt: bytes) -> str:
    return salt.hex() + "$" + hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()


def _let_in(response: Response, name: str) -> dict:
    name = name.strip()[:30]
    if not name:
        raise HTTPException(422, "Please enter your name")
    coded = name.encode().hex()
    response.set_cookie(
        "desk",
        f"{coded}.{_token(coded)}",
        httponly=True,
        samesite="lax",
        secure=config.PUBLIC_URL.startswith("https"),
        max_age=7 * 86400,
    )
    return {"name": name}


def _open_only():
    if not config.OPEN_SIGNUP:
        raise HTTPException(403, "New accounts are switched off here")


@login.get("/access")
def access():
    return {"open": config.OPEN_SIGNUP}


@login.post("/register", dependencies=[Depends(_open_only)])
def register(body: Register, response: Response):
    email = body.email.strip().lower()
    with db.session() as s:
        s.add(DeskUser(email=email, name=body.name.strip(), password=_scrypt(body.password, os.urandom(16))))
        try:
            s.commit()
        except IntegrityError:
            raise HTTPException(409, "That email already has an account. Sign in instead.") from None
    return _let_in(response, body.name)


@login.post("/demo", dependencies=[Depends(_open_only)])
def demo(response: Response):
    return _let_in(response, "Demo guest")


@login.post("/login")
def sign_in(body: Login, response: Response):
    if "@" in body.name:
        with db.session() as s:
            user = s.get(DeskUser, body.name.strip().lower())
            stored, name = (user.password, user.name) if user else ("00$", "")
        # Hash even when there is no such account, so the timing does not give it away.
        given = _scrypt(body.password, bytes.fromhex(stored.split("$")[0]))
        if not hmac.compare_digest(given, stored):
            raise HTTPException(401, "That email and password do not match")
        return _let_in(response, name)
    if config.CONSOLE_PASSWORD and not hmac.compare_digest(body.password.encode(), config.CONSOLE_PASSWORD.encode()):
        raise HTTPException(401, "That password is not right")
    return _let_in(response, body.name)


@login.post("/logout")
def sign_out(response: Response):
    response.delete_cookie("desk")
    return {"ok": True}


@router.get("/me")
def me(who: str = Depends(desk_user)):
    return {"name": who, "sign_in": bool(config.CONSOLE_PASSWORD), "model": bool(config.LLM_ENABLED and _model_ready())}


def _model_ready() -> bool:
    from ..reader import llm

    return llm.available()


# --- the desk ---------------------------------------------------------------------------------------


def _row(c: Conversation, ship: Shipment, last: Message | None) -> dict:
    return {
        "id": c.id,
        "awb": c.awb,
        "brand": ship.brand,
        "city": ship.city,
        "reason": ship.reason,
        "attempt_no": ship.attempt_no,
        "customer": (ship.ndr.get("customer") or {}).get("name"),
        "language": c.language,
        "state": c.state,
        "owner": c.owner,
        "outcome": c.outcome,
        "why": c.handover_reason,
        "disputed": c.disputed,
        "channel": c.channel,
        "simulated": c.simulated,
        "updated_at": c.updated_at,
        "last": {"author": last.author, "text": last.text[:140]} if last else None,
    }


@router.get("/conversations")
def conversations(view: str = "all", brand: str = "", reason: str = "", language: str = "", q: str = "", limit: int = 100):
    tenant = clients.home().tenant
    join = (Shipment.tenant == Conversation.tenant) & (Shipment.awb == Conversation.awb)
    base = (
        select(Conversation, Shipment)
        .join(Shipment, join)
        .where(Conversation.tenant == tenant, Conversation.channel.in_(("chat", "lab")))
    )
    views = {
        "needs_person": or_(Conversation.owner == "human", Conversation.state == "approval"),
        "waiting": Conversation.state.in_(("open", "confirming")),
        "rescued": Conversation.outcome.in_(insight.RESCUES),
        "returned": Conversation.outcome == "rto",
        "disputed": Conversation.disputed.is_(True),
        "stopped": Conversation.state.in_(("opted_out", "closed")),
    }
    if brand:
        base = base.where(Shipment.brand == brand)
    if reason:
        base = base.where(Shipment.reason == reason)
    if language:
        base = base.where(Conversation.language == language)
    if q.strip():
        base = base.where(
            or_(
                Conversation.awb.ilike(f"%{q.strip()}%"),
                Shipment.pincode == q.strip(),
                Shipment.ndr["customer"]["name"].as_string().ilike(f"%{q.strip()}%"),
            )
        )
    with db.session() as s:
        counts = {"all": s.scalar(select(func.count()).select_from(base.subquery()))}
        counts |= {name: s.scalar(select(func.count()).select_from(base.where(rule).subquery())) for name, rule in views.items()}
        picked = base.where(views[view]) if view in views else base
        # Repeat failures first in the queue for people: a second miss is the courier's last try.
        order = (
            (Shipment.attempt_no.desc(), Conversation.updated_at) if view == "needs_person" else (Conversation.updated_at.desc(),)
        )
        rows = s.execute(picked.order_by(*order).limit(min(limit, 300))).all()
        newest = (
            select(func.max(Message.id))
            .where(Message.conversation_id.in_([c.id for c, _ in rows]))
            .group_by(Message.conversation_id)
        )
        last = {m.conversation_id: m for m in s.scalars(select(Message).where(Message.id.in_(newest)))}
        brands = s.scalars(select(Shipment.brand).where(Shipment.tenant == tenant).distinct().order_by(Shipment.brand)).all()
        return {"counts": counts, "brands": brands, "rows": [_row(c, ship, last.get(c.id)) for c, ship in rows]}


def _find(s, conversation_id: str) -> tuple[Conversation, Shipment]:
    conv = s.get(Conversation, conversation_id)
    if conv is None or conv.tenant != clients.home().tenant or conv.channel not in ("chat", "lab"):
        raise HTTPException(404, "No such conversation")
    return conv, s.get(Shipment, (conv.tenant, conv.awb))


@router.get("/conversations/{conversation_id}")
def conversation(conversation_id: str):
    with db.session() as s:
        conv, ship = _find(s, conversation_id)
        messages = s.scalars(select(Message).where(Message.conversation_id == conv.id).order_by(Message.id)).all()
        ledger = insight.ledger_rows(s, ship)
        said = next((e for e in reversed(insight.timeline(s, ship)) if e["what"] == "Disputed the failed attempt"), None)
        calls = s.scalars(select(LlmCall).where(LlmCall.conversation_id == conv.id).order_by(LlmCall.id)).all()
        filed = ship.ndr.get("address") or {}
        saved = next((e["payload"] for e in reversed(ledger) if e["action"] == "address" and e["state"] == "confirmed"), None)
        tms = clients.for_tenant(conv.tenant)
        return {
            **_row(conv, ship, messages[-1] if messages else None),
            "phone": (ship.ndr.get("customer") or {}).get("phone"),
            "amount": ship.ndr.get("cod_amount"),
            "item": (ship.ndr.get("items") or [{}])[0].get("name"),
            "remark": ship.ndr.get("courier_remark"),
            "filed_address": filed,
            "saved_address": saved,
            "attempted_at": ship.attempted_at,
            "created_at": conv.created_at,
            "proposal": conv.memo.get("proposal") or [],
            "awaiting": conv.memo.get("awaiting") or [],
            "expecting": conv.memo.get("expecting"),
            "reminded_at": conv.reminded_at,
            "dispute": said,
            "losing_next": conv.awb in tms.lose_next,
            "messages": [{**public_message(s, m), "receipt_id": m.receipt_id} for m in messages],
            "ledger": ledger,
            "timeline": insight.timeline(s, ship),
            "model_calls": [{"sent": c.sent, "result": c.result, "error": c.error, "ms": c.ms, "at": c.at} for c in calls],
            "slots": [{"date": d.isoformat(), "slots": slots} for d, slots in policy.available(clock.now()).items()],
        }


def _agent(s, conv: Conversation) -> Agent:
    return Agent(s, clients.for_tenant(conv.tenant))


@router.post("/conversations/{conversation_id}/take-over")
def take_over(conversation_id: str, who: str = Depends(desk_user)):
    with db.session() as s:
        conv, _ = _find(s, conversation_id)
        _agent(s, conv).take_over(conv.id, who)
    return {"ok": True}


@router.post("/conversations/{conversation_id}/hand-back")
def hand_back(conversation_id: str, who: str = Depends(desk_user)):
    with db.session() as s:
        conv, _ = _find(s, conversation_id)
        _agent(s, conv).hand_back(conv.id, who)
    return {"ok": True}


class Reply(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    checked: bool = False


@router.post("/conversations/{conversation_id}/reply")
def reply(conversation_id: str, body: Reply, who: str = Depends(desk_user)):
    # Last year's 10% offer came from a person, not a bot. People get the same guard, as a question.
    if words.MONEY_OFF.search(fold(body.text)) and not body.checked:
        raise HTTPException(409, "This mentions a discount or refund. Nobody at Dellivery can promise those. Send it anyway?")
    with db.session() as s:
        conv, _ = _find(s, conversation_id)
        if conv.owner != "human":
            raise HTTPException(409, "Take over the conversation first")
        try:
            _agent(s, conv).person_says(conv.id, who, body.text.strip())
        except PermissionError as e:
            raise HTTPException(409, str(e)) from e
    return {"ok": True}


class Act(BaseModel):
    action: str = Field(pattern="^(reattempt|address|prepaid|rto)$")
    payload: dict = {}


@router.post("/conversations/{conversation_id}/act")
def act(conversation_id: str, body: Act, who: str = Depends(desk_user)):
    payload = _clean_payload(body.action, body.payload)
    with db.session() as s:
        conv, _ = _find(s, conversation_id)
        if conv.owner != "human":
            raise HTTPException(409, "Take over the conversation first")
        return _told(_agent(s, conv).person_acts(conv.id, who, body.action, payload))


def _clean_payload(action: str, p: dict) -> dict:
    if action == "reattempt":
        date, slot = str(p.get("date", "")), str(p.get("slot", ""))
        if slot not in {s for d, slots in policy.available(clock.now()).items() if d.isoformat() == date for s in slots}:
            raise HTTPException(422, "Pick a day and slot from the list")
        return {"date": date, "slot": slot}
    if action == "address":
        out = {k: str(p.get(k, "")).strip()[:200] for k in ("line1", "landmark", "city", "pincode")}
        if not out["line1"] or not re.fullmatch(r"[1-9]\d{5}", out["pincode"]):
            raise HTTPException(422, "An address needs a first line and a 6-digit pincode")
        return out
    return {"mode": "prepaid"} if action == "prepaid" else {"reason": "confirmed_by_desk"}


def _told(outcome: Outcome) -> dict:
    if outcome.state == "rejected":
        why = {"NOT_SERVICEABLE": "Dellivery does not serve that pincode", "OPTED_OUT": "This customer opted out"}
        raise HTTPException(422, why.get(outcome.code, f"The TMS refused it ({outcome.code})"))
    return {"state": outcome.state}


class Decision(BaseModel):
    approve: bool


@router.post("/conversations/{conversation_id}/decide")
def decide(conversation_id: str, body: Decision, who: str = Depends(desk_user)):
    with db.session() as s:
        conv, _ = _find(s, conversation_id)
        _agent(s, conv).approve(conv.id, who, body.approve)
    return {"ok": True}


@router.get("/conversations/{conversation_id}/explain")
def explain(conversation_id: str):
    with db.session() as s:
        return insight.explain(s, _find(s, conversation_id)[0])


class Replay(BaseModel):
    actions: dict[str, str] = {}
    languages: list[str] = []


@router.post("/conversations/{conversation_id}/replay")
def replay(conversation_id: str, body: Replay):
    override = _valid_settings(body.model_dump(exclude_defaults=True))
    with db.session() as s:
        return insight.replay(s, _find(s, conversation_id)[0], override)


# --- numbers ----------------------------------------------------------------------------------------


@router.get("/overview")
def overview(brand: str = ""):
    tms = clients.home()
    with db.session() as s:
        return {
            "metrics": insight.metrics(s, tms.tenant, brand or None),
            "board": insight.board(s, tms.tenant),
            "quota": {"used": tms.quota.used(), "limit": tms.quota.per_window},
        }


# --- brand settings ---------------------------------------------------------------------------------


def _valid_settings(p: dict) -> dict:
    out = {}
    if "actions" in p:
        if any(k not in policy.DEFAULTS["actions"] or v not in ("auto", "approve", "off") for k, v in p["actions"].items()):
            raise HTTPException(422, "Unknown action setting")
        out["actions"] = p["actions"]
    if "languages" in p:
        out["languages"] = [x for x in policy.DEFAULTS["languages"] if x in p["languages"]] or ["en"]
    for key, low, high in (
        ("quiet_from", 0, 23),
        ("quiet_to", 0, 23),
        ("reminder_minutes", 1, 2880),
        ("handover_minutes", 1, 2880),
    ):
        if key in p:
            out[key] = min(max(int(p[key]), low), high)
    if "tone" in p:
        out["tone"] = "formal" if p["tone"] == "formal" else "friendly"
    if "contact" in p:
        out["contact"] = str(p["contact"]).strip()[:120] or policy.DEFAULTS["contact"]
    return out


@router.get("/brands")
def brands():
    with db.session() as s:
        names = s.scalars(
            select(Shipment.brand).where(Shipment.tenant == clients.home().tenant).distinct().order_by(Shipment.brand)
        ).all()
        return [{"brand": n, "settings": policy.for_brand(s, n)} for n in names]


@router.put("/brands/{brand}")
def save_brand(brand: str, body: dict):
    with db.session() as s:
        row = s.get(BrandPolicy, brand) or BrandPolicy(brand=brand, settings={})
        row.settings = {**row.settings, **_valid_settings(body)}
        s.add(row)
        s.commit()
        return policy.for_brand(s, brand)


# --- the lab ----------------------------------------------------------------------------------------


class LabStart(BaseModel):
    reason: str = "CUSTOMER_NOT_REACHABLE"
    language: str = "en"


@router.post("/lab")
def lab_start(body: LabStart):
    """Create a real NDR in the sandbox and open a conversation for it."""
    if body.reason not in insight_reasons or body.language not in ("en", "hi", "ta"):
        raise HTTPException(422, "Unknown reason or language")
    tms = clients.home()
    try:
        ndr = tms.send(
            "POST",
            "/v1/sandbox/ndr",
            body={"reason_code": body.reason, "language": body.language, "customer_name": "Lab Customer"},
            wait=40,
        )
    except (TmsUnavailable, TmsRejected) as e:
        raise HTTPException(503, "The TMS sandbox did not answer. Try again.") from e
    with db.session() as s:
        ship = shipment_from(s, tms.tenant, ndr.get("ndr", ndr))
        conv, _ = Agent(s, tms).start(ship, channel="lab")
        return {"id": conv.id, "awb": conv.awb}


insight_reasons = ("CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "FUTURE_DELIVERY_REQUESTED", "COD_NOT_READY", "CUSTOMER_REFUSED")


class Fault(BaseModel):
    on: bool


@router.post("/lab/{conversation_id}/lose-next")
def lose_next(conversation_id: str, body: Fault):
    with db.session() as s:
        conv, _ = _find(s, conversation_id)
        if conv.channel != "lab":
            raise HTTPException(409, "Faults can only be switched on for lab shipments")
        lost = clients.for_tenant(conv.tenant).lose_next
        lost.add(conv.awb) if body.on else lost.discard(conv.awb)
    return {"on": body.on}


@router.post("/lab/{conversation_id}/skip-ahead")
def skip_ahead(conversation_id: str):
    """Pretend the waiting time has passed, so the reminder can be seen without waiting two hours."""
    with db.session() as s:
        conv, _ = _find(s, conversation_id)
        if conv.channel != "lab":
            raise HTTPException(409, "Only lab conversations can skip ahead")
        job = s.scalars(
            select(Job)
            .where(Job.ref == conv.id, Job.state == "waiting", Job.kind.in_(("remind", "give_up")))
            .order_by(Job.run_at)
        ).first()
        if job is None:
            return {"ran": None}
        job.run_at = clock.now() - timedelta(seconds=1)
        kind = job.kind
        s.commit()
    worker.run_due_jobs(conversation_id)
    return {"ran": kind}


_playing = threading.Lock()


class Crowd(BaseModel):
    count: int = Field(12, ge=1, le=40)


@router.post("/lab/crowd", status_code=202)
def crowd(body: Crowd):
    """Let sample customers answer real sandbox NDRs, so the desk has something to show. Marked as simulated."""
    if not (config.ROOT / "sample_conversations.jsonl").exists():
        raise HTTPException(404, "The sample conversations are not installed")
    if not _playing.acquire(blocking=False):
        raise HTTPException(409, "Sample customers are already replying")
    threading.Thread(target=_play_crowd, args=(body.count,), daemon=True).start()
    return {"started": body.count}


def _play_crowd(count: int) -> None:
    try:
        tms = clients.home()
        lines = (config.ROOT / "sample_conversations.jsonl").read_text().splitlines()
        samples = [json.loads(line) for line in lines]
        random.shuffle(samples)
        for sample in samples[:count]:
            with db.session() as s:
                spoken = select(Conversation.awb).where(Conversation.tenant == tms.tenant)
                on_file = {"hinglish": "hi"}.get(sample["language"], sample["language"])
                ship = s.scalars(
                    select(Shipment)
                    .where(
                        Shipment.tenant == tms.tenant,
                        Shipment.reason == sample["reason_code"],
                        Shipment.awb.not_in(spoken),
                        Shipment.ndr["customer"]["preferred_language"].as_string() == on_file,
                    )
                    .limit(1)
                ).first()
                if ship is None:
                    continue
                agent = Agent(s, tms)
                conv, _ = agent.start(ship, simulated=True)
                for turn in sample["customer_turns"]:
                    agent.receive(conv.id, turn)
    except Exception:
        log.exception("sample customers stopped early")
    finally:
        _playing.release()
