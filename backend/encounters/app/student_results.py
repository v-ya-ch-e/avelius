"""Read student activity and current assessment results for one course publication."""
import base64
import binascii
import hmac
import json
import os
import re
from datetime import datetime
from uuid import UUID

from avelius_contracts import v2
from avelius_contracts.access import SafeError
from fastapi import APIRouter, Depends, Query
from sqlalchemy import text

from . import cases_client
from .attempts_v2 import PASS_PERCENT, not_found
from .db import transaction
from .product_access import ProductAccess, educator

router = APIRouter()

# Compute the summary and page from the same database snapshot. Restrict review
# data to the attempt's current revision and to exams the learner completed.
RESULTS = text("""
    WITH enrolled AS (
        SELECT subject, display_name FROM jsonb_to_recordset(CAST(:roster AS jsonb))
            AS member(subject text, display_name text)
    ), original AS (
        SELECT id, owner_sub, step_id, mode, phase, outcome, auto_completed, created_at, review_status,
               transcript_revision
        FROM path_attempts WHERE path_id = :path AND publication_id = :publication
            AND mode IN ('practice', 'exam')
    ), scoped AS (
        SELECT a.id, a.owner_sub, a.step_id, a.phase, a.created_at,
               CASE WHEN a.auto_completed THEN 'objectives_completed' ELSE a.outcome END AS outcome,
               CASE WHEN a.mode = 'exam' AND a.phase = 'ended' AND a.outcome <> 'ended_by_student'
                    THEN 'unavailable' ELSE a.review_status END AS review_status,
               CAST(r.content->>'score_percent' AS integer) AS score_percent,
               CAST(r.content->>'assessable_count' AS integer) AS assessable_count,
               jsonb_array_length(r.content->'criteria') AS objective_count,
               CASE WHEN r.content->>'score_percent' IS NOT NULL THEN
                   a.outcome = 'ended_by_student' AND CAST(r.content->>'score_percent' AS integer) >= :pass_percent
               END AS passed
        FROM original a LEFT JOIN path_reviews r ON r.attempt_id = a.id AND r.revision = a.transcript_revision
            AND a.phase = 'ended' AND a.review_status = 'available'
            AND (a.mode <> 'exam' OR a.outcome = 'ended_by_student')
        WHERE CAST(:step AS uuid) IS NULL OR a.step_id = :step
    ), members AS (
        SELECT subject FROM enrolled UNION SELECT owner_sub FROM original
    ), activity AS (
        SELECT owner_sub, count(*) AS attempt_count, count(DISTINCT step_id) FILTER (WHERE passed) AS passed_step_count,
               count(score_percent) AS scored_attempt_count, sum(score_percent) AS score_sum
        FROM scoped GROUP BY owner_sub
    ), latest AS (
        SELECT DISTINCT ON (owner_sub) * FROM scoped ORDER BY owner_sub, created_at DESC, id DESC
    ), students AS (
        SELECT encode(sha256(convert_to(m.subject, 'UTF8') || :course_key), 'hex') AS student_id,
               e.display_name, coalesce(a.attempt_count, 0) AS attempt_count,
               coalesce(a.passed_step_count, 0) AS passed_step_count,
               l.id, l.step_id, l.phase, l.outcome, l.review_status, l.created_at,
               l.score_percent, l.assessable_count, l.objective_count, l.passed
        FROM members m LEFT JOIN enrolled e ON e.subject = m.subject
          LEFT JOIN activity a ON a.owner_sub = m.subject LEFT JOIN latest l ON l.owner_sub = m.subject
    ), summary AS (
        SELECT (SELECT count(*) FROM members) AS student_count, count(*) AS active_student_count,
               CAST(coalesce(sum(scored_attempt_count), 0) AS bigint) AS scored_attempt_count,
               CAST(round(sum(score_sum) / nullif(sum(scored_attempt_count), 0)) AS integer) AS average_score_percent
        FROM activity
    ), page AS (
        SELECT * FROM students WHERE CAST(:after_id AS text) IS NULL
            OR (CAST(:after_time AS timestamptz) IS NOT NULL AND (created_at IS NULL OR created_at < :after_time))
            OR (created_at IS NOT DISTINCT FROM CAST(:after_time AS timestamptz) AND student_id > :after_id)
        ORDER BY created_at DESC NULLS LAST, student_id LIMIT :limit
    )
    SELECT summary.*, page.* FROM summary LEFT JOIN page ON true
    ORDER BY page.created_at DESC NULLS LAST, page.student_id
""")


def cursor_for(scope, row):
    at = row["created_at"].isoformat() if row["created_at"] is not None else ""
    return base64.urlsafe_b64encode(f"{scope}|{at}|{row['student_id']}".encode("ascii")).decode("ascii")


def read_cursor(cursor, scope):
    if cursor is None:
        return None, None
    try:
        supplied, date, student_id = base64.b64decode(cursor, altchars=b"-_", validate=True).decode("ascii").split("|")
        at = datetime.fromisoformat(date) if date else None
        if supplied != scope or (at is not None and at.tzinfo is None) or not re.fullmatch(r"[a-f0-9]{64}", student_id):
            raise ValueError
        return at, student_id
    except (ValueError, UnicodeError, binascii.Error):
        raise SafeError(422, "invalid_cursor", "Reload the student results.") from None


def student_result(row):
    attempt = (v2.StudentAttemptResult(**{field: row[field] for field in v2.StudentAttemptResult.model_fields})
               if row["id"] is not None else None)
    return v2.StudentResult(student_id=row["student_id"], display_name=row["display_name"],
                            attempt_count=row["attempt_count"], passed_step_count=row["passed_step_count"],
                            latest_attempt=attempt)


@router.get("/v2/studio/paths/{path_id}/results")
def results(path_id: UUID, publication_id: UUID, step_id: UUID | None = None,
            cursor: str | None = Query(None, max_length=320), limit: int = Query(25, ge=1, le=100),
            access: ProductAccess = Depends(educator)) -> v2.StudentResults:
    roster = access.course_roster(path_id)
    scope = f"{path_id}:{publication_id}:{step_id or ''}"
    after_time, after_id = read_cursor(cursor, scope)
    path = cases_client.published_path(path_id, publication_id)
    steps = [v2.ResultsStep(step_id=step.step_id, title=step.title, mode=step.mode) for step in path.steps]
    if step_id is not None and not any(step.step_id == step_id for step in steps):
        raise not_found()

    # A student identifier is stable within this course and cannot identify a learner in another course.
    course_key = hmac.digest(os.environ["SERVICE_TOKEN"].encode(), f"student-results:{path_id}".encode(), "sha256")
    with transaction() as session:
        rows = session.execute(RESULTS, {"path": path_id, "publication": publication_id, "step": step_id,
                                        "pass_percent": PASS_PERCENT, "course_key": course_key,
                                        "roster": json.dumps([member.model_dump() for member in roster]),
                                        "after_time": after_time, "after_id": after_id, "limit": limit + 1}).mappings().all()
    summary = v2.ResultsSummary(**{field: rows[0][field] for field in v2.ResultsSummary.model_fields})
    return v2.StudentResults(path_id=path_id, publication_id=publication_id, step_id=step_id, steps=steps, summary=summary,
                             items=[student_result(row) for row in rows[:limit] if row["student_id"] is not None],
                             next_cursor=cursor_for(scope, rows[limit - 1]) if len(rows) > limit else None)
