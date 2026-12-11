"""Isolated real API for the browser suite. Never connects to the configured PostgreSQL database."""
import os
import secrets
import socket
import sys
import tempfile
from pathlib import Path

import uvicorn
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.update(JWT_SECRET=secrets.token_urlsafe(48), COOKIE_SECURE="0",
                  DATABASE_URL="postgresql+psycopg://unused@127.0.0.1:1/InfoByte")

from backend.database import get_db
from backend.main import app
from backend.models import Base
from backend.practice.seed import seed
from backend.practice.models import PracticeAdmin
from backend.schemas import Registration
from backend.service import register


def serve():
    with tempfile.TemporaryDirectory() as folder, socket.socket() as sock:
        engine = create_engine("sqlite:///" + str(Path(folder) / "test.sqlite"))
        try:
            Base.metadata.create_all(engine)
            with Session(engine) as db:
                seed(db)
                admin = register(db, Registration(email="editor@example.test", password="temporary-ui-role",
                                                  full_name="Test Editor"))
                db.add(PracticeAdmin(user_id=admin.id))
                db.commit()

            def database():
                with Session(engine) as db:
                    yield db
            app.dependency_overrides[get_db] = database
            sock.bind(("127.0.0.1", 0))
            print(f"http://127.0.0.1:{sock.getsockname()[1]}", flush=True)
            config = uvicorn.Config(app, log_level="error", lifespan="off")
            uvicorn.Server(config).run(sockets=[sock])
        finally:
            engine.dispose()


if __name__ == "__main__":
    serve()
