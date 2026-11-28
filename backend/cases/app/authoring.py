from uuid import UUID

from avelius_contracts.access import Claims, SafeError, educator, require_case, user_auth
from avelius_contracts.models import Draft, FieldError, Positive, Publication, Wire
from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import seed
from .assets import MEDIA, PORTRAITS, VOICES
from .case_validation import playable_checks, structural_checks
from .db import transaction
from .models import Case, DraftRevision, Published

router = APIRouter()


class SaveDraft(Wire):
    base_revision: Positive
    draft: Draft


class StudioCase(Wire):
    case_id: UUID
    draft_revision: Positive
    draft: Draft
    checks: list[FieldError]
    publication: Publication | None


def load_case(session: Session, case_id: UUID, *, lock=False) -> Case:
    query = select(Case).where(Case.id == case_id)
    case = session.scalar(query.with_for_update() if lock else query)
    if case is None:
        raise SafeError(404, "not_found", "Resource not found.")
    return case


def load_draft(session: Session, case_id: UUID, revision: int) -> Draft:
    saved = session.get_one(DraftRevision, (case_id, revision))
    return Draft.model_validate(saved.draft)


def public_metadata(record: Published) -> Publication:
    return Publication(case_id=record.case_id, version_id=record.id, version_number=record.version_number,
                       draft_revision=record.draft_revision, published_at=record.published_at)


def studio_case(session: Session, case: Case, document: Draft) -> StudioCase:
    publication = None
    if case.current_version_id:
        publication = public_metadata(session.get_one(Published, case.current_version_id))
    return StudioCase(case_id=case.id, draft_revision=case.draft_revision, draft=document,
                      checks=playable_checks(document), publication=publication)


def require_revision(case: Case, expected: int):
    if case.draft_revision != expected:
        raise SafeError(409, "stale_draft", "Reload the saved draft.", current_revision=case.draft_revision)


@router.get("/v1/studio/case")
def get_case(claims: Claims = Depends(educator)) -> StudioCase:
    require_case(claims, seed.CASE_ID)
    with transaction() as session:
        case = load_case(session, seed.CASE_ID)
        return studio_case(session, case, load_draft(session, case.id, case.draft_revision))


@router.put("/v1/studio/cases/{case_id}/draft")
def save_draft(case_id: UUID, payload: SaveDraft, claims: Claims = Depends(educator)) -> StudioCase:
    require_case(claims, case_id)
    with transaction() as session:
        case = load_case(session, case_id, lock=True)
        require_revision(case, payload.base_revision)
        issues = structural_checks(payload.draft)
        if issues:
            raise SafeError(422, "invalid_fields", "Check the submitted fields.", fields=issues)
        case.draft_revision += 1
        session.add(DraftRevision(case_id=case.id, revision=case.draft_revision,
                                  draft=payload.draft.model_dump(mode="json"), saved_by=claims.sub))
        return studio_case(session, case, payload.draft)


@router.get("/v1/studio/assets")
def assets(claims: Claims = Depends(educator)):
    require_case(claims, seed.CASE_ID)
    return {"portraits": list(PORTRAITS.values()), "voices": list(VOICES.values())}


@router.get("/assets/mara-v1.svg", response_class=FileResponse)
def portrait(claims: Claims = Depends(user_auth)):
    require_case(claims, seed.CASE_ID)
    return FileResponse(MEDIA / "mara-v1.svg", media_type="image/svg+xml")


@router.get("/assets/mara-en-v1.mp3", response_class=FileResponse)
def audition(claims: Claims = Depends(educator)):
    require_case(claims, seed.CASE_ID)
    return FileResponse(MEDIA / "mara-en-v1.mp3", media_type="audio/mpeg")
