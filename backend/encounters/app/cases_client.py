"""Service-authenticated, bounded reads of immutable Cases data."""
import os
from uuid import UUID

import httpx
from avelius_contracts.access import SafeError
from avelius_contracts.models import Bundle, Objectives, Resolve
from pydantic import ValidationError


def _exchange(method, path, schema, payload=None):
    base = os.environ.get("CASES_URL", "http://127.0.0.1:58001").rstrip("/")
    local = os.getenv("LOCAL_HTTP") == "1" and os.getenv("ADAPTER_MODE") == "fixture"
    token = os.getenv("SERVICE_TOKEN")
    unavailable = SafeError(503, "cases_unavailable", "Case information is temporarily unavailable.")
    if not token or not (base.startswith("https://") or (local and base.startswith("http://"))):
        raise unavailable
    try:
        res = httpx.request(method, base + path, json=payload, headers={"Authorization": f"Bearer {token}"},
                            timeout=3.0, follow_redirects=False, trust_env=False)
        if res.status_code == 404:
            raise SafeError(404, "not_found", "Resource not found.")
        if res.status_code == 409:
            if payload and "draft_revision" in payload:
                detail = res.json().get("error", {})
                revision = detail.get("current_revision")
                raise SafeError(409, "stale_draft", "Reload the saved draft.",
                                current_revision=revision if type(revision) is int and revision > 0 else None)
            raise SafeError(409, "version_changed", "Refresh the practice brief.")
        if res.status_code == 422 and payload and "draft_revision" in payload:
            raise SafeError(422, "invalid_draft", "Fix the draft checks before preview.")
        res.raise_for_status()
        return schema.model_validate(res.json())
    except (httpx.HTTPError, ValidationError, ValueError, AttributeError):
        raise unavailable from None


def resolve(case_id: UUID, selector: Resolve) -> Bundle:
    bundle = _exchange("POST", f"/internal/v1/cases/{case_id}/resolve", Bundle,
                       selector.model_dump(mode="json", exclude_unset=True))
    if (bundle.case_id != case_id or bundle.version_id != selector.expected_version_id
            or (selector.draft_revision is not None and bundle.draft_revision != selector.draft_revision)):
        raise SafeError(503, "invalid_pin", "Case information is temporarily unavailable.")
    return bundle


def objectives(case_id: UUID, version_id: UUID) -> Objectives:
    return _exchange("GET", f"/internal/v1/cases/{case_id}/publications/{version_id}/objectives", Objectives)


def resolve_step(path_id: UUID, step_id: UUID, selector):
    from avelius_contracts.v2 import Bundle as PathBundle

    pin = _exchange("POST", f"/internal/v2/paths/{path_id}/steps/{step_id}/resolve", PathBundle,
                    selector.model_dump(mode="json", exclude_unset=True))
    if (pin.path_id != path_id or pin.step_id != step_id or pin.publication_id != selector.expected_publication_id
            or (selector.draft_revision is not None and pin.draft_revision != selector.draft_revision)):
        raise SafeError(503, "invalid_pin", "Path information is temporarily unavailable.")
    return pin


def published_path(path_id: UUID, publication_id: UUID):
    from avelius_contracts.v2 import PublicPath

    path = _exchange("GET", f"/internal/v2/paths/{path_id}/publications/{publication_id}", PublicPath)
    if (path.path_id != path_id or path.publication_id != publication_id
            or any((s.path_id, s.publication_id) != (path_id, publication_id) for s in path.steps)
            or len({s.step_id for s in path.steps}) != len(path.steps)):
        raise SafeError(503, "invalid_publication", "Path information is temporarily unavailable.")
    return path


def step_assessment(path_id: UUID, publication_id: UUID, step_id: UUID):
    from avelius_contracts.v2 import Assessment

    return _exchange("GET", f"/internal/v2/paths/{path_id}/publications/{publication_id}/steps/{step_id}/objectives",
                     Assessment)
