"""The two test hooks from the brief, and the TMS webhook."""

import logging
import re

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel

from .. import clients, config, db, worker
from ..agent import Agent, shipment_from
from ..db import Conversation
from ..tms import TmsRejected, TmsUnavailable

log = logging.getLogger(__name__)
router = APIRouter()


class Start(BaseModel):
    awb: str
    tms_api_key: str


class Say(BaseModel):
    text: str = ""


def _enabled() -> None:
    if not config.EVAL_HOOKS:
        raise HTTPException(404, "Not found")


def _texts(messages) -> list[dict]:
    return [{"text": m.text} for m in messages]


@router.post("/api/eval/conversations")
def start(body: Start):
    _enabled()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", body.awb):
        raise HTTPException(422, "That is not an AWB")
    tms = clients.for_key(body.tms_api_key)
    try:
        ndr = tms.ndr(body.awb)
    except TmsRejected as e:
        raise HTTPException(401 if e.status in (401, 403) else 502, f"TMS said {e.code}") from e
    except TmsUnavailable as e:
        raise HTTPException(503, "The TMS is not answering") from e
    if ndr is None:
        raise HTTPException(404, "No NDR for that AWB")
    with db.session() as s:
        ship = shipment_from(s, tms.tenant, ndr)
        conv, messages = Agent(s, tms).start(ship, channel="eval")
        return {"conversation_id": conv.id, "messages": _texts(messages)}


@router.post("/api/eval/conversations/{conversation_id}/messages")
def message(conversation_id: str, body: Say):
    _enabled()
    with db.session() as s:
        conv = s.get(Conversation, conversation_id)
        if conv is None or conv.channel != "eval":
            raise HTTPException(404, "No such conversation")
        return {"messages": _texts(Agent(s, clients.for_tenant(conv.tenant)).receive(conv.id, body.text))}


@router.post("/api/webhooks/ndr", status_code=202)
def ndr_created(body: dict, later: BackgroundTasks):
    event = body.get("data") or body.get("ndr") or body
    awb = str(event.get("awb", "")) if isinstance(event, dict) else ""
    if re.fullmatch(r"[A-Za-z0-9_-]{1,40}", awb):
        later.add_task(_fetch, awb)
    return {"ok": True}


def _fetch(awb: str) -> None:
    try:
        worker.ingest_one(awb)
    except (TmsRejected, TmsUnavailable) as e:
        log.warning("webhook fetch failed, polling will catch it: %s", e)
