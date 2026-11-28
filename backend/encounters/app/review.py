"""Snapshot a transcript, generate without holding locks, and publish under the worker lease."""
import os
from datetime import UTC, datetime
from uuid import UUID

from avelius_contracts.access import Claims, SafeError, user_auth
from avelius_contracts.models import Objective
from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import transaction
from .interfaces import Apply, ReviewInput
from .jobs import enqueue
from .models import Attempt, Review, Turn
from .reconciliation import assessable_turns
from .review_evidence import grounded_review, validate_review

router = APIRouter()


def current_review(session: Session, attempt: Attempt) -> dict | None:
    if attempt.review_status != "available":
        return None
    row = session.get(Review, (attempt.id, attempt.transcript_revision))
    return row.content if row else None


def generate_candidate(snapshot: ReviewInput, *, complete: bool):
    if os.getenv("ADAPTER_MODE") == "fixture":
        behavior = os.getenv("REVIEW_FIXTURE_BEHAVIOR", "normal")
        if behavior == "invalid":
            return {"summary": "Unverified review"}
        if behavior == "timeout":
            raise TimeoutError("Review generation timed out.")
    return grounded_review(snapshot, complete).model_dump(mode="json")


def review_handler(attempt_id: UUID, revision: int, now: datetime) -> Apply:
    # Every transcript mutation takes the same parent lock. The rubric, turns,
    # completeness and revision therefore describe a single immutable input.
    with transaction() as session:
        attempt = session.get(Attempt, attempt_id, with_for_update=True)
        if attempt is None or attempt.transcript_revision != revision or attempt.phase != "ended":
            return lambda session: None
        rows = session.scalars(select(Turn).where(Turn.attempt_id == attempt_id))
        turns = assessable_turns(rows)
        rubric = [Objective.model_validate(row) for row in attempt.bundle["objectives"]]
        snapshot = ReviewInput(attempt_id, revision, rubric, turns)
        complete = attempt.transcript_status == "complete"

    content = None
    if snapshot.turns:
        candidate = generate_candidate(snapshot, complete=complete)
        content = validate_review(snapshot, candidate, complete=complete).model_dump(mode="json")

    def publish(session):
        # jobs.complete fences the revision and lease under the attempt lock.
        attempt = session.get(Attempt, attempt_id)
        if content is None:
            attempt.review_status = "unavailable"
            attempt.review_reason = "no_usable_transcript"
        else:
            session.add(Review(attempt_id=attempt_id, transcript_revision=revision, content=content,
                               generated_at=now))
            attempt.review_status = "available"
            attempt.review_reason = None

    return publish


@router.post("/v1/attempts/{a}/review/retry", responses={202: {}, 409: {}})
def retry_review(a: UUID, response: Response, claims: Claims = Depends(user_auth)):
    from .attempts import get_attempt

    with transaction() as session:
        attempt = get_attempt(session, a, claims, lock=True)
        if attempt.review_status == "available" and current_review(session, attempt) is not None:
            return {"review_status": "available", "transcript_revision": attempt.transcript_revision}
        if (attempt.phase != "ended" or attempt.review_status not in {"preparing", "failed"}
                or attempt.transcript_status not in {"partial", "complete"}):
            raise SafeError(409, "review_ineligible", "This review is unavailable for retry.")
        enqueue(session, a, "review", attempt.transcript_revision, datetime.now(UTC))
        attempt.review_status = "preparing"
        attempt.review_reason = None
        response.status_code = 202
        return {"review_status": "preparing", "transcript_revision": attempt.transcript_revision}
