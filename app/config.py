import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv() -> None:
    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        key, sep, value = line.strip().partition("=")
        value = value.strip().strip("\"'")
        if sep and value and not key.startswith("#"):  # an empty line in .env means "not set"
            os.environ.setdefault(key.strip(), value)


_load_dotenv()


def flag(name: str, default: bool = False) -> bool:
    return os.getenv(name, "1" if default else "0").lower() in ("1", "true", "yes", "on")


def _database_url() -> str:
    url = os.getenv("DATABASE_URL", "")
    # Hosts hand out postgres:// or postgresql://; SQLAlchemy needs the driver named.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


DATABASE_URL = _database_url()
TMS_BASE_URL = os.getenv("TMS_BASE_URL", "https://d2fx6o52qv8n2b.cloudfront.net").rstrip("/")
TMS_API_KEY = os.getenv("TMS_API_KEY", "")
APP_SECRET = os.getenv("APP_SECRET", "")
CONSOLE_PASSWORD = os.getenv("CONSOLE_PASSWORD", "")

EVAL_HOOKS = flag("EVAL_HOOKS")
# Lets anyone register or open the demo desk. For the public sandbox only, never with real customers.
OPEN_SIGNUP = flag("OPEN_SIGNUP")
RUN_WORKER = flag("RUN_WORKER", True)
POLL_TMS = flag("POLL_TMS", True)
# 0 means "contact everyone". A small number keeps a demo readable.
MAX_ACTIVE_CONVERSATIONS = int(os.getenv("MAX_ACTIVE_CONVERSATIONS", "40"))
POLL_SECONDS = int(os.getenv("POLL_SECONDS", "300"))
# Render sets its own variable, so the sign-in checks cannot be left off there by accident.
PUBLIC_URL = (os.getenv("PUBLIC_URL") or os.getenv("RENDER_EXTERNAL_URL", "")).rstrip("/")

# The documented limit is 30. Staying just under it is cheaper than being told to wait.
TMS_RATE_PER_MINUTE = int(os.getenv("TMS_RATE_PER_MINUTE", "28"))
TMS_TIMEOUT = float(os.getenv("TMS_TIMEOUT", "8"))
# How long a customer's message may wait for the TMS before we say "still confirming".
WRITE_DEADLINE = float(os.getenv("WRITE_DEADLINE", "75"))

LLM_MODEL = os.getenv("LLM_MODEL", "claude-haiku-5-5")
LLM_ENABLED = flag("LLM_ENABLED", True)
LLM_USD_IN = float(os.getenv("LLM_USD_PER_MTOK_IN", "0.10"))
LLM_USD_OUT = float(os.getenv("LLM_USD_PER_MTOK_OUT", "0.50"))
INR_PER_USD = float(os.getenv("INR_PER_USD", "90"))
INR_PER_MESSAGE = float(os.getenv("INR_PER_MESSAGE", "0.145"))
# Unknown until Dellivery tells us, so it stays unset rather than guessed.
INR_PER_DESK_MINUTE = float(os.getenv("INR_PER_DESK_MINUTE", "0")) or None
