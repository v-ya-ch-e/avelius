"""Exercise authentication through both HTTP boundaries on disposable PostgreSQL."""
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
import pytest
from avelius_contracts.access import STUDIO_COOKIE, legacy_claims
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient
from sqlalchemy import delete

from app import account_auth, course_access
from app.account_models import AccountRow
from app.db import transaction
from app.main import app

ORIGIN = "https://studio.example.invalid"
STUDIO = {"Origin": ORIGIN, "X-Avelius-Studio": "1"}
SERVICE = {"Authorization": "Bearer local-service-aaaaaaaaaaaaaaaaaaaaaaaa"}
PASSWORD = "  Appointments follow coffee and a walk at 7.  "


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("AVELIUS_ACCOUNTS_ENABLED", "1")
    monkeypatch.setenv("AVELIUS_SIGNUP_ENABLED", "1")
    monkeypatch.setenv("AVELIUS_STUDIO_ORIGIN", ORIGIN)
    monkeypatch.setenv("AVELIUS_ACCOUNT_SIGNING_KEY", base64.b64encode(bytes(reversed(range(32)))).decode())
    monkeypatch.setenv("AVELIUS_ACCOUNT_PROTECTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("AVELIUS_INVITE_ENCRYPTION_KEY", Fernet.generate_key().decode())
    clock = [datetime.now(UTC).replace(microsecond=0)]
    monkeypatch.setattr(account_auth, "clock", lambda: clock[0])
    with TestClient(app, base_url=ORIGIN, client=("192.0.2.11", 50000)) as http:
        yield http, clock


@pytest.fixture
def person():
    suffix = uuid4().hex
    local = f"Correspondent.{suffix}"
    yield {"email": f" {local}@Example.INVALID ", "display_name": "  Zoe\u0308 Martin  ", "password": PASSWORD}
    with transaction() as session:
        session.execute(delete(AccountRow).where(AccountRow.normalized_email == f"{local.lower()}@example.invalid"))


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def refresh(http, token, op):
    return http.post("/v2/auth/learner/refresh", json={"refresh_token": token, "operation_id": str(op)})


def test_studio_cookie_is_persistent_role_bound_and_revocable(client, person):
    http, _ = client
    register = "/v2/auth/studio/register"
    for headers in ({}, {"Origin": ORIGIN}, {**STUDIO, "Origin": "null"}, {**STUDIO, "Origin": "https://elsewhere.example.invalid"}):
        denied = http.post(register, json=person, headers=headers)
        assert denied.status_code == 403 and denied.json()["error"]["code"] == "csrf_rejected"
    created = http.post(register, json=person, headers=STUDIO)
    assert created.status_code == 201
    account = created.json()["account"]
    assert account["display_name"] == "Zoë Martin"
    assert account["email"] == person["email"].strip()
    assert account["role"] == "educator"
    cookie = created.headers["set-cookie"]
    assert cookie.startswith(STUDIO_COOKIE + "=")
    for attribute in ("HttpOnly", "Secure", "Path=/", "SameSite=lax", "Max-Age=2592000"):
        assert attribute in cookie
    assert "Domain=" not in cookie and "no-store" == created.headers["cache-control"]
    old = http.cookies.get(STUDIO_COOKIE)
    restarted = TestClient(app, base_url=ORIGIN, cookies={STUDIO_COOKIE: old})
    assert restarted.get("/v2/auth/studio/session").json()["account"] == account
    login = {"email": person["email"].upper(), "password": PASSWORD}
    denied = http.post("/v2/auth/studio/login", json=login, headers={**STUDIO, "Origin": "null"})
    assert denied.status_code == 403 and denied.json()["error"]["code"] == "csrf_rejected"
    assert http.post("/v2/auth/learner/login", json=login).json()["error"]["code"] == "invalid_credentials"
    duplicate = http.post("/v2/auth/learner/register", json={**person, "email": person["email"].lower()})
    assert duplicate.status_code == 409 and duplicate.json()["error"]["code"] == "email_unavailable"
    assert http.post("/v2/auth/studio/login", json=login, headers=STUDIO).json()["account"] == account
    assert restarted.get("/v2/auth/studio/session").status_code == 401
    assert old != http.cookies.get(STUDIO_COOKIE)
    assert http.post("/v2/auth/studio/logout", headers={"Origin": ORIGIN}).status_code == 403
    assert http.get("/v2/auth/studio/session").status_code == 200
    current = http.cookies.get(STUDIO_COOKIE)
    logged_out = http.post("/v2/auth/studio/logout", headers=STUDIO)
    assert logged_out.status_code == 204 and "Max-Age=0" in logged_out.headers["set-cookie"]
    assert http.post("/v2/auth/studio/logout", headers=STUDIO).status_code == 204
    assert TestClient(app, base_url=ORIGIN, cookies={STUDIO_COOKIE: current}).get("/v2/auth/studio/session").status_code == 401


def test_studio_session_coalesces_renewal_and_honors_expiry(client, person):
    http, clock = client
    start = clock[0]
    assert http.post("/v2/auth/studio/register", json=person, headers=STUDIO).status_code == 201
    path = "/v2/auth/studio/session"
    clock[0] = start + timedelta(minutes=59)
    assert "set-cookie" not in http.get(path).headers
    clock[0] = start + timedelta(hours=1)
    assert "Max-Age=2592000" in http.get(path).headers["set-cookie"]
    assert "set-cookie" not in http.get(path).headers
    clock[0] += timedelta(days=30)
    assert http.get(path).status_code == 401

    login = {"email": person["email"], "password": PASSWORD}
    assert http.post("/v2/auth/studio/login", json=login, headers=STUDIO).status_code == 200
    start = clock[0]
    for days in (20, 40, 60, 80):
        clock[0] = start + timedelta(days=days)
        renewed = http.get(path)
        assert renewed.status_code == 200
    assert "Max-Age=864000" in renewed.headers["set-cookie"]
    clock[0] = start + timedelta(days=90)
    assert http.get(path).status_code == 401


def test_native_access_expires_refresh_rotates_and_reuse_revokes_family(client, person):
    http, clock = client
    created = http.post("/v2/auth/learner/register", json=person)
    assert created.status_code == 201 and "set-cookie" not in created.headers
    initial = created.json()
    assert initial["account"]["role"] == "learner"
    access, refresh_token = initial["access_token"], initial["refresh_token"]
    path = "/v2/auth/learner/session"
    assert http.get(path, headers=auth(access)).json()["account"] == initial["account"]
    clock[0] += timedelta(seconds=600)
    assert http.get(path, headers=auth(access)).status_code == 401

    op = uuid4()
    with ThreadPoolExecutor(2) as threads:
        responses = list(threads.map(lambda _: refresh(http, refresh_token, op), range(2)))
    assert [r.status_code for r in responses] == [200, 200]
    rotated, replayed = [r.json() for r in responses]
    assert rotated["refresh_token"] != refresh_token
    assert replayed["refresh_token"] == rotated["refresh_token"]
    assert http.get(path, headers=auth(rotated["access_token"])).status_code == 200
    assert refresh(http, refresh_token, uuid4()).status_code == 401
    assert http.get(path, headers=auth(rotated["access_token"])).status_code == 401
    assert refresh(http, rotated["refresh_token"], uuid4()).status_code == 401


def test_native_replay_window_and_logout_without_valid_access(client, person):
    http, clock = client
    initial = http.post("/v2/auth/learner/register", json=person).json()
    path = "/v2/auth/learner/session"
    login = {"email": person["email"], "password": PASSWORD}
    assert http.post("/v2/auth/learner/login", json={**login, "password": PASSWORD.strip()}).status_code == 401
    device = http.post("/v2/auth/learner/login", json=login).json()
    assert device["account"] == initial["account"]
    op = uuid4()
    rotated = refresh(http, initial["refresh_token"], op).json()
    clock[0] += timedelta(seconds=30)
    assert refresh(http, initial["refresh_token"], op).status_code == 401
    assert http.get(path, headers=auth(rotated["access_token"])).status_code == 401
    assert http.get(path, headers=auth(device["access_token"])).status_code == 200
    device_successor = refresh(http, device["refresh_token"], uuid4()).json()
    clock[0] += timedelta(seconds=600)
    assert http.post("/v2/auth/learner/logout", json={"refresh_token": device["refresh_token"]}).status_code == 204
    assert refresh(http, device_successor["refresh_token"], uuid4()).status_code == 401


def test_private_authority_masks_denial_and_rejects_tampered_access(client, person, monkeypatch):
    http, _ = client
    initial = http.post("/v2/auth/learner/register", json=person).json()
    payload = {"credential": initial["access_token"], "kind": "learner", "role": "learner"}
    path = "/internal/v2/auth/resolve"
    unauthenticated = http.post(path, json=payload)
    assert unauthenticated.status_code == 401 and unauthenticated.json()["error"]["code"] == "service_unauthorized"
    allowed = http.post(path, headers=SERVICE, json=payload)
    assert allowed.status_code == 200
    assert allowed.json()["subject"] == initial["account"]["subject"]
    assert allowed.json()["account_id"] == initial["account"]["id"]
    assert http.post(path, headers=SERVICE, json={**payload, "role": "educator"}).status_code == 403
    assert http.post(path, headers=SERVICE, json={**payload, "path_id": str(uuid4())}).status_code == 404
    invalid_token = jwt.encode(jwt.decode(initial["access_token"], options={"verify_signature": False}),
                               Ed25519PrivateKey.generate(), algorithm="EdDSA",
                               headers={"typ": "avelius-learner+jwt"})
    assert http.post(path, headers=SERVICE, json={**payload, "credential": invalid_token}).status_code == 401

    def unavailable(*_args, **_kwargs):
        raise OSError("private diagnostics must stay private")

    monkeypatch.setattr(course_access, "check_access", unavailable)
    failed = http.post(path, headers=SERVICE, json=payload)
    assert failed.status_code == 503 and failed.json()["error"]["code"] == "temporarily_unavailable"
    assert "diagnostics" not in failed.text


def test_studio_csrf_applies_to_product_writes_and_private_resolution(client, person):
    http, clock = client
    result = http.post("/v2/auth/studio/register", json=person, headers=STUDIO)
    assert result.status_code == 201
    invite_path = "/v2/studio/paths"
    create = {"title": "Fictional test"}
    assert http.post(invite_path, json=create, headers={"Idempotency-Key": str(uuid4())}).status_code == 403
    token = http.cookies.get(STUDIO_COOKIE)
    claim = {"credential": token, "kind": "studio", "role": "educator", "write": True}
    private = "/internal/v2/auth/resolve"
    assert http.post(private, headers=SERVICE, json=claim).status_code == 403
    clock[0] += timedelta(hours=1)
    authorized = http.post(private, headers={**SERVICE, **STUDIO}, json=claim)
    assert authorized.status_code == 200 and "set-cookie" in authorized.headers


def test_product_access_rejects_a_cookie_and_legacy_bearer_together(client, person):
    http, _ = client
    created = http.post("/v2/auth/studio/register", json=person, headers=STUDIO)
    assert created.status_code == 201
    path = "/v2/studio/paths"
    credential = legacy_token("educator", "fictional-legacy-educator")
    assert http.get(path).json()["educator_id"] == created.json()["account"]["subject"]
    mixed = http.get(path, headers=auth(credential))
    assert mixed.status_code == 401 and mixed.json()["error"]["code"] == "ambiguous_credentials"
    legacy_only = TestClient(app, base_url=ORIGIN)
    assert legacy_only.get(path, headers=auth(credential)).json()["educator_id"] == "fictional-legacy-educator"


def test_limits_and_password_policy(client, person):
    http, clock = client
    for invalid, field in (({"email": "email..invalid@example.invalid"}, "/email"),
                           ({"display_name": "\x00"}, "/display_name"),
                           ({"password": "PasswordPassword1234567!"}, "/password")):
        response = http.post("/v2/auth/studio/register", json={**person, **invalid}, headers=STUDIO)
        assert response.status_code == 422
        assert response.json()["error"]["fields"][0]["path"] == field
    path = "/v2/auth/studio/login"
    login = {"email": person["email"], "password": PASSWORD}
    for index in range(10):
        other = TestClient(app, base_url=ORIGIN, client=(f"198.51.100.{index + 1}", 12345))
        response = other.post(path, json=login, headers=STUDIO)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "invalid_credentials"
    limited = http.post(path, json=login, headers=STUDIO)
    assert limited.status_code == 429 and 1 <= int(limited.headers["retry-after"]) <= 60
    clock[0] += timedelta(minutes=1)
    assert http.post(path, json=login, headers=STUDIO).status_code == 401


@pytest.mark.parametrize("channel,headers", [("studio", STUDIO), ("learner", {})])
def test_registration_password_requirements(client, person, channel, headers):
    http, _ = client
    path = f"/v2/auth/{channel}/register"
    for password, code, message in (
        ("e\u0301clair7", "password_length", "Use at least 8 characters."),
        ("orchids²", "password_composition", "Use at least one letter and one digit."),
        ("1234🐈567", "password_composition", "Use at least one letter and one digit."),
    ):
        response = http.post(path, json={**person, "password": password}, headers=headers)
        assert response.status_code == 422
        assert response.json()["error"]["fields"] == [{"path": "/password", "code": code, "message": message}]

    response = http.post(path, json={**person, "password": "a7" + "🐈" * 255}, headers=headers)
    assert response.status_code == 422
    assert response.json()["error"]["fields"] == [
        {"path": "/password", "code": "password_length", "message": "Use at most 256 characters."},
    ]

    created = http.post(path, json={**person, "password": "e\u0301clairs٧"}, headers=headers)
    assert created.status_code == 201
    signed_in = http.post(f"/v2/auth/{channel}/login",
                          json={"email": person["email"], "password": "éclairs٧"}, headers=headers)
    assert signed_in.json()["account"] == created.json()["account"]


def legacy_token(role, subject, **extras):
    now = int(datetime.now(UTC).timestamp())
    claims = {"role": role, "sub": subject, "case_ids": [], "iat": now, "exp": now + 60,
              "iss": "avelius-team", "aud": "avelius-api", **extras}
    legacy_key = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
    return jwt.encode(claims, legacy_key, algorithm="EdDSA")


def test_legacy_claim_cannot_assert_account_id():
    credential = legacy_token("educator", "fictional-legacy-subject", account_id=str(UUID(int=1)))
    assert legacy_claims(credential).account_id is None


def test_startup_rejects_reused_or_invalid_secret_keys(client, monkeypatch):
    protection = Fernet.generate_key().decode()
    monkeypatch.setenv("AVELIUS_ACCOUNT_PROTECTION_KEY", protection)
    monkeypatch.setenv("AVELIUS_INVITE_ENCRYPTION_KEY", protection)
    with pytest.raises(ValueError, match="separate invite"):
        account_auth.validate_configuration()
    monkeypatch.setenv("AVELIUS_INVITE_ENCRYPTION_KEY", "bad-value")
    with pytest.raises(ValueError):
        account_auth.validate_configuration()
    monkeypatch.setenv("AVELIUS_INVITE_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("AVELIUS_ACCOUNT_SIGNING_KEY", base64.b64encode(bytes(range(32))).decode())
    with pytest.raises(ValueError, match="separate learner"):
        account_auth.validate_configuration()
