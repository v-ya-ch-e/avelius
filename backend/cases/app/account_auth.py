"""Role-bound Studio cookie and rotating learner device sessions."""
import base64
import hmac
import os
import re
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from hashlib import sha256
from ipaddress import IPv6Address, ip_address, ip_network
from math import ceil
from secrets import token_urlsafe
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import jwt
from avelius_contracts.access import (
    Claims, LEARNER_ACCOUNT_TOKEN_TYPE, STUDIO_COOKIE, SafeError, bearer,
    learner_account_token, legacy_claims, require_single_product_credential, service_auth,
)
from avelius_contracts.accounts import (
    Account, AccountSession, AuthorizationRequest, AuthorizationResult, LearnerLogout,
    LearnerRefresh, LearnerSession, Login, Register, Role,
)
from avelius_contracts.keys import public_key
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import APIRouter, Depends, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert

from .account_credentials import hash_password, normalize_email, normalize_name, verify_password
from .account_models import AccountRow, RateCounter, RefreshCredential, SessionRow
from .db import transaction

ISSUER = "avelius-accounts"
AUDIENCE = "avelius-learner-api"
PURPOSE = "learner_access"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
STUDIO_CREDENTIAL = re.compile(r"sts_[A-Za-z0-9_-]{43}")
REFRESH_CREDENTIAL = re.compile(r"rfs_[A-Za-z0-9_-]{43}")
router = APIRouter()


def clock():
    return datetime.now(UTC)


def accounts_enabled():
    return os.getenv("AVELIUS_ACCOUNTS_ENABLED") == "1"


@lru_cache(maxsize=4)
def signing_key(encoded):
    return Ed25519PrivateKey.from_private_bytes(base64.b64decode(encoded, validate=True))


@lru_cache(maxsize=4)
def protection_key(encoded):
    raw = base64.b64decode(encoded, altchars=b"-_", validate=True)
    if base64.urlsafe_b64encode(raw).decode("ascii") != encoded:
        raise ValueError("Use a URL-safe account protection key")
    return Fernet(encoded.encode("ascii"))


def signer():
    return signing_key(os.environ["AVELIUS_ACCOUNT_SIGNING_KEY"])


def protection():
    return protection_key(os.environ["AVELIUS_ACCOUNT_PROTECTION_KEY"])


def duration(env, default, *, days=False):
    value = int(os.getenv(env, str(default)))
    if value < 1:
        raise ValueError("Account durations must be positive")
    return timedelta(days=value) if days else timedelta(seconds=value)


def idle_lifetime():
    return duration("AVELIUS_ACCOUNT_IDLE_DAYS", 30, days=True)


def absolute_lifetime():
    return duration("AVELIUS_ACCOUNT_ABSOLUTE_DAYS", 90, days=True)


def access_lifetime():
    return duration("AVELIUS_ACCOUNT_ACCESS_SECONDS", 600)


def replay_lifetime():
    return duration("AVELIUS_ACCOUNT_REFRESH_REPLAY_SECONDS", 30)


def validate_configuration():
    if not accounts_enabled():
        return
    origin = os.environ["AVELIUS_STUDIO_ORIGIN"]
    parsed = urlsplit(origin)
    hostname = parsed.hostname or ""
    host = f"[{hostname}]" if ":" in hostname else hostname
    port = f":{parsed.port}" if parsed.port not in (None, 443) else ""
    if not re.fullmatch(r"[a-z0-9.\-]+|\[[a-f0-9:]+\]", host) or origin != f"https://{host}{port}":
        raise ValueError("Set a single HTTPS Studio origin")
    if signer().public_key().public_bytes_raw() == public_key().public_bytes_raw():
        raise ValueError("Use a separate learner account signing key")
    protection()
    invite_key = os.environ["AVELIUS_INVITE_ENCRYPTION_KEY"]
    protection_key(invite_key)
    if invite_key == os.environ["AVELIUS_ACCOUNT_PROTECTION_KEY"]:
        raise ValueError("Use a separate invite protection key")
    if not max(replay_lifetime(), access_lifetime()) < idle_lifetime() <= absolute_lifetime():
        raise ValueError("Invalid account lifetime relationship")


def require_account_routes():
    if not accounts_enabled():
        raise SafeError(404, "not_found", "Resource not found.")


