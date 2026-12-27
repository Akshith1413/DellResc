import os

import pixeltable_pgserver as pgserver
import pytest
from sqlalchemy import create_engine, text

os.environ["LLM_ENABLED"] = "0"

from app import config, db  # noqa: E402
from app.tms.fake import FakeTms, fake_client  # noqa: E402


@pytest.fixture(scope="session")
def database(worker_id):
    # Every xdist worker shares one server but gets its own database.
    # If it was already running (the dev server uses it too), leave it running.
    data = config.ROOT / ".pgdata"
    keep = os.getenv("KEEP_PG") or (data / "postmaster.pid").exists()
    server = pgserver.get_server(data, cleanup_mode=None if keep else "stop")
    name = f"t_{worker_id}"
    url = server.get_uri().replace("postgresql://", "postgresql+psycopg://")
    admin = create_engine(url, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))
        c.execute(text(f"CREATE DATABASE {name}"))
        # We simulate our own crashes, not the database's, so skip the wait for the disk.
        c.execute(text(f"ALTER DATABASE {name} SET synchronous_commit = off"))
    config.DATABASE_URL = url.replace("/postgres?", f"/{name}?")
    engine = db.connect(config.DATABASE_URL)
    yield engine
    engine.dispose()


@pytest.fixture
def session(database):
    with db.session() as s:
        yield s


@pytest.fixture
def fake():
    return FakeTms()


@pytest.fixture
def tms(fake):
    return fake_client(fake, key="key-" + os.urandom(4).hex())
