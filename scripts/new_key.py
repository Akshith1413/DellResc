"""Create a sandbox tenant and store its key in .env. The key itself is never printed."""
from pathlib import Path

import httpx

from app import config

env = Path(config.ROOT / ".env")
if config.TMS_API_KEY:
    raise SystemExit("TMS_API_KEY is already set. Remove it from .env first if you really want a new tenant.")
tenant = httpx.post(config.TMS_BASE_URL + "/v1/sandbox/tenants", timeout=60).raise_for_status().json()
with env.open("a") as f:
    f.write(f"\nTMS_API_KEY={tenant['api_key']}\n")
env.chmod(0o600)
print(f"Tenant {tenant['tenant_id']} created with {tenant['ndr_events']} NDRs. Its key is in .env.")
