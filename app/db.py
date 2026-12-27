import base64
import hashlib
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime

from cryptography.fernet import Fernet
from sqlalchemy import (
    JSON,
    BigInteger,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    create_engine,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from . import clock, config


def new_id() -> str:
    return uuid.uuid4().hex


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _fernet() -> Fernet:
    secret = config.APP_SECRET or "local-development-only"
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()))


class Base(DeclarativeBase):
    type_annotation_map = {dict: JSON, list: JSON, datetime: DateTime(timezone=True)}


class Tenant(Base):
    """One TMS API key. The key itself is encrypted; everything else refers to its hash."""
    __tablename__ = "tenants"
    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    sealed_key: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=clock.now)

    @staticmethod
    def id_for(api_key: str) -> str:
        return digest(api_key)[:16]

    @property
    def api_key(self) -> str:
        return _fernet().decrypt(self.sealed_key.encode()).decode()

    @classmethod
    def ensure(cls, db: Session, api_key: str) -> "Tenant":
        row = db.get(cls, cls.id_for(api_key))
        if row is None:
            row = cls(id=cls.id_for(api_key), sealed_key=_fernet().encrypt(api_key.encode()).decode())
            db.merge(row)
            db.commit()
            row = db.get(cls, row.id)
        return row


class Shipment(Base):
    """An NDR as the TMS reported it, plus the last TMS snapshot we have seen."""
    __tablename__ = "shipments"
    tenant: Mapped[str] = mapped_column(String(16), primary_key=True)
    awb: Mapped[str] = mapped_column(String(40), primary_key=True)
    ndr_id: Mapped[str] = mapped_column(String(40), default="")
    brand: Mapped[str] = mapped_column(String(80), default="")
    reason: Mapped[str] = mapped_column(String(40), default="")
    attempt_no: Mapped[int] = mapped_column(default=1)
    city: Mapped[str] = mapped_column(String(80), default="")
    pincode: Mapped[str] = mapped_column(String(12), default="")
    attempted_at: Mapped[datetime | None]
    ndr: Mapped[dict] = mapped_column(default=dict)
    snapshot: Mapped[dict | None]
    first_seen_at: Mapped[datetime] = mapped_column(default=clock.now)


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    tenant: Mapped[str] = mapped_column(String(16), index=True)
    awb: Mapped[str] = mapped_column(String(40), index=True)
    channel: Mapped[str] = mapped_column(String(12), default="chat")  # chat | eval | lab | replay
    simulated: Mapped[bool] = mapped_column(default=False)
    language: Mapped[str] = mapped_column(String(10), default="en")
    state: Mapped[str] = mapped_column(String(20), default="open")
    outcome: Mapped[str | None] = mapped_column(String(24))
    owner: Mapped[str] = mapped_column(String(10), default="agent")
    handover_reason: Mapped[str | None] = mapped_column(String(60))
    disputed: Mapped[bool] = mapped_column(default=False)
    memo: Mapped[dict] = mapped_column(default=dict)  # draft address, open proposal, counters
    reminded_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(default=clock.now)
    updated_at: Mapped[datetime] = mapped_column(default=clock.now, onupdate=clock.now)
    resolved_at: Mapped[datetime | None]
    desk_seconds: Mapped[float] = mapped_column(Float, default=0)
    taken_over_at: Mapped[datetime | None]


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    author: Mapped[str] = mapped_column(String(10))  # customer | agent | human
    text: Mapped[str] = mapped_column(Text)
    template: Mapped[str | None] = mapped_column(String(40))
    receipt_id: Mapped[str | None] = mapped_column(String(32))
    client_id: Mapped[str | None] = mapped_column(String(64))
    choices: Mapped[list | None]
    at: Mapped[datetime] = mapped_column(default=clock.now)
    __table_args__ = (Index("one_delivery_per_client_id", "conversation_id", "client_id", unique=True),)


class LedgerEntry(Base):
    """One thing we intend the TMS to record. Written before the request leaves."""
    __tablename__ = "ledger_entries"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    tenant: Mapped[str] = mapped_column(String(16))
    awb: Mapped[str] = mapped_column(String(40))
    conversation_id: Mapped[str | None] = mapped_column(String(32), index=True)
    action: Mapped[str] = mapped_column(String(16))
    payload: Mapped[dict]
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True)
    state: Mapped[str] = mapped_column(String(12), default="pending")
    actor: Mapped[str] = mapped_column(String(40), default="agent")
    receipt: Mapped[dict | None]
    proof: Mapped[str | None] = mapped_column(String(12))  # response | replay | read
    error: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(default=clock.now)
    settled_at: Mapped[datetime | None]
    __table_args__ = (
        Index("ledger_by_shipment", "tenant", "awb"),
        # The database, not the code, guarantees a shipment never has two writes in the air.
        Index("one_open_write_per_shipment", "tenant", "awb", unique=True,
              postgresql_where=text("state in ('pending', 'sent', 'unknown')")),
    )


