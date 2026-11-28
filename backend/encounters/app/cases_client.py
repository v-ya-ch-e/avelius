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
