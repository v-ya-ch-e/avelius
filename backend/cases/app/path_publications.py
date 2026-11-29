"""Compile and store public, actor and reviewer projections under a single path lock."""
import base64
import binascii
import os
from typing import Annotated
from uuid import UUID, uuid4

from avelius_contracts import v2
from avelius_contracts.access import Claims, SafeError, service_auth
from avelius_contracts.disclosure_rules import MAX_DISCLOSURE_RULE_BYTES, disclosure_rule_bytes
from avelius_contracts.models import FieldError, Positive, Wire
from avelius_contracts.review_policy import REVIEW_POLICY_VERSION, allowed_review_models
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select

from .account_auth import educator, learner
from .course_access import path_access
from .db import transaction
from .models import CharacterHead, PathPublication, PathRevision
from .path_authoring import (
    EXAM_TASK, allowed_character, character, default_review_policy, legacy_lesson_layout, missing,
    path_document, path_head, published_lessons, read_draft, read_lesson_layout, stale,
)

router = APIRouter()


def actor_facts(case):
    return [v2.ActorFact(**fact.model_dump(include=set(v2.ActorFact.model_fields))) for fact in case.facts]


def publication_checks(draft, characters):
    issues = []

    def invalid(path, message):
        issues.append(FieldError(path=path, code="incomplete_assignment", message=message))

    if [s.mode for s in draft.steps].count("exam") != 1 or not draft.steps or draft.steps[-1].mode != "exam":
        invalid("/draft/steps", "Place exactly one final exam at the end.")
    if not any(step.mode == "practice" for step in draft.steps):
        invalid("/draft/steps", "Add at least one practice step.")
    for idx, lesson in enumerate(published_lessons(draft)):
        if not lesson.step_ids:
            invalid(f"/draft/lessons/{idx}", f"Add a step to “{lesson.title}” or remove the empty lesson.")
    cases = {case.id: case for case in draft.cases}
    models = allowed_review_models()
    for idx, step in enumerate(draft.steps):
        base = f"/draft/steps/{idx}"
        case = cases.get(step.case_id)
        assigned = characters.get(step.character_id)
        if not case:
            invalid(base + "/case_id", "Assign an authored case.")
        if not assigned:
            invalid(base + "/character_id", "Assign a character.")
        if not step.objectives:
            invalid(base + "/objectives", "Add observable communication criteria.")
        if step.review_model is not None and step.review_model not in models:
            invalid(base + "/review_model", "Select an approved review model.")
        if case and assigned and case.required_patient_name:
            if case.required_patient_name.casefold() != assigned.name.casefold():
                invalid(base + "/character_id", "Resolve the case's required patient identity.")
    assigned_cases = {step.case_id for step in draft.steps}
    for idx, case in enumerate(draft.cases):
        if case.id not in assigned_cases:
            continue
        if disclosure_rule_bytes([fact.model_dump(mode="json") for fact in actor_facts(case)]) > MAX_DISCLOSURE_RULE_BYTES:
            invalid(f"/draft/cases/{idx}/facts", "Shorten the patient facts and disclosure rules before publishing.")
        for j, fact in enumerate(case.facts):
            if fact.disclosure != "opening" and not fact.approaches:
                invalid(f"/draft/cases/{idx}/facts/{j}/approaches", "Describe an appropriate approach.")
    return issues


def assignments(session, draft, *, lock=False, claims=None):
    ids = {s.character_id for s in draft.steps if s.character_id}
    query = select(CharacterHead).where(CharacterHead.id.in_(ids)).order_by(CharacterHead.id)
    heads = {h.id: h for h in session.scalars(query.with_for_update() if lock else query)}
    characters = {}
    changed = []
    for idx, step in enumerate(draft.steps):
        head = heads.get(step.character_id)
        if head:
            if claims:
                allowed_character(session, claims, head)
            if step.character_revision != head.revision:
                changed.append((f"/draft/steps/{idx}/character_revision", head.revision))
            characters[head.id] = character(session, head.id, head.revision)
    return characters, changed


def readiness(session, draft):
    characters, changed = assignments(session, draft)
    return [FieldError(path=path, code="stale", message="Review the latest character revision.")
            for path, _ in changed] + publication_checks(draft, characters)


