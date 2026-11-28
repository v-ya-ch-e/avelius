"""Version-specific attempt pages and objective denominators for case educators."""
import base64
import binascii
from datetime import datetime
from uuid import UUID

from avelius_contracts.access import Claims, SafeError, educator, require_case
from avelius_contracts.models import Attempt as AttemptDTO, Coverage, Stats, Wire
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, text, tuple_

from . import cases_client
from .attempts import project
from .db import transaction
from .models import Attempt

router = APIRouter()


class Page(Wire):
    items: list[AttemptDTO]
    next_cursor: str | None


def encode_cursor(row):
    fields = (str(row.case_id), str(row.version_id), row.created_at.isoformat(), str(row.id))
    return base64.urlsafe_b64encode("|".join(fields).encode("ascii")).decode("ascii")


def decode_cursor(cursor, case_id, version_id):
    try:
        decoded = base64.b64decode(cursor, altchars=b"-_", validate=True).decode("ascii")
        case, version, timestamp, last_id = decoded.split("|")
        stamp = datetime.fromisoformat(timestamp)
        if (UUID(case), UUID(version)) != (case_id, version_id) or stamp.tzinfo is None:
            raise ValueError
        return stamp, UUID(last_id)
    except (ValueError, UnicodeError, binascii.Error):
        raise SafeError(422, "invalid_fields", "Invalid attempt cursor.",
                        fields=[{"path": "/cursor", "code": "invalid", "message": "Reload the attempt list."}]) from None


@router.get("/v1/studio/cases/{case_id}/attempts", response_model_exclude_unset=True)
def list_attempts(case_id: UUID, version_id: UUID, cursor: str | None = Query(None, max_length=256),
                  limit: int = Query(25, ge=1, le=100), claims: Claims = Depends(educator)) -> Page:
    require_case(claims, case_id)
    before = decode_cursor(cursor, case_id, version_id) if cursor is not None else None
    cases_client.objectives(case_id, version_id)  # Distinguish an empty cohort from an unknown publication.
    query = select(Attempt).where(Attempt.case_id == case_id, Attempt.version_id == version_id,
                                  Attempt.is_preview.is_(False))
    if before:
        query = query.where(tuple_(Attempt.created_at, Attempt.id) < before)
    with transaction() as session:
        rows = session.scalars(query.order_by(Attempt.created_at.desc(), Attempt.id.desc()).limit(limit+1)).all()
        return Page(items=[project(a) for a in rows[:limit]],
                    next_cursor=encode_cursor(rows[limit-1]) if len(rows) > limit else None)


# Take one statement snapshot. A correction can never move a denominator
# between groups halfway through computing the same response. Only aggregated
# communication statuses leave the DB; quotes and patient bundles stay there.
GROUPS = text("""
    SELECT a.phase, a.outcome, a.review_status, a.transcript_status, a.review_reason,
           scores.by_objective, count(*) AS attempts
    FROM attempts a
    LEFT JOIN reviews r ON r.attempt_id = a.id AND r.transcript_revision = a.transcript_revision
                       AND a.review_status = 'available'
    LEFT JOIN LATERAL (
        SELECT jsonb_object_agg(result->>'objective_id', result->'status') AS by_objective
        FROM jsonb_array_elements(r.content->'objectives') result
    ) scores ON true
    WHERE a.case_id = :case_id AND a.version_id = :version_id AND NOT a.is_preview
    GROUP BY a.phase, a.outcome, a.review_status, a.transcript_status, a.review_reason, scores.by_objective
""")


@router.get("/v1/studio/cases/{case_id}/stats")
def stats(case_id: UUID, version_id: UUID, claims: Claims = Depends(educator)) -> Stats:
    require_case(claims, case_id)
    catalogue = cases_client.objectives(case_id, version_id)
    coverage = [Coverage(objective_id=o.id, label=o.public_focus, demonstrated=0, assessable=0,
                         cannot_assess=0, awaiting_or_failed_review=0) for o in catalogue.objectives]
    totals = dict(attempt_count=0, in_progress=0, ended_by_student=0, interrupted=0, failed_to_start=0)
    with transaction() as session:
        for group in session.execute(GROUPS, {"case_id": case_id, "version_id": version_id}):
            n = group.attempts
            totals["attempt_count"] += n
            if group.phase != "ended":
                totals["in_progress"] += n
                continue
            totals[group.outcome] += n
            for objective in coverage:
                status = (group.by_objective or {}).get(str(objective.objective_id))
                if status in {"demonstrated", "partly_demonstrated", "not_observed"}:
                    objective.assessable += n
                    if status == "demonstrated":
                        objective.demonstrated += n
                elif status == "cannot_assess" or group.transcript_status == "unavailable" or (
                    group.review_status == "unavailable" and group.review_reason == "no_usable_transcript"
                ):
                    objective.cannot_assess += n
                else:
                    objective.awaiting_or_failed_review += n
    return Stats(version_id=version_id, objectives=coverage, **totals)
