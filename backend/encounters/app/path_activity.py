"""Progress and educator cohorts are facts about original attempts on one published step."""
import base64
import binascii
from datetime import datetime
from uuid import UUID

from avelius_contracts import v2
from avelius_contracts.access import SafeError
from avelius_contracts.models import Coverage
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, text, tuple_

from . import cases_client
from .attempts_v2 import assessment_detail, get_attempt, not_found, passed_steps, project, step_eligibility
from .db import transaction
from .models_v2 import PathAttempt, TranscriptSnapshot
from .product_access import ProductAccess, educator, learner
from .stream_evidence import review_disclosures

router = APIRouter()
STUDIO = "/v2/studio/paths/{path_id}/steps/{step_id}"
PROGRESS = text("""
    SELECT step_id, count(started_at) AS started,
           count(*) FILTER (WHERE outcome = 'ended_by_student') AS ended,
           count(*) FILTER (WHERE outcome = 'interrupted') AS interrupted,
           count(*) FILTER (WHERE outcome = 'failed_to_start') AS failed_to_start,
           (array_agg(id ORDER BY created_at DESC,id DESC) FILTER (
              WHERE outcome IS DISTINCT FROM 'failed_to_start'))[1] AS latest_attempt_id,
           (array_agg(id ORDER BY created_at DESC,id DESC) FILTER (WHERE phase <> 'ended'))[1] AS in_progress_attempt_id,
           (array_agg(id ORDER BY ended_at DESC,id DESC) FILTER (
              WHERE phase = 'ended' AND started_at IS NOT NULL))[1] AS latest_finished_attempt_id
    FROM path_attempts WHERE path_id = :path AND publication_id = :pub AND owner_sub = :sub
         AND mode IN ('practice','exam') GROUP BY step_id
""")


@router.get("/v2/paths/{path_id}/progress")
def progress(path_id: UUID, publication_id: UUID, access: ProductAccess = Depends(learner)) -> v2.Progress:
    claims = access.authorize(path_id=path_id)
    path = cases_client.published_path(path_id, publication_id)
    with transaction() as session:
        passed = passed_steps(session, claims.sub, path_id, publication_id)
        groups = {row["step_id"]: row for row in session.execute(
            PROGRESS, {"path": path_id, "pub": publication_id, "sub": claims.sub}
        ).mappings()}
    steps = []
    for step_id, completed, can_start in step_eligibility(path.steps, passed):
        activity = groups.get(step_id) or {
            "step_id": step_id, "started": 0, "ended": 0, "interrupted": 0, "failed_to_start": 0,
            "latest_attempt_id": None, "in_progress_attempt_id": None, "latest_finished_attempt_id": None,
        }
        steps.append(v2.StepActivity(**activity, completed=completed, can_start=can_start))
    return v2.Progress(path_id=path_id, publication_id=publication_id, steps=steps)


def cursor_for(attempt):
    fields = (attempt.path_id, attempt.publication_id, attempt.step_id, attempt.created_at.isoformat(), attempt.id)
    return base64.urlsafe_b64encode("|".join(map(str, fields)).encode("ascii")).decode("ascii")


def read_cursor(cursor, path, publication, step):
    try:
        fields = base64.b64decode(cursor, altchars=b"-_", validate=True).decode("ascii").split("|")
        if len(fields) != 5 or tuple(map(UUID, fields[:3])) != (path, publication, step):
            raise ValueError
        stamp = datetime.fromisoformat(fields[3])
        if stamp.tzinfo is None:
            raise ValueError
        return stamp, UUID(fields[4])
    except (ValueError, UnicodeError, binascii.Error):
        raise SafeError(422, "invalid_cursor", "Reload the attempt list.") from None


@router.get(STUDIO + "/attempts")
def attempts(path_id: UUID, step_id: UUID, publication_id: UUID, cursor: str | None = Query(None, max_length=320),
             limit: int = Query(25, ge=1, le=100), access: ProductAccess = Depends(educator)) -> v2.AttemptPage:
    access.authorize(path_id=path_id)
    before = read_cursor(cursor, path_id, publication_id, step_id) if cursor is not None else None
    cases_client.step_assessment(path_id, publication_id, step_id)
    query = select(PathAttempt).where(PathAttempt.path_id == path_id, PathAttempt.step_id == step_id,
                                      PathAttempt.publication_id == publication_id,
                                      PathAttempt.mode.in_(("practice", "exam")))
    if before:
        query = query.where(tuple_(PathAttempt.created_at, PathAttempt.id) < before)
    with transaction() as session:
        rows = session.scalars(query.order_by(PathAttempt.created_at.desc(), PathAttempt.id.desc()).limit(limit + 1)).all()
        return v2.AttemptPage(items=[project(row) for row in rows[:limit]],
                              next_cursor=cursor_for(rows[limit - 1]) if len(rows) > limit else None)