def compile_step(path_id, publication_id, revision, step, case, assigned):
    identity = dict(path_id=path_id, step_id=step.id, publication_id=publication_id, title=step.title, topic=step.topic,
                    clinical_area=step.clinical_area,
                    patient_name=assigned.name, portrait_key=assigned.portrait_key,
                    estimated_minutes=step.estimated_minutes)
    if step.mode == "practice":
        brief = v2.PracticeBrief(**identity, mode="practice", task=step.task, situation=case.public_situation,
                                 objectives=[o.public_focus for o in step.objectives])
    else:
        brief = v2.ExamBrief(**identity, mode="exam", task=EXAM_TASK)
    actor = v2.ActorCard(name=assigned.name, voice=v2.VOICE_CATALOGUE[assigned.voice_key], attitude=assigned.attitude,
                         delivery=assigned.delivery, difficulty=step.difficulty_override or assigned.default_difficulty,
                         opening=case.opening, situation=case.situation, facts=actor_facts(case), reactions=case.reactions,
                         missing_detail_reply=case.missing_detail_reply)
    assessment = v2.Assessment(objectives=step.objectives, case_context=[
        *(f.clinician_truth for f in case.facts), *(r.trigger + " " + r.response for r in case.reactions)
    ])
    return v2.Bundle(schema_version=2, path_id=path_id, publication_id=publication_id, step_id=step.id,
                     draft_revision=revision, case_id=case.id, case_revision=case.revision,
                     character_id=assigned.id, character_revision=assigned.revision, brief=brief, actor=actor,
                     assessment=assessment, provider_config_version=os.getenv("AVELIUS_PROVIDER_CONFIG_VERSION", "realtime-en-v1"),
                     reviewer_policy_version=(f"{REVIEW_POLICY_VERSION}/{step.review_model}"
                                              if step.review_model else default_review_policy()))


class Snapshot(Wire):
    public: v2.PublicPath
    assignments: dict[UUID, v2.Bundle]


def compile_path(session, head, revision, publication_id=None, claims=None):
    if head.revision != revision:
        raise stale("/draft_revision", head.revision)
    draft = path_document(session, head)
    characters, changed = assignments(session, draft, lock=True, claims=claims)
    if changed:
        raise stale(*changed[0])
    issues = publication_checks(draft, characters)
    if issues:
        raise SafeError(422, "invalid_draft", "Complete the saved draft before continuing.", fields=issues)
    cases = {case.id: case for case in draft.cases}
    bundles = [compile_step(head.id, publication_id, revision, step, cases[step.case_id],
                            characters[step.character_id]) for step in draft.steps]
    path = v2.PublicPath(path_id=head.id, publication_id=publication_id, title=draft.title,
                         steps=[b.brief for b in bundles])
    return Snapshot(public=path, assignments={b.step_id: b for b in bundles})


def metadata(row):
    return v2.Publication(path_id=row.path_id, publication_id=row.id, draft_revision=row.draft_revision,
                          version_number=row.version_number, published_at=row.published_at)


def published(session, path_id, publication_id):
    row = session.scalar(select(PathPublication).where(PathPublication.id == publication_id,
                                                      PathPublication.path_id == path_id))
    if row is None:
        raise missing()
    return row


def current(session, head, expected):
    if expected is not None and expected != head.current_publication_id:
        raise SafeError(409, "publication_changed", "Refresh the published course.")
    if not head.current_publication_id:
        raise missing()
    return published(session, head.id, head.current_publication_id)


def learner_identity(path):
    # Read-time projection also conceals exams in publications saved before this change.
    for index, step in enumerate(path.steps):
        if step.mode == "exam":
            path.steps[index] = step.model_copy(update=dict(
                patient_name=v2.UNKNOWN_PATIENT, portrait_key="neutral", title="Final patient call", topic="Exam"))
    return path


def learner_path(session, row):
    path = v2.PublicPath.model_validate(row.snapshot["public"])
    if any(step.topic is None or step.clinical_area is None for step in path.steps):
        draft = read_draft(session.get_one(PathRevision, (row.path_id, row.draft_revision)))
        authored = {step.id: step for step in draft.steps}
        for step in path.steps:
            source = authored[step.step_id]
            step.topic = step.topic or source.topic
            step.clinical_area = step.clinical_area or source.clinical_area
    return learner_identity(path)


def course_projection(path, lessons):
    return v2.CourseProjection(**path.model_dump(), lessons=lessons)


def bundle_from(snapshot, step_id):
    bundle = snapshot.assignments.get(step_id)
    if bundle is None:
        raise missing()
    return bundle


@router.post("/v2/studio/paths/{path_id}/publications", status_code=201)
def publish(path_id: UUID, payload: v2.Publish, response: Response, claims: Claims = Depends(educator)) -> v2.Publication:
    with transaction() as session:
        path_access(session, claims, path_id)
        head = path_head(session, path_id, lock=True)
        existing = session.scalar(select(PathPublication).where(PathPublication.path_id == path_id,
                                                                PathPublication.draft_revision == payload.draft_revision))
        if existing:
            response.status_code = 200
            return metadata(existing)
        key = uuid4()
        snapshot = compile_path(session, head, payload.draft_revision, key, claims)
        number = 1 + (published(session, head.id, head.current_publication_id).version_number
                      if head.current_publication_id else 0)
        row = PathPublication(id=key, path_id=path_id, draft_revision=payload.draft_revision, version_number=number,
                              published_by=claims.sub, snapshot=snapshot.model_dump(mode="json"))
        session.add(row)
        session.flush()
        head.current_publication_id = row.id
        return metadata(row)


