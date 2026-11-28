from pydantic import TypeAdapter, ValidationError
import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.db import SCHEMA, check_database, engine
from avelius_contracts import models as m
from avelius_contracts import v2
from avelius_contracts.examples import example, example_v2


@pytest.mark.parametrize(("name", "model"), [
    ("draft", m.Draft), ("preview_bundle", m.Bundle), ("bundle", m.Bundle),
    ("brief", m.Brief), ("publication", m.Publication), ("attempt", m.Attempt),
    ("join_webrtc", m.Join), ("join_websocket", m.Join), ("client_event", m.ClientEvent),
    ("turn", m.Turn), ("disclosure_event", m.DisclosureEvent), ("review", m.Review),
    ("stats", m.Stats), ("resolve_preview", m.Resolve), ("resolve_published", m.Resolve),
    ("objectives", m.Objectives), ("error", m.ErrorEnvelope),
])
def test_contract_example(name, model):
    adapter = TypeAdapter(model)
    original = example(name)
    decoded = adapter.validate_python(original)
    assert adapter.dump_python(decoded, mode="json", exclude_unset=True) == original


@pytest.mark.parametrize(("model", "payload"), [(m.Attempt, example("attempt")), (v2.Attempt, example_v2("attempt"))])
def test_attempt_timestamps_are_utc(model, payload):
    attempt = model.model_validate(payload | {
        "created_at": "2026-11-28T13:00:00+01:00",
        "started_at": "2026-11-28T13:01:00+01:00",
        "ended_at": "2026-11-28T13:02:00+01:00",
    }).model_dump(mode="json")
    assert tuple(attempt[key] for key in ("created_at", "started_at", "ended_at")) == (
        "2026-11-28T12:00:00Z", "2026-11-28T12:01:00Z", "2026-11-28T12:02:00Z"
    )


def test_pin_and_transport_discriminators():
    assert m.Bundle.model_validate(example("preview_bundle")).version_id is None
    assert m.Bundle.model_validate(example("bundle")).version_id
    with pytest.raises(ValidationError):
        m.Bundle.model_validate(dict(example("bundle"), version_id=None))
    with pytest.raises(ValidationError):
        TypeAdapter(m.Join).validate_python(dict(example("join_webrtc"), transport="websocket"))
    with pytest.raises(ValidationError):
        m.Resolve.model_validate({"draft_revision": 1, **example("resolve_published")})


def test_owned_database_and_isolation():
    check_database()
    other = "encounters" if SCHEMA == "cases" else "cases"
    for statement in [f"SELECT * FROM {other}.alembic_version",
                      f"UPDATE {other}.alembic_version SET version_num='x'"]:
        with engine.begin() as connection, pytest.raises(ProgrammingError) as exc:
            connection.execute(text(statement))
        assert exc.value.orig.sqlstate == "42501"
