from typing import Annotated
from uuid import UUID

from avelius_contracts.access import Claims, SafeError, educator, learner, require_case, user_auth
from avelius_contracts.models import Attempt as AttemptDTO, Positive, Resolve, Review as ReviewDTO, Wire
from fastapi import APIRouter, Depends, Header
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from . import cases_client
from .db import transaction
from .models import Attempt, Review

router = APIRouter()
StartKey = Annotated[UUID, Header(alias="Idempotency-Key")]


class Start(Wire):
    case_id: UUID
    expected_version_id: UUID


class Preview(Wire):
    draft_revision: Positive


class Detail(Wire):
    attempt: AttemptDTO
    review: ReviewDTO | None


class Latest(Wire):
    attempt: AttemptDTO | None


def project(attempt):
    return attempt.public()


def get_attempt(session: Session, attempt_id: UUID, claims: Claims, *, owner_only=False, lock=False):
    query = select(Attempt).where(Attempt.id == attempt_id, Attempt.case_id.in_(claims.case_ids))
    if claims.role == "learner":
        query = query.where(Attempt.is_preview.is_(False), Attempt.owner_sub == claims.sub)
    elif owner_only:
        query = query.where(Attempt.owner_sub == claims.sub)
    if lock:
        query = query.with_for_update()
    attempt = session.scalar(query)
    if attempt is None:
        raise SafeError(404, "not_found", "Resource not found.")
    return attempt


def lock_key(session, namespace: str, key: str):
    session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
                    {"key": namespace + ":" + key})


def create_attempt(case_id: UUID, selector: Resolve, start_key: UUID, claims: Claims):
    require_case(claims, case_id)
    with transaction() as session:
        lock_key(session, "start", f"{start_key}:{claims.sub}")
        existing = session.scalar(select(Attempt).where(Attempt.owner_sub == claims.sub, Attempt.start_key == start_key))
        if existing is not None:
            if (existing.case_id != case_id or existing.version_id != selector.expected_version_id or
                    (existing.is_preview and existing.draft_revision != selector.draft_revision)):
                raise SafeError(409, "key_reused", "Use a new key for a new attempt.")
            return project(existing)
        bundle = cases_client.resolve(case_id, selector)
        attempt = Attempt(owner_sub=claims.sub, start_key=start_key, case_id=bundle.case_id,
                          version_id=bundle.version_id, is_preview=bundle.version_id is None,
                          draft_revision=bundle.draft_revision, bundle=bundle.model_dump(mode="json"))
        session.add(attempt)
        session.flush()
        return project(attempt)


@router.post("/v1/attempts", status_code=201, response_model=AttemptDTO, response_model_exclude_unset=True)
def start(body: Start, start_key: StartKey, claims: Claims = Depends(learner)):
    return create_attempt(body.case_id, Resolve(expected_version_id=body.expected_version_id), start_key, claims)


@router.post("/v1/studio/cases/{case_id}/previews", status_code=201, response_model=AttemptDTO,
             response_model_exclude_unset=True)
def preview(case_id: UUID, body: Preview, start_key: StartKey, claims: Claims = Depends(educator)):
    return create_attempt(case_id, Resolve(draft_revision=body.draft_revision), start_key, claims)


@router.get("/v1/attempts/latest", response_model=Latest, response_model_exclude_unset=True)
def latest(claims: Claims = Depends(learner)):
    with transaction() as session:
        attempt = session.scalar(select(Attempt).where(Attempt.owner_sub == claims.sub, Attempt.case_id.in_(claims.case_ids),
            Attempt.is_preview.is_(False), Attempt.phase == "ended", Attempt.started_at.is_not(None)
        ).order_by(Attempt.ended_at.desc(), Attempt.id.desc()).limit(1))
        return {"attempt": project(attempt) if attempt else None}


@router.get("/v1/attempts/{attempt_id}", response_model=Detail, response_model_exclude_unset=True)
def detail(attempt_id: UUID, claims: Claims = Depends(user_auth)):
    with transaction() as session:
        # Read the two rows under the attempt lock used to publish a revision.
        attempt = get_attempt(session, attempt_id, claims, lock=True)
        review = None
        if attempt.review_status == "available":
            current = session.get(Review, (attempt_id, attempt.transcript_revision))
            review = current.content if current else None
        return {"attempt": project(attempt), "review": review}
