"""Scoped character and path revisions. A single path save includes local case edits."""
import os
from hashlib import sha256
from typing import Annotated
from uuid import UUID, uuid4

from avelius_contracts import v2
from avelius_contracts.access import Claims, SafeError
from avelius_contracts.accounts import CreateCourse
from avelius_contracts.review_policy import REVIEW_POLICY_VERSION, allowed_review_models
from fastapi import APIRouter, Depends, Header, Response
from pydantic import TypeAdapter
from sqlalchemy import or_, select, text
from sqlalchemy.dialects.postgresql import insert

from .account_auth import educator
from .course_access import account_path_ids, character_ids, path_access
from .db import transaction
from .models import CharacterHead, CharacterRevision, PathHead, PathPublication, PathRevision

router = APIRouter()
lesson_layout_schema = TypeAdapter(list[v2.PublishedLesson])
OperationKey = Annotated[UUID, Header(alias="Idempotency-Key")]
EXAM_TASK = "Begin a conversation with the assigned patient."


def default_review_policy():
    return os.getenv("AVELIUS_REVIEWER_POLICY_VERSION", REVIEW_POLICY_VERSION)


def missing():
    return SafeError(404, "not_found", "Resource not found.")


def issue(path, message):
    return SafeError(422, "invalid_fields", "Check the submitted fields.",
                     fields=[{"path": path, "code": "invalid", "message": message}])


def stale(path, current):
    return SafeError(409, "stale_revision", "Refresh the saved revision.", current_revision=current,
                     fields=[{"path": path, "code": "stale", "message": "Reload this resource."}])


def assert_unique(records, path):
    ids = [row.id for row in records]
    if len(set(ids)) != len(ids):
        raise issue(path, "Use unique IDs.")


def validate_draft(document):
    assert_unique(document.steps, "/draft/steps")
    assert_unique(document.cases, "/draft/cases")
    if document.lessons is None:
        if any(step.lesson_id is not None for step in document.steps):
            raise issue("/draft/lessons", "Include the course lessons when assigning steps.")
    else:
        assert_unique(document.lessons, "/draft/lessons")
        lessons = {lesson.id for lesson in document.lessons}
        for idx, step in enumerate(document.steps):
            if step.lesson_id not in lessons:
                raise issue(f"/draft/steps/{idx}/lesson_id", "Choose a lesson in this course.")
    cases = {case.id: case for case in document.cases}
    models = allowed_review_models()
    for idx, case in enumerate(document.cases):
        assert_unique(case.facts, f"/draft/cases/{idx}/facts")
        assert_unique(case.reactions, f"/draft/cases/{idx}/reactions")
    for idx, step in enumerate(document.steps):
        path = f"/draft/steps/{idx}"
        assert_unique(step.objectives, path + "/objectives")
        if step.review_model is not None and step.review_model not in models:
            raise issue(path + "/review_model", "Select an approved review model.")
        if (step.character_id is None) != (step.character_revision is None):
            raise issue(path + "/character_revision", "Select an exact character revision.")
        if step.case_id is not None and step.case_id not in cases:
            raise issue(path + "/case_id", "Select a case in this course.")
        case = cases.get(step.case_id)
        facts = {f.id for f in case.facts} if case else set()
        reactions = {r.id for r in case.reactions} if case else set()
        for num, objective in enumerate(step.objectives):
            if not set(objective.fact_ids) <= facts or not set(objective.reaction_ids) <= reactions:
                raise issue(f"{path}/objectives/{num}", "Select references from the assigned case.")


def path_head(session, path_id, lock=False):
    row = session.get(PathHead, path_id, with_for_update=lock)
    if row is None:
        raise missing()
    return row


def read_draft(saved):
    draft = v2.PathDraft.model_validate(saved.document)
    layout = (legacy_lesson_layout((step.id, step.clinical_area) for step in draft.steps)
              if saved.lesson_layout is None else read_lesson_layout(saved.lesson_layout, saved.lesson_descriptions))
    apply_lesson_layout(draft, layout)
    if saved.review_model_overrides:
        for step in draft.steps:
            step.review_model = saved.review_model_overrides.get(str(step.id))
    return draft


