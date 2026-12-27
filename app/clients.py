"""One TMS client per API key, shared so that they also share its quota."""
import threading

from . import config, db
from .db import Tenant
from .tms import TmsClient

_clients: dict[str, TmsClient] = {}
_lock = threading.Lock()


def for_key(api_key: str) -> TmsClient:
    tenant = Tenant.id_for(api_key)
    with _lock:
        if tenant not in _clients:
            with db.session() as s:
                Tenant.ensure(s, api_key)
            _clients[tenant] = TmsClient(api_key)
        return _clients[tenant]


def for_tenant(tenant: str) -> TmsClient:
    if tenant in _clients:
        return _clients[tenant]
    with db.session() as s:
        return for_key(s.get(Tenant, tenant).api_key)


def home() -> TmsClient:
    """The key Dellivery's own desk works with, as opposed to keys handed to us by a test."""
    if not config.TMS_API_KEY:
        raise RuntimeError("TMS_API_KEY is not set. Create one: uv run python scripts/new_key.py")
    return for_key(config.TMS_API_KEY)
