"""The customer's side. The conversation id is unguessable and is the only credential, like a private link."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from .. import clients, db
from ..agent import Agent
from ..db import Conversation, LedgerEntry, Message, Shipment

router = APIRouter(prefix="/api/chat")


class Say(BaseModel):
    text: str = Field(max_length=2000)
    client_id: str | None = Field(None, max_length=64)


def public_message(s, m: Message) -> dict:
    proof = s.get(LedgerEntry, m.receipt_id) if m.receipt_id else None
    return {
        "id": m.id,
        "author": m.author,
        "text": m.text,
        "at": m.at,
        "choices": m.choices,
        "receipt": {"action": proof.action, "settled_at": proof.settled_at} if proof else None,
    }


@router.get("/{conversation_id}")
def view(conversation_id: str):
    with db.session() as s:
        conv = s.get(Conversation, conversation_id)
        if conv is None or conv.channel in ("eval", "replay"):
            raise HTTPException(404, "This chat link is not valid")
        ship = s.get(Shipment, (conv.tenant, conv.awb))
        messages = s.scalars(select(Message).where(Message.conversation_id == conv.id).order_by(Message.id)).all()
        items = ship.ndr.get("items") or [{}]
        return {
            "brand": ship.brand,
            "item": items[0].get("name"),
            "awb_tail": ship.awb[-4:],
            "language": conv.language,
            "closed": conv.state == "opted_out",
            "with_person": conv.owner == "human",
            "messages": [public_message(s, m) for m in messages],
        }


@router.post("/{conversation_id}/messages")
def send(conversation_id: str, body: Say):
    with db.session() as s:
        conv = s.get(Conversation, conversation_id)
        if conv is None or conv.channel in ("eval", "replay"):
            raise HTTPException(404, "This chat link is not valid")
        replies = Agent(s, clients.for_tenant(conv.tenant)).receive(conv.id, body.text, body.client_id)
        return {"messages": [public_message(s, m) for m in replies]}