def apply_lesson_layout(draft, layout):
    draft.lessons = [v2.Lesson(id=lesson.id, title=lesson.title, description=lesson.description) for lesson in layout]
    memberships = {step_id: lesson.id for lesson in layout for step_id in lesson.step_ids}
    for step in draft.steps:
        step.lesson_id = memberships[step.id]


def read_lesson_layout(layout, descriptions):
    lessons = lesson_layout_schema.validate_python(layout)
    if descriptions:
        for lesson in lessons:
            lesson.description = descriptions.get(str(lesson.id))
    return lessons


def legacy_lesson_layout(steps):
    lessons = []
    for step_id, area in steps:
        if not lessons or lessons[-1].title != area:
            lessons.append(v2.PublishedLesson(id=step_id, title=area, step_ids=[]))
        lessons[-1].step_ids.append(step_id)
    return lessons


def published_lessons(draft):
    steps = {lesson.id: [] for lesson in draft.lessons}
    for step in draft.steps:
        steps[step.lesson_id].append(step.id)
    return [v2.PublishedLesson(id=lesson.id, title=lesson.title, description=lesson.description, step_ids=steps[lesson.id])
            for lesson in draft.lessons]


def path_document(session, head):
    return read_draft(session.get_one(PathRevision, (head.id, head.revision)))


def draft_view(session, head, draft):
    from .path_publications import readiness

    return v2.DraftView(path_id=head.id, draft_revision=head.revision,
                        current_publication_id=head.current_publication_id, draft=draft, checks=readiness(session, draft))


def character(session, key, revision):
    record = session.get(CharacterRevision, (key, revision))
    if record is None:
        raise missing()
    return v2.Character.model_validate(record.document)


def allowed_character(session, claims, head):
    if head is None or (head.owner_sub != claims.sub and head.id not in character_ids(session, claims)):
        raise missing()
    return head


def create_character(session, document, owner_sub=None):
    inserted = session.scalar(insert(CharacterHead).values(id=document.id, revision=1, owner_sub=owner_sub)
                              .on_conflict_do_nothing().returning(CharacterHead.id))
    if inserted is not None:
        session.add(CharacterRevision(character_id=document.id, revision=1,
                                      document=document.model_dump(mode="json")))
    return inserted is not None


@router.post("/v2/studio/characters", status_code=201)
def add_character(payload: v2.Character, response: Response, claims: Claims = Depends(educator)) -> v2.Character:
    if claims.account_id is None and not claims.path_ids and payload.id not in claims.character_ids:
        raise missing()
    if payload.revision != 1:
        raise issue("/revision", "Start at revision one.")
    with transaction() as session:
        if not create_character(session, payload, claims.sub):
            allowed_character(session, claims, session.get(CharacterHead, payload.id))
            if character(session, payload.id, 1) != payload:
                raise SafeError(409, "already_exists", "Open the existing character.")
            response.status_code = 200
        return payload


@router.get("/v2/studio/characters")
def list_characters(claims: Claims = Depends(educator)) -> list[v2.Character]:
    with transaction() as session:
        query = select(CharacterHead).where(or_(CharacterHead.id.in_(character_ids(session, claims)),
                                               CharacterHead.owner_sub == claims.sub)).order_by(CharacterHead.id)
        return [character(session, h.id, h.revision) for h in session.scalars(query)]


@router.get("/v2/studio/characters/{character_id}")
def get_character(character_id: UUID, claims: Claims = Depends(educator)) -> v2.Character:
    with transaction() as session:
        head = session.get(CharacterHead, character_id)
        allowed_character(session, claims, head)
        return character(session, head.id, head.revision)


@router.put("/v2/studio/characters/{character_id}")
def edit_character(character_id: UUID, payload: v2.Character, claims: Claims = Depends(educator)) -> v2.Character:
    if character_id != payload.id:
        raise issue("/id", "Use the selected character ID.")
    with transaction() as session:
        head = session.get(CharacterHead, character_id, with_for_update=True)
        allowed_character(session, claims, head)
        if payload.revision != head.revision:
            raise stale("/revision", head.revision)
        head.revision += 1
        updated = payload.model_copy(update={"revision": head.revision})
        session.add(CharacterRevision(character_id=head.id, revision=head.revision,
                                      document=updated.model_dump(mode="json")))
        return updated


