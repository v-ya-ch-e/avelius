"""Create a fictional pin and isolate all records made by an attempt test."""
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import UUID, uuid4

from avelius_contracts.examples import example
from sqlalchemy import delete

from app.db import transaction
from app.models import Attempt


def make_attempt(session, owner=None, preview=False, **values):
    pin = example("preview_bundle" if preview else "bundle")
    defaults = dict(id=uuid4(), owner_sub=owner or f"test-{uuid4()}", start_key=uuid4(),
                    case_id=UUID(pin["case_id"]), draft_revision=pin["draft_revision"],
                    is_preview=preview, version_id=None if preview else UUID(pin["version_id"]),
                    bundle=pin)
    attempt = Attempt(**(defaults | values))
    session.add(attempt)
    session.flush()
    return attempt


@contextmanager
def owner_records():
    owner = f"test-{uuid4()}"
    try:
        yield owner
    finally:
        with transaction() as session:
            session.execute(delete(Attempt).where(Attempt.owner_sub == owner))


def now():
    return datetime.now(UTC)