def require_signup():
    if os.getenv("AVELIUS_SIGNUP_ENABLED") != "1":
        raise SafeError(503, "signup_paused", "Account creation is temporarily unavailable.")


def unauthorized():
    return SafeError(401, "unauthorized", "Sign in to continue.")


def require_role(claims: Claims, role: Role | None):
    if role is not None and claims.role != role:
        raise SafeError(403, "forbidden", f"{role.capitalize()} access required.")
    return claims


def require_studio_write(request: Request):
    origin = os.getenv("AVELIUS_STUDIO_ORIGIN")
    if not origin or request.headers.get("origin") != origin or request.headers.get("x-avelius-studio") != "1":
        raise SafeError(403, "csrf_rejected", "Use the authorized Case Studio origin.")


def require_json(request: Request):
    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
        raise SafeError(422, "invalid_fields", "Send a JSON request.")


def token_digest(token: str):
    return sha256(token.encode("ascii")).digest()


def counter_source(request: Request):
    value = request.client.host if request.client else "unknown"
    try:
        source = ip_address(value)
    except ValueError:
        return "unknown"
    if isinstance(source, IPv6Address):
        return str(source.ipv4_mapped or ip_network((source, 64), strict=False).network_address)
    return str(source)


def counter_digest(kind: str, value: str):
    secret = os.getenv("AVELIUS_ACCOUNT_PROTECTION_KEY") or os.environ["SERVICE_TOKEN"]
    return hmac.digest(secret.encode(), f"account-rate:{kind}:{value}".encode("utf-8", "surrogatepass"), "sha256")