def cursor_for(path_id, number):
    return base64.urlsafe_b64encode(f"{path_id}:{number}".encode("ascii")).decode("ascii")


def before_number(path_id, cursor):
    try:
        raw = base64.b64decode(cursor, altchars=b"-_", validate=True).decode("ascii")
        scope, number = raw.split(":")
        value = int(number)
        if scope != str(path_id) or not 0 < value < 2**31:
            raise ValueError
        return value
    except (ValueError, UnicodeError, binascii.Error):
        raise SafeError(422, "invalid_fields", "Invalid publication cursor.",
                        fields=[{"path": "/cursor", "code": "invalid", "message": "Reload publication history."}]) from None


class History(Wire):
    items: list[v2.Publication]
    next_cursor: str | None


@router.get("/v2/studio/paths/{path_id}/publications")
def history(path_id: UUID, draft_revision: Annotated[int | None, Query(ge=1)] = None, cursor: str | None = Query(None, max_length=128),
            limit: int = Query(25, ge=1, le=100), claims: Claims = Depends(educator)) -> History:
    with transaction() as session:
        path_access(session, claims, path_id)
        path_head(session, path_id)
        query = select(PathPublication).where(PathPublication.path_id == path_id)
        if cursor:
            query = query.where(PathPublication.version_number < before_number(path_id, cursor))
        if draft_revision is not None:
            query = query.where(PathPublication.draft_revision == draft_revision)
        rows = session.scalars(query.order_by(PathPublication.version_number.desc()).limit(limit + 1)).all()
        return History(items=[metadata(row) for row in rows[:limit]],
                       next_cursor=cursor_for(path_id, rows[limit-1].version_number) if len(rows) > limit else None)


class AssignmentReview(Wire):
    draft_revision: Positive
    brief: v2.Brief
    actor: v2.ActorCard


@router.get("/v2/studio/paths/{path_id}/steps/{step_id}/assignment")
def review_assignment(path_id: UUID, step_id: UUID, draft_revision: Annotated[int, Query(ge=1)],
                      claims: Claims = Depends(educator)) -> AssignmentReview:
    with transaction() as session:
        path_access(session, claims, path_id)
        head = path_head(session, path_id, lock=True)
        snapshot = compile_path(session, head, draft_revision, claims=claims)
        pin = bundle_from(snapshot, step_id)
        return AssignmentReview(draft_revision=draft_revision, brief=pin.brief, actor=pin.actor)


@router.get("/v2/paths/{path_id}")
def learn(path_id: UUID, publication_id: UUID | None = None, claims: Claims = Depends(learner)) -> v2.CourseProjection:
    with transaction() as session:
        path_access(session, claims, path_id)
        row = current(session, path_head(session, path_id), publication_id)
        path = learner_path(session, row)
        layout, descriptions = session.execute(select(PathRevision.lesson_layout, PathRevision.lesson_descriptions).where(
            PathRevision.path_id == row.path_id, PathRevision.revision == row.draft_revision)).one()
        lessons = (legacy_lesson_layout((step.step_id, step.clinical_area) for step in path.steps)
                   if layout is None else read_lesson_layout(layout, descriptions))
        return course_projection(path, lessons)


@router.post("/internal/v2/paths/{path_id}/steps/{step_id}/resolve", dependencies=[Depends(service_auth)])
def resolve(path_id: UUID, step_id: UUID, payload: v2.Resolve) -> v2.Bundle:
    with transaction() as session:
        head = path_head(session, path_id, lock=True)
        row = current(session, head, payload.expected_publication_id)
        return bundle_from(Snapshot.model_validate(row.snapshot), step_id)


@router.get("/internal/v2/paths/{path_id}/publications/{publication_id}", dependencies=[Depends(service_auth)])
def private_metadata(path_id: UUID, publication_id: UUID) -> v2.PublicPath:
    with transaction() as session:
        return learner_path(session, published(session, path_id, publication_id))


@router.get("/internal/v2/paths/{path_id}/publications/{publication_id}/steps/{step_id}/objectives",
            dependencies=[Depends(service_auth)])
def private_objectives(path_id: UUID, publication_id: UUID, step_id: UUID) -> v2.Assessment:
    with transaction() as session:
        row = published(session, path_id, publication_id)
        return bundle_from(Snapshot.model_validate(row.snapshot), step_id).assessment