@router.get("/v2/studio/paths/{path_id}/draft")
def get_draft(path_id: UUID, claims: Claims = Depends(educator)) -> v2.DraftView:
    with transaction() as session:
        path_access(session, claims, path_id)
        head = path_head(session, path_id)
        return draft_view(session, head, path_document(session, head))


def advance_case_revisions(draft, previous):
    prior = {case.id: case for case in previous.cases} if previous else {}
    for i, case in enumerate(draft.cases):
        old = prior.get(case.id)
        expected = old.revision if old else 1
        if case.revision != expected:
            raise stale(f"/draft/cases/{i}/revision", expected)
        if old and old != case:
            case.revision += 1


@router.put("/v2/studio/paths/{path_id}/draft")
def save_draft(path_id: UUID, payload: v2.SaveDraft, claims: Claims = Depends(educator)) -> v2.DraftView:
    with transaction() as session:
        path_access(session, claims, path_id)
        validate_draft(payload.draft)
        if payload.base_revision == 0:
            created = session.scalar(insert(PathHead).values(id=path_id, revision=1)
                                     .on_conflict_do_nothing().returning(PathHead.id))
            head = path_head(session, path_id, lock=True)
            if not created:
                raise stale("/base_revision", head.revision)
            previous = None
        else:
            head = path_head(session, path_id, lock=True)
            if payload.base_revision != head.revision:
                raise stale("/base_revision", head.revision)
            prior = session.get_one(PathRevision, (head.id, head.revision))
            if prior.lesson_layout is not None and payload.draft.lessons is None:
                raise issue("/draft/lessons", "Reload Case Studio to edit this course's lessons.")
            previous = read_draft(prior)
            head.revision += 1
        return persist_draft(session, claims, head, payload.draft, previous)


def persist_draft(session, claims, head, draft, previous=None):
    previous_steps = {step.id: step for step in previous.steps} if previous else {}
    for i, step in enumerate(draft.steps):
        # Older Studio clients omit the field on save. Explicit null restores the default.
        if step.id in previous_steps and "review_model" not in step.model_fields_set:
            step.review_model = previous_steps[step.id].review_model
        if step.character_id:
            character_head = session.get(CharacterHead, step.character_id)
            allowed_character(session, claims, character_head)
            if character_head.revision != step.character_revision:
                raise stale(f"/draft/steps/{i}/character_revision", character_head.revision)
    advance_case_revisions(draft, previous)
    # Preserve the revision format for the preceding release and older learner clients.
    layout = None
    descriptions = None
    if draft.lessons is None:
        apply_lesson_layout(draft, legacy_lesson_layout((step.id, step.clinical_area) for step in draft.steps))
    else:
        prior_descriptions = {lesson.id: lesson.description for lesson in previous.lessons} if previous else {}
        for lesson in draft.lessons:
            if "description" not in lesson.model_fields_set:
                lesson.description = prior_descriptions.get(lesson.id)
        descriptions = {str(lesson.id): lesson.description for lesson in draft.lessons if lesson.description is not None}
        positions = {lesson.id: i for i, lesson in enumerate(draft.lessons)}
        draft.steps.sort(key=lambda step: positions[step.lesson_id])
        for step in draft.steps:
            step.clinical_area = draft.lessons[positions[step.lesson_id]].title
        layout = lesson_layout_schema.dump_python(
            published_lessons(draft), mode="json", exclude={"__all__": {"description"}})
    document = draft.model_dump(
        mode="json", exclude={"lessons": True, "steps": {"__all__": {"review_model", "lesson_id"}}})
    overrides = {str(step.id): step.review_model for step in draft.steps if step.review_model}
    session.add(PathRevision(path_id=head.id, revision=head.revision,
                             document=document, review_model_overrides=overrides or None,
                             lesson_layout=layout, lesson_descriptions=descriptions or None, saved_by=claims.sub))
    return draft_view(session, head, draft)


