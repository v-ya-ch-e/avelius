from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from avelius_contracts.models import Draft
from sqlalchemy import delete, event, func, select, update
from sqlalchemy.exc import IntegrityError

from app.assets import MEDIA, PORTRAITS, VOICES
from app.case_validation import structural_checks
from app.db import transaction
from app.models import Case, DraftRevision, Published
from app.seed import mara_draft, seed


@pytest.fixture
def case_id():
    key = uuid4()
    with transaction() as session:
        assert seed(session, key)
    return key


def test_migrate_and_seed_twice():
    key = uuid4()
    for first in (True, False):
        command.upgrade(Config("alembic.ini"), "head")
        with transaction() as session:
            assert seed(session, key) is first
    with transaction() as session:
        assert session.get(Case, key).draft_revision == 1
        assert session.scalar(select(func.count()).where(DraftRevision.case_id == key)) == 1
        saved = Draft.model_validate(session.get(DraftRevision, (key, 1)).draft)
    assert (saved.patient.name, saved.patient.age_years) == ("Mara Weber", 46)
    assert {p.key for p in saved.presets} == {"reserved", "talkative"}
    unknown = next(f for f in saved.facts if f.knowledge == "not_known")
    assert all(word in unknown.uncertainty_note for word in ("brand", "strength"))
    assert "can't remember" in unknown.patient_wording
    assert len(saved.objectives) == 3
    by_fact = {f.id: f.patient_wording for f in saved.facts}
    saved.facts.reverse()
    saved.rules.reverse()
    assert structural_checks(Draft.model_validate_json(saved.model_dump_json())) == []
    assert {f.id: f.patient_wording for f in saved.facts} == by_fact
    for preset in saved.presets:
        voice = VOICES[preset.voice_key]
        assert voice["language"] == "en"
        assert (MEDIA / voice["sample_url"].split("/")[-1]).is_file()
    assert (MEDIA / PORTRAITS[saved.patient.portrait_key]["url"].split("/")[-1]).is_file()


def test_deferred_head_and_same_case(case_id):
    other = uuid4()
    with transaction() as session:
        seed(session, other)
        pub = Published(case_id=other, version_number=1, draft_revision=1, published_by="test")
        session.add(pub)
        session.flush()
        publication = pub.id
    with pytest.raises(IntegrityError), transaction() as session:
        session.get(Case, case_id).current_version_id = publication
    with pytest.raises(IntegrityError), transaction() as session:
        session.get(Case, case_id).draft_revision = 7
    with transaction() as session:
        assert session.get(Case, case_id).current_version_id is None


def test_head_and_revision_roll_back_together():
    key = uuid4()
    def fail(*_):
        raise RuntimeError("injected insert failure")
    event.listen(DraftRevision, "before_insert", fail)
    try:
        with pytest.raises(RuntimeError, match="injected"), transaction() as session:
            seed(session, key)
    finally:
        event.remove(DraftRevision, "before_insert", fail)
    with transaction() as session:
        assert session.get(Case, key) is None
        assert session.get(DraftRevision, (key, 1)) is None


def test_revisions_and_publications_append_only(case_id):
    draft = mara_draft().model_dump(mode="json")
    with transaction() as session:
        session.add(DraftRevision(case_id=case_id, revision=2, draft=draft, saved_by="test"))
        session.add(Published(case_id=case_id, version_number=1, draft_revision=1, published_by="test"))
    invalid = [
        DraftRevision(case_id=case_id, revision=1, draft=draft, saved_by="test"),
        Published(case_id=case_id, version_number=1, draft_revision=2, published_by="test"),
        Published(case_id=case_id, version_number=2, draft_revision=1, published_by="test"),
        Published(case_id=case_id, version_number=2, draft_revision=9, published_by="test"),
    ]
    for item in invalid:
        with pytest.raises(IntegrityError), transaction() as session:
            session.add(item)
    for stmt in (update(DraftRevision).values(saved_by="changed"), delete(DraftRevision),
                 update(Published).values(published_by="changed"), delete(Published)):
        with pytest.raises(IntegrityError), transaction() as session:
            session.execute(stmt.where(stmt.table.c.case_id == case_id))


def test_invalid_authored_reference():
    draft = mara_draft()
    draft.presets[0].opening_fact_ids.append(uuid4())
    assert [e.path for e in structural_checks(draft)] == ["/draft/presets/0/opening_fact_ids/1"]
