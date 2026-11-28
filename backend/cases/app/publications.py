import base64
import binascii
from uuid import UUID

from avelius_contracts.access import Claims, SafeError, educator, learner, require_case, service_auth
from avelius_contracts.models import (Brief, Bundle, Draft, Focus, Objectives, Positive, Publication,
                                    PublicPatient, Resolve, Wire)
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select

from . import seed
from .assets import PORTRAITS
from .authoring import load_case, load_draft, public_metadata, require_revision
from .case_validation import playable_checks
from .db import transaction
from .models import Published

router = APIRouter()


class Publish(Wire):
    draft_revision: Positive


class History(Wire):
    items: list[Publication]
    next_cursor: str | None


class Practice(Wire):
    brief: Brief | None


def require_playable(draft: Draft):
    issues = playable_checks(draft)
    if issues:
        raise SafeError(422, "invalid_draft", "Complete the saved draft before continuing.", fields=issues)


def pin(case_id: UUID, revision: int, draft: Draft, published: Published | None) -> Bundle:
    selected = next(preset for preset in draft.presets if preset.key == draft.active_preset)
    return Bundle(**draft.model_dump(exclude={"presets", "active_preset"}),
                  case_id=case_id, draft_revision=revision, version_id=published.id if published else None,
                  version_number=published.version_number if published else None, selected_preset=selected)


@router.post("/v1/studio/cases/{case_id}/publications", status_code=201,
             responses={200: {"model": Publication}})
def publish(case_id: UUID, payload: Publish, response: Response, claims: Claims = Depends(educator)) -> Publication:
    require_case(claims, case_id)
    with transaction() as session:
        case = load_case(session, case_id, lock=True)
        existing = session.scalar(select(Published).where(Published.case_id == case_id,
                                                          Published.draft_revision == payload.draft_revision))
        if existing:
            response.status_code = 200
            return public_metadata(existing)
        require_revision(case, payload.draft_revision)
        require_playable(load_draft(session, case.id, case.draft_revision))
        number = 1
        if case.current_version_id:
            number += session.get_one(Published, case.current_version_id).version_number
        version = Published(case_id=case.id, version_number=number, draft_revision=case.draft_revision,
                            published_by=claims.sub)
        session.add(version)
        session.flush()
        case.current_version_id = version.id
        return public_metadata(version)


def cursor_for(case_id, number):
    return base64.urlsafe_b64encode(f"{case_id}:{number}".encode("ascii")).decode("ascii")


def before_number(case_id, cursor):
    try:
        raw = base64.b64decode(cursor, altchars=b"-_", validate=True).decode("ascii")
        scope, number = raw.split(":")
        value = int(number)
        if scope != str(case_id) or not 0 < value < 2**31:
            raise ValueError
        return value
    except (ValueError, UnicodeError, binascii.Error):
        raise SafeError(422, "invalid_fields", "Invalid publication cursor.",
                        fields=[{"path": "/cursor", "code": "invalid", "message": "Reload publication history."}]) from None


@router.get("/v1/studio/cases/{case_id}/publications")
def history(case_id: UUID, cursor: str | None = Query(None, max_length=128),
            limit: int = Query(25, ge=1, le=100), claims: Claims = Depends(educator)) -> History:
    require_case(claims, case_id)
    with transaction() as session:
        load_case(session, case_id)
        query = select(Published).where(Published.case_id == case_id)
        if cursor is not None:
            query = query.where(Published.version_number < before_number(case_id, cursor))
        rows = session.scalars(query.order_by(Published.version_number.desc()).limit(limit + 1)).all()
        next_cursor = cursor_for(case_id, rows[limit-1].version_number) if len(rows) > limit else None
        return History(items=[public_metadata(row) for row in rows[:limit]], next_cursor=next_cursor)


@router.get("/v1/practice")
def practice(claims: Claims = Depends(learner)) -> Practice:
    require_case(claims, seed.CASE_ID)
    with transaction() as session:
        case = load_case(session, seed.CASE_ID)
        if case.current_version_id is None:
            return Practice(brief=None)
        version = session.get_one(Published, case.current_version_id)
        draft = load_draft(session, case.id, version.draft_revision)
        lesson = draft.lesson
        patient = PublicPatient(name=draft.patient.name, age_years=draft.patient.age_years,
                                portrait_url=PORTRAITS[draft.patient.portrait_key]["url"])
        return Practice(brief=Brief(case_id=case.id, version_id=version.id, version_number=version.version_number,
                                    title=lesson.title, task=lesson.task, student_brief=lesson.student_brief,
                                    estimated_minutes=lesson.estimated_minutes, course_label=lesson.course_label,
                                    language=draft.language, patient=patient,
                                    focus=[obj.public_focus for obj in draft.objectives]))


@router.post("/internal/v1/cases/{case_id}/resolve", dependencies=[Depends(service_auth)])
def resolve(case_id: UUID, selector: Resolve) -> Bundle:
    with transaction() as session:
        case = load_case(session, case_id, lock=True)
        if selector.draft_revision is not None:
            require_revision(case, selector.draft_revision)
            draft = load_draft(session, case.id, case.draft_revision)
            require_playable(draft)
            return pin(case.id, case.draft_revision, draft, None)
        if selector.expected_version_id != case.current_version_id:
            raise SafeError(409, "version_changed", "Refresh Practice before starting.")
        published = session.get_one(Published, case.current_version_id)
        draft = load_draft(session, case.id, published.draft_revision)
        return pin(case.id, published.draft_revision, draft, published)


@router.get("/internal/v1/cases/{case_id}/publications/{version_id}/objectives", dependencies=[Depends(service_auth)])
def published_objectives(case_id: UUID, version_id: UUID) -> Objectives:
    with transaction() as session:
        published = session.scalar(select(Published).where(Published.case_id == case_id, Published.id == version_id))
        if published is None:
            raise SafeError(404, "not_found", "Resource not found.")
        draft = load_draft(session, case_id, published.draft_revision)
        return Objectives(objectives=[Focus(id=obj.id, public_focus=obj.public_focus) for obj in draft.objectives])