def rate_limit(request: Request, operation: str, *, source_limit: int, identifier: str | None = None,
               identifier_limit: int | None = None, period: int = 60):
    now = clock()
    expires = datetime.fromtimestamp((int(now.timestamp()) // period + 1) * period, UTC)
    source = counter_digest("source", counter_source(request))
    buckets = [(source, source_limit)]
    if identifier is not None and identifier_limit is not None:
        buckets.append((counter_digest("identifier", identifier), identifier_limit))
    limited = False
    with transaction() as session:
        session.execute(delete(RateCounter).where(RateCounter.expires_at <= now))
        for bucket, limit in buckets:
            count = session.scalar(insert(RateCounter)
                                   .values(operation=operation, bucket=bucket, expires_at=expires, requests=1)
                                   .on_conflict_do_update(index_elements=[RateCounter.operation, RateCounter.bucket,
                                                                        RateCounter.expires_at],
                                                          set_={"requests": RateCounter.requests + 1},
                                                          where=RateCounter.requests <= limit)
                                   .returning(RateCounter.requests))
            if count is None or count > limit:
                limited = True
                break
    if limited:
        raise SafeError(429, "rate_limited", "Try again later.", retry_after=ceil((expires - now).total_seconds()))


def account_view(row: AccountRow):
    return Account(id=row.id, subject=row.subject, role=row.role, display_name=row.display_name, email=row.email)


def account_claims(account: Account):
    return Claims(sub=account.subject, role=account.role, case_ids=(), account_id=account.id)


def active(session_row, now):
    return (session_row is not None and session_row.revoked_at is None
            and now < session_row.idle_expires_at and now < session_row.absolute_expires_at)


def touch(row, now):
    row.last_seen_at = now
    row.idle_expires_at = min(now + idle_lifetime(), row.absolute_expires_at)


def set_cookie(response: Response, token: str, expiry: datetime, now: datetime):
    response.set_cookie(STUDIO_COOKIE, token, expires=expiry.astimezone(UTC), max_age=ceil((expiry - now).total_seconds()),
                        path="/", secure=True, httponly=True, samesite="lax")


def revoke_studio(session, token: str | None, now: datetime):
    if token and STUDIO_CREDENTIAL.fullmatch(token):
        session.execute(update(SessionRow)
                        .where(SessionRow.kind == "studio", SessionRow.current_digest == token_digest(token),
                               SessionRow.revoked_at.is_(None))
                        .values(revoked_at=now))


def studio_session(token: str | None, response: Response):
    if not token or not STUDIO_CREDENTIAL.fullmatch(token) or not accounts_enabled():
        raise unauthorized()
    from .course_access import require_active_account

    now = clock()
    touch_before = now - timedelta(hours=1)
    expires = None
    with transaction() as session:
        row = session.scalar(select(SessionRow).where(SessionRow.kind == "studio",
                                                      SessionRow.current_digest == token_digest(token)))
        if not active(row, now):
            raise unauthorized()
        require_active_account(session, row.account_id)
        account = account_view(session.get_one(AccountRow, row.account_id))
        if row.last_seen_at <= touch_before:
            expires = session.scalar(update(SessionRow)
                                     .where(SessionRow.id == row.id, SessionRow.revoked_at.is_(None),
                                            SessionRow.last_seen_at <= touch_before,
                                            SessionRow.idle_expires_at > now)
                                     .values(last_seen_at=now, idle_expires_at=min(now + idle_lifetime(), row.absolute_expires_at))
                                     .returning(SessionRow.idle_expires_at))
    if expires is not None:
        set_cookie(response, token, expires, now)
    return account


def issue_learner_access(account: Account, row: SessionRow, refresh: str, now: datetime):
    expires_at = min(now + access_lifetime(), row.idle_expires_at).replace(microsecond=0)
    access = jwt.encode({"sub": account.subject, "role": "learner", "sid": str(row.id), "aid": str(account.id),
                         "iat": int(now.timestamp()), "exp": int(expires_at.timestamp()), "iss": ISSUER,
                         "aud": AUDIENCE, "purpose": PURPOSE}, signer(), algorithm="EdDSA",
                        headers={"typ": LEARNER_ACCOUNT_TOKEN_TYPE})
    return LearnerSession(account=account, access_token=access, access_expires_at=expires_at, refresh_token=refresh)


def learner_session(token: str):
    if not accounts_enabled() or not learner_account_token(token):
        raise unauthorized()
    from .course_access import require_active_account

    now = clock()
    try:
        payload = jwt.decode(token, signer().public_key(), algorithms=["EdDSA"], audience=AUDIENCE, issuer=ISSUER,
                             options={"require": ["sub", "role", "sid", "aid", "iat", "exp", "purpose"],
                                      "verify_exp": False, "verify_iat": False})
        session_id = UUID(payload["sid"])
        account_id = UUID(payload["aid"])
        if (payload["purpose"] != PURPOSE or payload["role"] != "learner" or type(payload["iat"]) is not int
                or type(payload["exp"]) is not int or not payload["iat"] <= now.timestamp() < payload["exp"]):
            raise unauthorized()
    except (jwt.PyJWTError, AttributeError, TypeError, ValueError):
        raise unauthorized() from None
    with transaction() as session:
        row = session.get(SessionRow, session_id)
        if not active(row, now) or row.kind != "learner" or row.account_id != account_id:
            raise unauthorized()
        require_active_account(session, row.account_id)
        account = account_view(session.get_one(AccountRow, account_id))
        if account.subject != payload["sub"] or account.role != "learner":
            raise unauthorized()
        return account


def verified_legacy(token: str):
    claims = legacy_claims(token)
    if accounts_enabled():
        from .course_access import check_access

        with transaction() as session:
            check_access(session, claims)
    return claims


def request_bearer(credentials: HTTPAuthorizationCredentials | None):
    if not credentials or credentials.scheme.lower() != "bearer":
        raise unauthorized()
    return credentials.credentials


def learner_bearer(token: str):
    return account_claims(learner_session(token)) if learner_account_token(token) else verified_legacy(token)


def user_auth(request: Request, response: Response,
              credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> Claims:
    require_single_product_credential(request)
    if "authorization" in request.headers:
        return learner_bearer(request_bearer(credentials))
    if request.method not in SAFE_METHODS and STUDIO_COOKIE in request.cookies:
        require_studio_write(request)
    return account_claims(studio_session(request.cookies.get(STUDIO_COOKIE), response))


def optional_learner(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> Claims | None:
    require_single_product_credential(request)
    if "authorization" not in request.headers:
        return None
    return require_role(learner_bearer(request_bearer(credentials)), "learner")


def educator(claims: Claims = Depends(user_auth)) -> Claims:
    return require_role(claims, "educator")


def learner(claims: Claims = Depends(user_auth)) -> Claims:
    return require_role(claims, "learner")


def new_session(session, row: AccountRow, kind: str, request: Request, response: Response):
    now = clock()
    expires = now + absolute_lifetime()
    token = ("sts_" if kind == "studio" else "rfs_") + token_urlsafe(32)
    device = SessionRow(id=uuid4(), account_id=row.id, kind=kind, current_digest=token_digest(token),
                        idle_expires_at=min(now + idle_lifetime(), expires), absolute_expires_at=expires, last_seen_at=now)
    session.add(device)
    view = account_view(row)
    if kind == "studio":
        revoke_studio(session, request.cookies.get(STUDIO_COOKIE), now)
        set_cookie(response, token, device.idle_expires_at, now)
        return AccountSession(account=view)
    session.flush()
    session.add(RefreshCredential(digest=device.current_digest, session_id=device.id))
    return issue_learner_access(view, device, token, now)


def register(request: Request, response: Response, payload: Register, role: Role, kind: str):
    require_json(request)
    require_signup()
    name = normalize_name(payload.display_name)
    email, normalized = normalize_email(payload.email)
    rate_limit(request, "register", source_limit=10, identifier=normalized, identifier_limit=4)
    password_hash = hash_password(payload.password, registration=True)
    account_id = uuid4()
    with transaction() as session:
        row = session.scalar(insert(AccountRow)
                             .values(id=account_id, subject=f"account:{account_id}", role=role, display_name=name,
                                     email=email, normalized_email=normalized, password_hash=password_hash)
                             .on_conflict_do_nothing(index_elements=[AccountRow.normalized_email]).returning(AccountRow))
        if row is None:
            raise SafeError(409, "email_unavailable", "Use a different email or sign in.")
        return new_session(session, row, kind, request, response)


def login(request: Request, response: Response, payload: Login, role: Role, kind: str):
    from .course_access import require_active_account

    require_json(request)
    try:
        _, normalized = normalize_email(payload.email)
    except SafeError:
        normalized = None
    rate_limit(request, "login", source_limit=30, identifier=normalized or payload.email.strip().casefold(),
               identifier_limit=10)
    with transaction() as session:
        match = session.execute(select(AccountRow.id, AccountRow.password_hash)
                                .where(AccountRow.normalized_email == normalized, AccountRow.role == role)).one_or_none()
    if not verify_password(payload.password, match.password_hash if match else None):
        raise SafeError(401, "invalid_credentials", "Check your email and password.")
    with transaction() as session:
        row = session.get_one(AccountRow, match.id)
        require_active_account(session, row.id)
        return new_session(session, row, kind, request, response)


def refresh_state(session, refresh_token, now):
    if not REFRESH_CREDENTIAL.fullmatch(refresh_token):
        return None, None
    digest = token_digest(refresh_token)
    row_id = session.scalar(select(RefreshCredential.session_id).where(RefreshCredential.digest == digest))
    if row_id is None:
        return None, None
    row = session.get(SessionRow, row_id, with_for_update=True)
    if not active(row, now) or row.kind != "learner":
        return None, None
    return row, session.get(RefreshCredential, digest)


def can_replay(row, credential, now):
    return (credential.replay_expires_at is not None and now < credential.replay_expires_at
            and credential.successor_digest == row.current_digest and credential.successor_ciphertext is not None)


def rotate_refresh(session, row, credential, operation_id, now):
    prior_operation = session.scalar(select(RefreshCredential.digest)
                                     .where(RefreshCredential.session_id == row.id,
                                            RefreshCredential.operation_id == operation_id))
    if prior_operation is not None:
        raise SafeError(409, "idempotency_conflict", "Use a new operation for this refresh credential.")
    token = "rfs_" + token_urlsafe(32)
    digest = token_digest(token)
    clear_replay(session, RefreshCredential.session_id == row.id)
    credential.operation_id = operation_id
    credential.replay_expires_at = now + replay_lifetime()
    credential.successor_digest = digest
    credential.successor_ciphertext = protection().encrypt(token.encode("ascii"))
    session.add(RefreshCredential(digest=digest, session_id=row.id))
    row.current_digest = digest
    touch(row, now)
    return token


def clear_replay(session, scope):
    session.execute(update(RefreshCredential).where(scope, RefreshCredential.successor_ciphertext.is_not(None))
                    .values(successor_ciphertext=None))


def clear_expired_replays(now):
    # Clear only unlocked records so the maintenance write cannot delay a session rotation.
    expired = (select(RefreshCredential.digest)
               .where(RefreshCredential.replay_expires_at <= now, RefreshCredential.successor_ciphertext.is_not(None))
               .order_by(RefreshCredential.replay_expires_at).with_for_update(skip_locked=True).limit(100))
    with transaction() as session:
        clear_replay(session, RefreshCredential.digest.in_(expired))


def revoke_native(session, row, now):
    row.revoked_at = now
    clear_replay(session, RefreshCredential.session_id == row.id)


studio = APIRouter(prefix="/v2/auth/studio", dependencies=[Depends(require_account_routes)])
native = APIRouter(prefix="/v2/auth/learner", dependencies=[Depends(require_account_routes)])


@studio.post("/register", status_code=201)
def register_studio(request: Request, response: Response, payload: Register) -> AccountSession:
    require_studio_write(request)
    return register(request, response, payload, "educator", "studio")


@studio.post("/login")
def login_studio(request: Request, response: Response, payload: Login) -> AccountSession:
    require_studio_write(request)
    return login(request, response, payload, "educator", "studio")


@studio.get("/session")
def read_studio_session(request: Request, response: Response) -> AccountSession:
    return AccountSession(account=studio_session(request.cookies.get(STUDIO_COOKIE), response))


@studio.post("/logout", status_code=204)
def logout_studio(request: Request, response: Response):
    require_studio_write(request)
    with transaction() as session:
        revoke_studio(session, request.cookies.get(STUDIO_COOKIE), clock())
    response.delete_cookie(STUDIO_COOKIE, path="/", secure=True, httponly=True, samesite="lax")


@native.post("/register", status_code=201)
def register_native(request: Request, response: Response, payload: Register) -> LearnerSession:
    return register(request, response, payload, "learner", "learner")


@native.post("/login")
def login_native(request: Request, response: Response, payload: Login) -> LearnerSession:
    return login(request, response, payload, "learner", "learner")


@native.get("/session")
def read_native_session(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> AccountSession:
    return AccountSession(account=learner_session(request_bearer(credentials)))


@native.post("/refresh")
def refresh_native(request: Request, payload: LearnerRefresh) -> LearnerSession:
    from .course_access import require_active_account

    require_json(request)
    rate_limit(request, "refresh", source_limit=120)
    now = clock()
    clear_expired_replays(now)
    with transaction() as session:
        row, credential = refresh_state(session, payload.refresh_token, now)
        if row is None:
            raise unauthorized()
        require_active_account(session, row.account_id)
        if credential.digest == row.current_digest:
            token = rotate_refresh(session, row, credential, payload.operation_id, now)
        elif credential.operation_id == payload.operation_id and can_replay(row, credential, now):
            token = protection().decrypt(credential.successor_ciphertext).decode("ascii")
        else:
            revoke_native(session, row, now)
            token = None
        if token is not None:
            account = account_view(session.get_one(AccountRow, row.account_id))
            return issue_learner_access(account, row, token, now)
    # Reuse revocation must commit before the caller receives a 401.
    raise unauthorized()


@native.post("/logout", status_code=204)
def logout_native(request: Request, payload: LearnerLogout):
    require_json(request)
    rate_limit(request, "logout", source_limit=120)
    now = clock()
    with transaction() as session:
        row, _ = refresh_state(session, payload.refresh_token, now)
        if row is not None:
            revoke_native(session, row, now)


def resolver_service_auth(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    try:
        service_auth(credentials)
    except SafeError:
        raise SafeError(401, "service_unauthorized", "Service authentication required.") from None


@router.post("/internal/v2/auth/resolve", dependencies=[Depends(resolver_service_auth)])
def resolve_auth(request: Request, response: Response, payload: AuthorizationRequest) -> AuthorizationResult:
    from .course_access import archive_case_ids, check_access, course_roster

    if payload.kind == "studio":
        if payload.write:
            require_studio_write(request)
        claims = account_claims(studio_session(payload.credential, response))
    elif payload.kind == "learner":
        claims = account_claims(learner_session(payload.credential))
    else:
        claims = legacy_claims(payload.credential)
    require_role(claims, payload.role)
    with transaction() as session:
        check_access(session, claims, path_id=payload.path_id, case_id=payload.case_id,
                     allow_pending_end=payload.allow_pending_end)
        return AuthorizationResult(subject=claims.sub, role=claims.role, account_id=claims.account_id,
                                   case_ids=archive_case_ids(session, claims) if payload.include_archive else (),
                                   course_roster=course_roster(session, claims, payload.path_id)
                                   if payload.include_course_roster else [])


router.include_router(studio)
router.include_router(native)
