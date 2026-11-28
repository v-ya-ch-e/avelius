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


def auth(owner, role="learner", cases=None):
    import time

    import jwt
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    key = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
    claims = {"sub": owner, "role": role, "case_ids": cases if cases is not None else [example("bundle")["case_id"]],
              "iss": "avelius-team", "aud": "avelius-api", "iat": int(time.time()), "exp": int(time.time()) + 60}
    return {"Authorization": "Bearer " + jwt.encode(claims, key, algorithm="EdDSA")}
