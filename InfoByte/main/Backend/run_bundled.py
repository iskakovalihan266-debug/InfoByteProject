"""Start a portable checkout whose copied venv points to a missing system Python."""
from pathlib import Path
import os
import site
import sys

backend = Path(__file__).resolve().parent
sys.path.insert(0, str(backend))
site.addsitedir(str(backend.parents[1] / ".venv" / "Lib" / "site-packages"))

from alembic import command
from alembic.config import Config
import uvicorn

from backend.practice.seed import seed, SessionLocal


if __name__ == "__main__":
    command.upgrade(Config(str(backend / "alembic.ini")), "head")
    with SessionLocal() as db:
        seed(db)
    uvicorn.run("backend.main:app", host="127.0.0.1", port=int(os.getenv("INFOBYTE_PORT", "8011")))
