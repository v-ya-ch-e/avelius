"""Read retained single-case attempts with their original grants and evidence."""
from typing import Annotated
from uuid import UUID

from avelius_contracts.access import SafeError
from avelius_contracts.models import Attempt as AttemptDTO, Review as ReviewDTO, Turn as TurnDTO, Wire
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import transaction
from .models import Attempt, Review, Turn
from .product_access import ProductAccess, learner, user_auth

router = APIRouter()


class Detail(Wire):
    attempt: AttemptDTO
    review: ReviewDTO | None


class Latest(Wire):
    attempt: AttemptDTO | None


def get_attempt(session: Session, attempt_id: UUID, access: ProductAccess):
    attempt = session.get(Attempt, attempt_id)
    if attempt is None:
        access.authorize()
        raise SafeError(404, "not_found", "Resource not found.")
    claims = access.authorize(case_id=attempt.case_id)
    if ((claims.role == "learner" and attempt.is_preview)
            or ((claims.role == "learner" or attempt.is_preview) and attempt.owner_sub != claims.sub)):
        raise SafeError(404, "not_found", "Resource not found.")
    return attempt


@router.get("/v1/attempts/latest", response_model=Latest, response_model_exclude_unset=True)
def latest(access: ProductAccess = Depends(learner)):
    claims = access.authorize(include_archive=True)
    with transaction() as session:
        attempt = session.scalar(select(Attempt).where(Attempt.owner_sub == claims.sub, Attempt.case_id.in_(claims.case_ids),
            Attempt.is_preview.is_(False), Attempt.phase == "ended", Attempt.started_at.is_not(None)
        ).order_by(Attempt.ended_at.desc(), Attempt.id.desc()).limit(1))
        return {"attempt": attempt.public() if attempt else None}


@router.get("/v1/attempts/{attempt_id}", response_model=Detail, response_model_exclude_unset=True)
def detail(attempt_id: UUID, access: ProductAccess = Depends(user_auth)):
    with transaction() as session:
        attempt = get_attempt(session, attempt_id, access)
        review = session.get(Review, (attempt.id, attempt.transcript_revision)) if attempt.review_status == "available" else None
        return {"attempt": attempt.public(), "review": review.content if review else None}


class TranscriptRead(Wire):
    revision: int
    turns: list[TurnDTO]


def public_turns(rows: list[Turn]) -> list[TurnDTO]:
    result = []
    for row in sorted(rows, key=lambda row: (row.start_ms, row.source_state.get("final_order", 2**31), row.id)):
        if not row.text:
            continue
        body = row.text
        if row.finality == "provisional" and "adapter" in row.source_keys:
            if "client" not in row.source_keys:
                continue
            body = row.source_state.get("client_caption", row.text)
        if row.speaker == "patient":
            if row.verified_prefix_chars:
                body = body[:row.verified_prefix_chars]
            elif row.finality == "final" or row.interrupted or "approved" in row.source_keys or "client" not in row.source_keys:
                continue
        result.append(TurnDTO(id=row.id, start_ms=row.start_ms, end_ms=row.end_ms, speaker=row.speaker,
                           text=body, interrupted=row.interrupted, finality=row.finality,
                           delivery=row.delivery, verified_prefix_chars=row.verified_prefix_chars))
    return result


@router.get("/v1/attempts/{attempt_id}/transcript")
def transcript(attempt_id: UUID, revision: Annotated[int | None, Query(ge=0)] = None,
               access: ProductAccess = Depends(user_auth)) -> TranscriptRead:
    with transaction() as session:
        attempt = get_attempt(session, attempt_id, access)
        if revision is not None and revision != attempt.transcript_revision:
            raise SafeError(409, "revision_changed", "Refresh the attempt to read its current transcript.",
                            current_revision=attempt.transcript_revision)
        rows = list(session.scalars(select(Turn).where(Turn.attempt_id == attempt.id)))
        return TranscriptRead(revision=attempt.transcript_revision, turns=public_turns(rows))
