
from typing import Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import Session, sessionmaker

from .config import required_env


_url = make_url(required_env("DATABASE_URL"))
if _url.get_backend_name() != "postgresql":
    raise RuntimeError("InfoByte account storage requires a PostgreSQL DATABASE_URL")
if _url.database != "InfoByte":
    raise RuntimeError("DATABASE_URL must target the existing InfoByte PostgreSQL database")

if _url.drivername in {"postgres", "postgresql"}:
    _url = _url.set(drivername="postgresql+psycopg")
elif _url.drivername == "postgresql+psycopg2":
    _url = _url.set(drivername="postgresql+psycopg")

DATABASE_URL: URL = _url

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, class_=Session, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
