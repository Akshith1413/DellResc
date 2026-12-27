"""Print the URL of a local Postgres that needs no install. It keeps running between commands.

    export DATABASE_URL=$(uv run python -m scripts.local_db)
    uv run python -m scripts.local_db stop
"""
import sys
from pathlib import Path

data = Path(__file__).resolve().parent.parent / ".pgdata"

if __name__ == "__main__":
    import pixeltable_pgserver as pgserver
    if "stop" in sys.argv:
        pgserver.get_server(data, cleanup_mode="stop").cleanup()
    else:
        print(pgserver.get_server(data, cleanup_mode=None).get_uri())