class LedgerAttempt(Base):
    __tablename__ = "ledger_attempts"
    id: Mapped[int] = mapped_column(primary_key=True)
    entry_id: Mapped[str] = mapped_column(ForeignKey("ledger_entries.id"), index=True)
    kind: Mapped[str] = mapped_column(String(8))  # write | read
    result: Mapped[str] = mapped_column(String(80))
    ms: Mapped[int] = mapped_column(default=0)
    at: Mapped[datetime] = mapped_column(default=clock.now)


class Event(Base):
    """Append-only. Timeline, metrics, explanations and replay all read from here."""
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    tenant: Mapped[str] = mapped_column(String(16))
    awb: Mapped[str] = mapped_column(String(40))
    conversation_id: Mapped[str | None] = mapped_column(String(32), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    actor: Mapped[str] = mapped_column(String(40), default="agent")
    data: Mapped[dict] = mapped_column(default=dict)
    at: Mapped[datetime] = mapped_column(default=clock.now)
    __table_args__ = (Index("events_by_shipment", "tenant", "awb"),)


class OptOut(Base):
    __tablename__ = "opt_outs"
    tenant: Mapped[str] = mapped_column(String(16), primary_key=True)
    subject: Mapped[str] = mapped_column(String(80), primary_key=True)  # "awb:..." or "phone:<hash>"
    at: Mapped[datetime] = mapped_column(default=clock.now)


class DeskUser(Base):
    __tablename__ = "desk_users"
    email: Mapped[str] = mapped_column(String(120), primary_key=True)
    name: Mapped[str] = mapped_column(String(30))
    password: Mapped[str] = mapped_column(String(200))  # scrypt: salt and hash, never the password
    created_at: Mapped[datetime] = mapped_column(default=clock.now)


class BrandPolicy(Base):
    __tablename__ = "brand_policies"
    brand: Mapped[str] = mapped_column(String(80), primary_key=True)
    settings: Mapped[dict] = mapped_column(default=dict)
    updated_at: Mapped[datetime] = mapped_column(default=clock.now, onupdate=clock.now)


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(24))
    ref: Mapped[str] = mapped_column(String(64), index=True)
    run_at: Mapped[datetime] = mapped_column(index=True)
    state: Mapped[str] = mapped_column(String(10), default="waiting")
    tries: Mapped[int] = mapped_column(default=0)


class LlmCall(Base):
    __tablename__ = "llm_calls"
    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[str | None] = mapped_column(String(32), index=True)
    sent: Mapped[str] = mapped_column(Text)  # exactly what left the building, already masked
    result: Mapped[dict | None]
    tokens_in: Mapped[int] = mapped_column(default=0)
    tokens_out: Mapped[int] = mapped_column(default=0)
    ms: Mapped[int] = mapped_column(default=0)
    error: Mapped[str | None] = mapped_column(String(200))
    at: Mapped[datetime] = mapped_column(default=clock.now)


_engine = None
_factory = None


_connecting = threading.Lock()


def connect(url: str | None = None):
    global _engine, _factory
    url = url or config.DATABASE_URL
    if not url:
        raise RuntimeError("DATABASE_URL is not set. For local work run: uv run python -m scripts.dev")
    _engine = create_engine(url, pool_size=15, max_overflow=25, pool_pre_ping=True)
    Base.metadata.create_all(_engine)
    _factory = sessionmaker(_engine, expire_on_commit=False)  # last, because session() takes it as "ready"
    return _engine


@contextmanager
def session():
    if _factory is None:
        with _connecting:  # several threads may arrive first, and only one may create the tables
            if _factory is None:
                connect()
    db = _factory()
    try:
        yield db
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def record(db: Session, conv_or_ship, kind: str, actor: str = "agent", **data) -> Event:
    conversation_id = conv_or_ship.id if isinstance(conv_or_ship, Conversation) else None
    event = Event(tenant=conv_or_ship.tenant, awb=conv_or_ship.awb, conversation_id=conversation_id,
                  kind=kind, actor=actor, data=data, at=clock.now())
    db.add(event)
    return event