@router.get(STUDIO + "/attempts/{attempt_id}")
def inspect_attempt(path_id: UUID, step_id: UUID, publication_id: UUID, attempt_id: UUID,
                    access: ProductAccess = Depends(educator)) -> v2.StudioDetail:
    with transaction() as session:
        attempt, _ = get_attempt(session, attempt_id, access, lock=True)
        if (attempt.path_id, attempt.step_id, attempt.publication_id) != (path_id, step_id, publication_id):
            raise not_found()
        if attempt.mode not in {"practice", "exam"}:
            raise not_found()
        pin = v2.EducatorPin.model_validate({name: attempt.pin[name] for name in v2.EducatorPin.model_fields})
        snapshot = session.get(TranscriptSnapshot, (attempt.id, attempt.transcript_revision))
        findings = review_disclosures(session, attempt, snapshot.turns) if snapshot else []
        detail = assessment_detail(session, attempt)
        return v2.StudioDetail(attempt=detail.attempt, review=detail.review, passed=detail.passed, recap=detail.recap,
                               pin=pin, disclosures=findings)


# Evaluate the cohort and its revision-matching review under a single PostgreSQL statement snapshot.
GROUPS = text("""
    SELECT a.phase, CASE WHEN a.auto_completed THEN 'objectives_completed' ELSE a.outcome END AS outcome,
           a.review_status, a.transcript_status,
           (a.mode = 'exam' AND a.phase = 'ended' AND a.outcome <> 'ended_by_student') AS incomplete_exam,
           scores.by_objective, count(*) AS size
      FROM path_attempts a
      LEFT JOIN path_reviews r ON r.attempt_id = a.id AND r.revision = a.transcript_revision
                               AND a.phase = 'ended' AND a.review_status = 'available'
                               AND (a.mode <> 'exam' OR a.outcome = 'ended_by_student')
      LEFT JOIN LATERAL (SELECT jsonb_object_agg(item->>'objective_id', item->'status') AS by_objective
        FROM jsonb_array_elements(r.content->'objectives') item) scores ON true
     WHERE a.path_id = :path AND a.step_id = :step AND a.publication_id = :pub
           AND a.mode IN ('practice','exam')
     GROUP BY a.mode,a.phase,a.outcome,a.auto_completed,a.review_status,a.transcript_status,scores.by_objective
""")


@router.get(STUDIO + "/stats")
def stats(path_id: UUID, step_id: UUID, publication_id: UUID, access: ProductAccess = Depends(educator)) -> v2.Stats:
    access.authorize(path_id=path_id)
    assessment = cases_client.step_assessment(path_id, publication_id, step_id)
    objectives = [Coverage(objective_id=o.id, label=o.public_focus, demonstrated=0, assessable=0,
                           cannot_assess=0, awaiting_or_failed_review=0) for o in assessment.objectives]
    totals = dict(attempt_count=0, in_progress=0, ended_by_student=0, objectives_completed=0,
                  interrupted=0, failed_to_start=0)
    with transaction() as session:
        for group in session.execute(GROUPS, {"path": path_id, "step": step_id, "pub": publication_id}):
            totals["attempt_count"] += group.size
            totals[group.outcome if group.phase == "ended" else "in_progress"] += group.size
            for objective in objectives:
                status = (group.by_objective or {}).get(str(objective.objective_id))
                if status in {"demonstrated", "partly_demonstrated", "not_observed"}:
                    objective.assessable += group.size
                    if status == "demonstrated":
                        objective.demonstrated += group.size
                elif status == "cannot_assess" or group.transcript_status == "unavailable" or group.incomplete_exam:
                    objective.cannot_assess += group.size
                else:
                    objective.awaiting_or_failed_review += group.size
    return v2.Stats(path_id=path_id, publication_id=publication_id, step_id=step_id, objectives=objectives, **totals)
