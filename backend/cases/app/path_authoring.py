"""Scoped character and path revisions. A single path save includes local case edits."""
import os
from uuid import UUID

from avelius_contracts import v2
from avelius_contracts.access import Claims, SafeError, educator, require_path
from avelius_contracts.review_policy import REVIEW_POLICY_VERSION, allowed_review_models
from fastapi import APIRouter, Depends, Response
from pydantic import TypeAdapter
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert

from .db import transaction
from .models import CharacterHead, CharacterRevision, PathHead, PathPublication, PathRevision

router = APIRouter()
lesson_layout_schema = TypeAdapter(list[v2.PublishedLesson])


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


def allowed_character(claims, head):
    if head is None or (head.id not in claims.character_ids and head.owner_sub != claims.sub):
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
    if not claims.path_ids and payload.id not in claims.character_ids:
        raise missing()
    if payload.revision != 1:
        raise issue("/revision", "Start at revision one.")
    with transaction() as session:
        if not create_character(session, payload, claims.sub):
            allowed_character(claims, session.get(CharacterHead, payload.id))
            if character(session, payload.id, 1) != payload:
                raise SafeError(409, "already_exists", "Open the existing character.")
            response.status_code = 200
        return payload


@router.get("/v2/studio/characters")
def list_characters(claims: Claims = Depends(educator)) -> list[v2.Character]:
    with transaction() as session:
        query = select(CharacterHead).where(or_(CharacterHead.id.in_(claims.character_ids),
                                                     CharacterHead.owner_sub == claims.sub)).order_by(CharacterHead.id)
        return [character(session, h.id, h.revision) for h in session.scalars(query)]


@router.get("/v2/studio/characters/{character_id}")
def get_character(character_id: UUID, claims: Claims = Depends(educator)) -> v2.Character:
    with transaction() as session:
        head = session.get(CharacterHead, character_id)
        allowed_character(claims, head)
        return character(session, head.id, head.revision)


@router.put("/v2/studio/characters/{character_id}")
def edit_character(character_id: UUID, payload: v2.Character, claims: Claims = Depends(educator)) -> v2.Character:
    if character_id != payload.id:
        raise issue("/id", "Use the selected character ID.")
    with transaction() as session:
        head = session.get(CharacterHead, character_id, with_for_update=True)
        allowed_character(claims, head)
        if payload.revision != head.revision:
            raise stale("/revision", head.revision)
        head.revision += 1
        updated = payload.model_copy(update={"revision": head.revision})
        session.add(CharacterRevision(character_id=head.id, revision=head.revision,
                                      document=updated.model_dump(mode="json")))
        return updated


@router.get("/v2/studio/paths/{path_id}/draft")
def get_draft(path_id: UUID, claims: Claims = Depends(educator)) -> v2.DraftView:
    require_path(claims, path_id)
    with transaction() as session:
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
    require_path(claims, path_id)
    validate_draft(payload.draft)
    with transaction() as session:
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
        previous_steps = {step.id: step for step in previous.steps} if previous else {}
        for i, step in enumerate(payload.draft.steps):
            # Older Studio clients omit the field on save. Explicit null restores the default.
            if step.id in previous_steps and "review_model" not in step.model_fields_set:
                step.review_model = previous_steps[step.id].review_model
            if step.character_id:
                h = session.get(CharacterHead, step.character_id)
                allowed_character(claims, h)
                if h.revision != step.character_revision:
                    raise stale(f"/draft/steps/{i}/character_revision", h.revision)
        advance_case_revisions(payload.draft, previous)
        # Preserve the revision format for the preceding release and older learner clients.
        layout = None
        descriptions = None
        if payload.draft.lessons is None:
            apply_lesson_layout(payload.draft, legacy_lesson_layout(
                (step.id, step.clinical_area) for step in payload.draft.steps))
        else:
            prior_descriptions = {lesson.id: lesson.description for lesson in previous.lessons} if previous else {}
            for lesson in payload.draft.lessons:
                if "description" not in lesson.model_fields_set:
                    lesson.description = prior_descriptions.get(lesson.id)
            descriptions = {str(lesson.id): lesson.description for lesson in payload.draft.lessons
                            if lesson.description is not None}
            positions = {lesson.id: i for i, lesson in enumerate(payload.draft.lessons)}
            payload.draft.steps.sort(key=lambda step: positions[step.lesson_id])
            for step in payload.draft.steps:
                step.clinical_area = payload.draft.lessons[positions[step.lesson_id]].title
            layout = lesson_layout_schema.dump_python(
                published_lessons(payload.draft), mode="json", exclude={"__all__": {"description"}})
        document = payload.draft.model_dump(
            mode="json", exclude={"lessons": True, "steps": {"__all__": {"review_model", "lesson_id"}}})
        overrides = {str(step.id): step.review_model for step in payload.draft.steps if step.review_model}
        session.add(PathRevision(path_id=path_id, revision=head.revision,
                                 document=document, review_model_overrides=overrides or None,
                                 lesson_layout=layout, lesson_descriptions=descriptions or None, saved_by=claims.sub))
        return draft_view(session, head, payload.draft)


@router.get("/v2/studio/paths")
def catalogue(claims: Claims = Depends(educator)) -> v2.Catalogue:
    from .path_publications import readiness

    with transaction() as session:
        query = select(PathHead).where(PathHead.id.in_(claims.path_ids)).order_by(PathHead.id)
        rows = []
        for head in session.scalars(query):
            draft = path_document(session, head)
            published = session.get(PathPublication, head.current_publication_id) if head.current_publication_id else None
            practice = sum(step.mode == "practice" for step in draft.steps)
            current = published and published.draft_revision == head.revision and not readiness(session, draft)
            rows.append(v2.PathRow(path_id=head.id, title=draft.title, description=draft.description,
                                   practice_count=practice, exam_count=len(draft.steps) - practice,
                                   status="published" if current else "draft"))
        return v2.Catalogue(educator_id=claims.sub, display_name=claims.sub,
                            current_path_id=rows[0].path_id if len(rows) == 1 else None, paths=rows,
                            available_path_ids=sorted(set(claims.path_ids) - {row.path_id for row in rows}))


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
