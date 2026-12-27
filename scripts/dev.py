"""Run everything locally: a throwaway Postgres in .pgdata, then the app on http://127.0.0.1:8000.

    uv run python -m scripts.dev            set DATABASE_URL yourself to use another Postgres
"""
import os

import uvicorn


def main() -> None:
    if not os.getenv("DATABASE_URL"):
        import pixeltable_pgserver as pgserver

        from .local_db import data
        os.environ["DATABASE_URL"] = pgserver.get_server(data, cleanup_mode=None).get_uri()
    os.environ.setdefault("EVAL_HOOKS", "1")
    uvicorn.run("app.main:app", host="127.0.0.1", port=int(os.getenv("PORT", "8000")), access_log=False)


if __name__ == "__main__":
    main()
