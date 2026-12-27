import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from . import config, db, logs
from .api import chat, console, hooks
from .reader import llm
from .worker import Worker

logs.setup()
log = logging.getLogger("dellresc")
DIST = config.ROOT / "web" / "dist"


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.connect()
    if config.PUBLIC_URL and not (config.APP_SECRET and config.CONSOLE_PASSWORD):
        raise RuntimeError("Set APP_SECRET and CONSOLE_PASSWORD before putting this on the internet.")
    if llm.available():
        threading.Thread(target=llm.warm_up, daemon=True).start()
    worker = Worker()
    if config.RUN_WORKER:
        worker.start()
    yield
    worker.stopping.set()


app = FastAPI(title="DellResc", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.include_router(hooks.router)
app.include_router(chat.router)
app.include_router(console.login)
app.include_router(console.router)


@app.api_route("/healthz", methods=["GET", "HEAD"])  # uptime monitors send HEAD
def health():
    with db.session() as s:
        s.execute(text("select 1"))
    return {"ok": True}


@app.exception_handler(Exception)
def failed(_, exc: Exception):
    log.error("unhandled %s", type(exc).__name__, exc_info=exc)
    return JSONResponse({"detail": "Something went wrong on our side"}, 500)


if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def page(path: str):
        return JSONResponse({"detail": "Not found"}, 404) if path.startswith("api/") else FileResponse(DIST / "index.html")
