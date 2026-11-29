"""Service-authenticated, bounded reads of immutable Cases data."""
import os
from uuid import UUID

import httpx
from avelius_contracts.access import SafeError
from avelius_contracts.accounts import AuthorizationRequest, AuthorizationResult
from avelius_contracts.keys import local_http_enabled
from avelius_contracts.models import ErrorEnvelope
from avelius_contracts import v2
from pydantic import ValidationError


def _request(method, path, payload=None, headers=None):
    base = os.environ.get("CASES_URL", "http://127.0.0.1:58001").rstrip("/")
    token = os.getenv("SERVICE_TOKEN")
    if not token or not (base.startswith("https://") or (local_http_enabled() and base.startswith("http://"))):
        raise ValueError("Private Cases ingress is unavailable")
    return httpx.request(method, base + path, json=payload, headers={**(headers or {}),
                         "Authorization": f"Bearer {token}"}, timeout=3.0, follow_redirects=False, trust_env=False)


def _exchange(method, path, schema, payload=None):
    try:
        res = _request(method, path, payload)
        if res.status_code == 404:
            raise SafeError(404, "not_found", "Resource not found.")
        if res.status_code == 409:
            raise SafeError(409, "version_changed", "Refresh the published course.")
        res.raise_for_status()
        return schema.model_validate(res.json())
    except (httpx.HTTPError, ValidationError, ValueError, AttributeError, OSError):
        raise SafeError(503, "cases_unavailable", "Case information is temporarily unavailable.") from None


def resolve_authorization(body: AuthorizationRequest, headers):
    try:
        res = _request("POST", "/internal/v2/auth/resolve", body.model_dump(mode="json"), headers)
        if res.status_code in {401, 403, 404}:
            code = ErrorEnvelope.model_validate(res.json()).error.code
            if res.status_code == 401 and code in {"unauthorized", "session_expired"}:
                raise SafeError(401, code, "Sign in to continue.")
            if res.status_code == 403 and code in {"forbidden", "csrf_rejected"}:
                raise SafeError(403, code, "This request is not allowed.")
            if (res.status_code, code) == (404, "not_found"):
                raise SafeError(404, code, "Resource not found.")
        res.raise_for_status()
        result = AuthorizationResult.model_validate(res.json())
        if ((body.role is not None and result.role != body.role)
                or (body.kind == "legacy") != (result.account_id is None)
                or (body.kind == "studio" and result.role != "educator")
                or (body.kind == "learner" and result.role != "learner")
                or (result.course_roster and (not body.include_course_roster or body.path_id is None
                                               or result.role != "educator" or result.account_id is None))):
            raise ValueError("Invalid authorization result")
        return result, res.headers.get("Set-Cookie")
    except (httpx.HTTPError, ValidationError, ValueError, AttributeError, OSError):
        raise SafeError(503, "authorization_unavailable", "Authorization is temporarily unavailable.",
                        retry_after=3) from None


def resolve_step(path_id: UUID, step_id: UUID, selector: v2.Resolve) -> v2.Bundle:
    pin = _exchange("POST", f"/internal/v2/paths/{path_id}/steps/{step_id}/resolve", v2.Bundle,
                    selector.model_dump(mode="json", exclude_unset=True))
    if (pin.path_id, pin.step_id, pin.publication_id) != (path_id, step_id, selector.expected_publication_id):
        raise SafeError(503, "invalid_pin", "Course information is temporarily unavailable.")
    return pin


def published_path(path_id: UUID, publication_id: UUID):
    path = _exchange("GET", f"/internal/v2/paths/{path_id}/publications/{publication_id}", v2.PublicPath)
    if (path.path_id != path_id or path.publication_id != publication_id
            or any((s.path_id, s.publication_id) != (path_id, publication_id) for s in path.steps)
            or len({s.step_id for s in path.steps}) != len(path.steps)):
        raise SafeError(503, "invalid_publication", "Course information is temporarily unavailable.")
    return path


def step_assessment(path_id: UUID, publication_id: UUID, step_id: UUID):
    return _exchange("GET", f"/internal/v2/paths/{path_id}/publications/{publication_id}/steps/{step_id}/objectives",
                     v2.Assessment)
