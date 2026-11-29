import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.db import SCHEMA, check_database, engine


def test_owned_database_and_isolation():
    check_database()
    other = "encounters" if SCHEMA == "cases" else "cases"
    for statement in [f"SELECT * FROM {other}.alembic_version",
                      f"UPDATE {other}.alembic_version SET version_num='x'"]:
        with engine.begin() as connection, pytest.raises(ProgrammingError) as exc:
            connection.execute(text(statement))
        assert exc.value.orig.sqlstate == "42501"
