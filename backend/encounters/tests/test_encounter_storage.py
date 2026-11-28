from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from avelius_contracts.examples import example
from pydantic import ValidationError
from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError

from app.db import transaction
from app.models import Attempt, DisclosureEvent, EventReceipt, Job, Review, Turn
from attempt_helpers import make_attempt, now, owner_records


def test_owner_indexes_and_round_trip(monkeypatch):
    monkeypatch.setenv("CASES_URL", "https://offline.invalid")
    with owner_records() as owner, transaction() as session:
        a = make_attempt(session, owner)
        session.expire_all()
        assert session.get(Attempt, a.id).bundle["selected_preset"]["key"] == "reserved"
        assert session.scalar(text("SELECT current_user")) == "encounters"
        indexes = set(session.scalars(text("SELECT indexname FROM pg_indexes WHERE schemaname='encounters'")))
        assert {"attempts_learner_recency", "attempts_studio", "turns_order", "jobs_due"} <= indexes
        with pytest.raises(ValidationError):
            a.bundle = {"case_id": "bad"}


@pytest.mark.parametrize("changes", [
    {"is_preview": True}, {"bundle": {}}, {"draft_revision": 2}, {"version_id": uuid4()},
    {"owner_sub": "replacement"}, {"phase": "ended"}, {"phase": "active"},
    {"outcome": "interrupted"}, {"transcript_revision": -1}, {"phase": "ended", "ended_at": now(),
     "started_at": now() + timedelta(days=1), "outcome": "ended_by_student"},
])
def test_reject_invalid_attempt_mutation(changes):
    with pytest.raises(IntegrityError), transaction() as session:
        a = make_attempt(session)
        session.execute(update(Attempt).where(Attempt.id == a.id).values(**changes))


def test_duplicate_identity_and_conversation_binding():
    with owner_records() as owner, transaction() as session:
        a = make_attempt(session, owner, provider_conversation_id=str(uuid4()))
        for duplicate in [{"start_key": a.start_key}, {"provider_conversation_id": a.provider_conversation_id}]:
            with pytest.raises(IntegrityError), session.begin_nested():
                make_attempt(session, owner, **duplicate)
        with pytest.raises(IntegrityError), session.begin_nested():
            a.provider_conversation_id = str(uuid4())
            session.flush()


def turn(session, attempt, **changes):
    attrs = dict(attempt_id=attempt.id, speaker="patient", start_ms=0, text="Okay.",
                 finality="final", delivery="played", verified_prefix_chars=5)
    t = Turn(**(attrs | changes))
    session.add(t)
    session.flush()
    return t


def test_disclosure_pinned_facts_and_null_trigger_deduplication():
    with owner_records() as owner, transaction() as session:
        a, b = make_attempt(session, owner), make_attempt(session, owner, preview=True)
        foreign = turn(session, b)
        speaker = turn(session, a, speaker="student")
        valid = dict(attempt_id=a.id, fact_id=UUID(a.bundle["facts"][0]["id"]),
                     state="permitted", at_ms=0)
        session.add(DisclosureEvent(**valid))
        session.flush()
        for change in [{}, {"fact_id": uuid4()}, {"state": "revealed"},
                       {"patient_turn_id": foreign.id}, {"trigger_turn_id": foreign.id},
                       {"patient_turn_id": speaker.id}]:
            with pytest.raises(IntegrityError), session.begin_nested():
                session.add(DisclosureEvent(**(valid | change)))
                session.flush()


def test_negative_offset_and_child_uniqueness():
    with owner_records() as owner, transaction() as session:
        a = make_attempt(session, owner)
        for changes in [{"start_ms": -1}, {"end_ms": -1}, {"played_through_ms": -1},
                        {"verified_prefix_chars": 6}]:
            with pytest.raises(IntegrityError), session.begin_nested():
                turn(session, a, **changes)
        content = example("review")
        cited = turn(session, a)
        for evidence in [*content["summary_evidence"], *content["objectives"][0]["evidence"],
                         content["moments"][0]["excerpt"]]:
            evidence["turn_id"] = str(cited.id)
        content["moments"][0]["turn_ids"] = [str(cited.id)]
        with pytest.raises(IntegrityError), session.begin_nested():
            b = make_attempt(session, owner)
            session.add(Review(attempt_id=b.id, transcript_revision=1, content=content))
            session.flush()
        for model, data in [(EventReceipt, {"source": "test", "event_key": "key"}),
                            (Review, {"transcript_revision": 1, "content": content}),
                            (Job, {"kind": "review", "revision": 1, "run_after": now()})]:
            values = {"attempt_id": a.id, **data}
            session.add(model(**values))
            session.flush()
            with pytest.raises(IntegrityError), session.begin_nested():
                session.add(model(**values))
                session.flush()
