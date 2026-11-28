from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

from app import seed
from app.db import transaction
from app.main import app


def headers(case_id, role="educator"):
    now = datetime.now(timezone.utc)
    token = jwt.encode({"iss": "avelius-team", "aud": "avelius-api", "iat": now, "exp": now + timedelta(minutes=5),
                        "role": role, "sub": f"test-{role}", "case_ids": [str(case_id)]},
                       Ed25519PrivateKey.from_private_bytes(bytes(range(32))), algorithm="EdDSA")
    return {"Authorization": "Bearer " + token}


def new_case(monkeypatch):
    key = uuid4()
    with transaction() as session:
        seed.seed(session, key)
    monkeypatch.setattr(seed, "CASE_ID", key)
    client = TestClient(app, headers=headers(key))
    return client, key