@router.post("/v2/studio/paths", status_code=201)
def create_course(payload: CreateCourse, operation_id: OperationKey, response: Response,
                  claims: Claims = Depends(educator)) -> v2.DraftView:
    if claims.account_id is None:
        raise SafeError(403, "forbidden", "An educator account is required to create a course here.")
    fingerprint = sha256(payload.model_dump_json().encode()).digest()
    with transaction() as session:
        session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
                        {"key": f"course-create:{claims.account_id}:{operation_id}"})
        saved = session.execute(text("""
            SELECT path_id, request_fingerprint FROM course_owners WHERE account_id = :account AND create_key = :key
        """), {"account": claims.account_id, "key": operation_id}).one_or_none()
        if saved:
            if saved.request_fingerprint != fingerprint:
                raise SafeError(409, "key_reused", "Use a new key for a new course.")
            head = path_head(session, saved.path_id)
            response.status_code = 200
            return draft_view(session, head, path_document(session, head))
        lesson = v2.Lesson(id=uuid4(), title="General practice")
        exam = v2.Step(id=uuid4(), mode="exam", title="Final patient call", topic="Final patient call",
                       task=EXAM_TASK, estimated_minutes=5, case_id=None, lesson_id=lesson.id, character_id=None,
                       character_revision=None, difficulty_override=None, objectives=[])
        draft = v2.PathDraft(title=payload.title, description=payload.summary, cases=[], steps=[exam], lessons=[lesson])
        validate_draft(draft)
        head = PathHead(id=uuid4(), revision=1)
        session.add(head)
        session.flush()
        session.execute(text("""
            INSERT INTO course_owners (path_id, account_id, create_key, request_fingerprint)
            VALUES (:path, :account, :key, :fingerprint)
        """), {"path": head.id, "account": claims.account_id, "key": operation_id, "fingerprint": fingerprint})
        return persist_draft(session, claims, head, draft)


@router.get("/v2/studio/paths")
def catalogue(claims: Claims = Depends(educator)) -> v2.Catalogue:
    from .path_publications import readiness

    with transaction() as session:
        path_ids = account_path_ids(session, claims)
        query = select(PathHead).where(PathHead.id.in_(path_ids)).order_by(PathHead.id)
        rows = []
        for head in session.scalars(query):
            draft = path_document(session, head)
            published = session.get(PathPublication, head.current_publication_id) if head.current_publication_id else None
            practice = sum(step.mode == "practice" for step in draft.steps)
            current = published and published.draft_revision == head.revision and not readiness(session, draft)
            rows.append(v2.PathRow(path_id=head.id, title=draft.title, description=draft.description,
                                   practice_count=practice, exam_count=len(draft.steps) - practice,
                                   status="published" if current else "draft"))
        display_name = (session.scalar(text("SELECT display_name FROM accounts WHERE id = :account"),
                                       {"account": claims.account_id}) if claims.account_id else claims.sub)
        return v2.Catalogue(educator_id=claims.sub, display_name=display_name,
                            current_path_id=rows[0].path_id if len(rows) == 1 else None, paths=rows,
                            available_path_ids=sorted(set(path_ids) - {row.path_id for row in rows}))


@router.get("/v2/studio/assets")
def available_assets(claims: Claims = Depends(educator)):
    models = allowed_review_models()
    policy, _, default_model = default_review_policy().partition("/")
    return {"voices": [{"key": "maya", "label": "Maya · Warm"}, {"key": "lina", "label": "Lina · Measured"},
                       {"key": "alex", "label": "Alex · Steady"}],
            "portraits": [{"key": "mara-v1", "label": "Mara Weber"}, {"key": "initials", "label": "Initials"}],
            "attitudes": ["open", "curious", "reserved", "concerned", "distracted"],
            "difficulties": ["introductory", "intermediate", "challenging"],
            "review_models": {"default": default_model if policy == REVIEW_POLICY_VERSION and default_model in models
                              else None, "models": models}}
