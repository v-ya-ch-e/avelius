import os
from contextlib import contextmanager
from datetime import UTC, datetime

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

SCHEMA = "encounters"
# Local-only disposable credentials, with separate ownership enforced by PostgreSQL.
LOCAL_URL = "postgresql+psycopg://encounters:encounters_local@127.0.0.1:55432/avelius"
engine = create_engine(os.getenv("DATABASE_URL", LOCAL_URL), pool_pre_ping=True, hide_parameters=True)


@contextmanager
def transaction():
    with Session(engine) as session, session.begin():
        yield session


def utcnow():
    return datetime.now(UTC)


def lock_key(session, namespace, key):
    session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
                    {"key": namespace + ":" + key})


def check_database():
    with engine.connect() as connection:
        schema, role = connection.execute(text("SELECT current_schema(), current_user")).one()
        if schema != SCHEMA or role != SCHEMA:
            raise RuntimeError("Database role or search path is incorrect")
        connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
