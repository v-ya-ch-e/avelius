"""Shared product claims, service boundaries and client-safe HTTP responses."""
import hmac
import os
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

import jwt
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, ValidationError
from starlette.exceptions import HTTPException

from .keys import local_http_enabled, public_key

bearer = HTTPBearer(auto_error=False)
STUDIO_COOKIE = "__Host-avelius_session"
LEARNER_ACCOUNT_TOKEN_TYPE = "avelius-learner+jwt"


class Claims(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    sub: str
    role: Literal["educator", "learner"]
    case_ids: tuple[UUID, ...]
    path_ids: tuple[UUID, ...] = ()
    character_ids: tuple[UUID, ...] = ()
    account_id: UUID | None = None


@dataclass
class SafeError(Exception):
    status: int
    code: str
    message: str
    fields: list | None = None
    current_revision: int | None = None
    retry_after: int | None = None


def require_single_product_credential(request: Request):
    if "authorization" in request.headers and STUDIO_COOKIE in request.cookies:
        raise SafeError(401, "ambiguous_credentials", "Send one sign-in credential.")


def require_case(claims: Claims, case_id: UUID):
    if UUID(str(case_id)) not in claims.case_ids:
        raise SafeError(404, "not_found", "Resource not found.")


def require_path(claims: Claims, path_id: UUID):
    if path_id not in claims.path_ids:
        raise SafeError(404, "not_found", "Resource not found.")


def require_character(claims: Claims, character_id: UUID):
    if character_id not in claims.character_ids:
        raise SafeError(404, "not_found", "Resource not found.")


def _token(credentials):
    if not credentials or credentials.scheme.lower() != "bearer":
        raise SafeError(401, "unauthorized", "Authentication required.")
    return credentials.credentials


def user_auth(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> Claims:
    return legacy_claims(_token(credentials))


def learner_account_token(token: str) -> bool:
    """Select a verifier using the header. This does not authenticate a credential."""
    try:
        return jwt.get_unverified_header(token).get("typ") == LEARNER_ACCOUNT_TOKEN_TYPE
    except jwt.PyJWTError:
        return False


def legacy_claims(token: str) -> Claims:
    try:
        payload = jwt.decode(
            token, public_key(), algorithms=["EdDSA"],
            audience=os.getenv("DEMO_AUDIENCE", "avelius-api"),
            issuer=os.getenv("DEMO_ISSUER", "avelius-team"),
            options={"require": ["sub", "role", "case_ids", "iss", "aud", "exp", "iat"]},
        )
        legacy_fields = ("sub", "role", "case_ids", "path_ids", "character_ids")
        return Claims(**{key: payload[key] for key in legacy_fields if key in payload})
    except (jwt.PyJWTError, ValidationError, ValueError):
        raise SafeError(401, "unauthorized", "Authentication required.") from None


def learner(claims: Claims = Depends(user_auth)) -> Claims:
    if claims.role != "learner":
        raise SafeError(403, "forbidden", "Learner access required.")
    return claims


def educator(claims: Claims = Depends(user_auth)) -> Claims:
    if claims.role != "educator":
        raise SafeError(403, "forbidden", "Educator access required.")
    return claims


def service_auth(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    token = _token(credentials)
    expected = os.getenv("SERVICE_TOKEN")
    if not expected or not hmac.compare_digest(token.encode(), expected.encode()):
        raise SafeError(401, "unauthorized", "Authentication required.")


def response(error: SafeError):
    fields = [f.model_dump() if hasattr(f, "model_dump") else f for f in (error.fields or [])]
    body = {"code": error.code, "message": error.message, "fields": fields}
    if error.current_revision is not None:
        body["current_revision"] = error.current_revision
    headers = {"Cache-Control": "no-store"}
    if error.status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    if error.retry_after is not None:
        headers["Retry-After"] = str(error.retry_after)
    return JSONResponse({"error": body}, status_code=error.status, headers=headers)


def field_path(loc):
    segments = [str(v).replace("~", "~0").replace("/", "~1") for v in loc]
    if segments and segments[0] in {"body", "query", "header", "path"}:
        segments.pop(0)
    return "".join("/" + value for value in segments)


def install(app: FastAPI):
    @app.middleware("http")
    async def secure_response(request: Request, call_next):
        if request.url.scheme != "https" and not local_http_enabled() and request.url.path != "/health":
            return response(SafeError(403, "tls_required", "Use a secure connection."))
        try:
            result = await call_next(request)
        except Exception:
            # External input, SQL parameters and exception messages can carry private data.
            return response(SafeError(503, "temporarily_unavailable", "Service temporarily unavailable."))
        result.headers["Cache-Control"] = "no-store"
        return result

    @app.exception_handler(SafeError)
    async def safe_error(request, error):
        return response(error)

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        fields = []
        for issue in exc.errors():
            path = field_path(issue["loc"])
            if path == "/password" and issue["type"] == "string_too_long":
                maximum = issue["ctx"]["max_length"]
                fields.append({"path": path, "code": "password_length", "message": f"Use at most {maximum} characters."})
            else:
                fields.append({"path": path, "code": "invalid", "message": "Invalid field."})
        return response(SafeError(422, "invalid_fields", "Check the submitted fields.", fields=fields))

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        message = {404: "Resource not found.", 405: "Method not allowed."}.get(exc.status_code, "Request failed.")
        return response(SafeError(exc.status_code, "not_found" if exc.status_code == 404 else "http_error", message))
