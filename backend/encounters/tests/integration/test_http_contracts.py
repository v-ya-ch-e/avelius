"""Q1 exercises the shipped public/private contracts over HTTP and separate DB logins."""
import json
import re
import time
from uuid import uuid4

import jwt
import psycopg
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from pydantic import TypeAdapter
import pytest

from avelius_contracts import models as m
from avelius_contracts.examples import example
from .harness import ADAPTER, BACKEND, CASE_ID, FOREIGN_CASE, SERVICE, WEBHOOK, final, token

CASES = {
    ("GET", "/v1/practice"), ("GET", "/v1/studio/case"), ("GET", "/v1/studio/assets"),
    ("PUT", "/v1/studio/cases/{}/draft"), ("GET", "/v1/studio/cases/{}/publications"),
    ("POST", "/v1/studio/cases/{}/publications"), ("POST", "/internal/v1/cases/{}/resolve"),
    ("GET", "/internal/v1/cases/{}/publications/{}/objectives"),
}
ENCOUNTERS = {
    ("GET", "/v1/attempts/latest"), ("POST", "/v1/attempts"),
    ("POST", "/v1/studio/cases/{}/previews"), ("GET", "/v1/attempts/{}"),
    ("POST", "/v1/attempts/{}/join"), ("POST", "/v1/attempts/{}/events"),
    ("POST", "/v1/attempts/{}/end"), ("GET", "/v1/attempts/{}/transcript"),
    ("POST", "/v1/attempts/{}/review/retry"), ("GET", "/v1/studio/cases/{}/attempts"),
    ("GET", "/v1/studio/cases/{}/stats"), ("GET", "/v1/studio/previews/{}/disclosures"),
    ("POST", "/internal/v1/voice/turn"), ("POST", "/internal/v1/voice/chat/completions"),
    ("POST", "/webhooks/elevenlabs"),
}


CASES.update({
    ("GET", "/v2/studio/paths"), ("GET", "/v2/studio/assets"),
    ("GET", "/v2/studio/characters"), ("POST", "/v2/studio/characters"),
    ("GET", "/v2/studio/characters/{}"), ("PUT", "/v2/studio/characters/{}"),
    ("GET", "/v2/studio/paths/{}/draft"), ("PUT", "/v2/studio/paths/{}/draft"),
    ("GET", "/v2/studio/paths/{}/preview"), ("GET", "/v2/studio/paths/{}/steps/{}/assignment"),
    ("GET", "/v2/studio/paths/{}/publications"), ("POST", "/v2/studio/paths/{}/publications"),
    ("GET", "/v2/studio/paths/{}/publications/{}"), ("GET", "/v2/paths/{}"),
    ("GET", "/v2/paths/{}/steps/{}/brief"), ("POST", "/internal/v2/paths/{}/steps/{}/resolve"),
    ("GET", "/internal/v2/paths/{}/publications/{}"),
    ("GET", "/internal/v2/paths/{}/publications/{}/steps/{}/objectives"),
})
ENCOUNTERS.update({
    ("POST", "/v2/attempts"), ("POST", "/v2/studio/paths/{}/steps/{}/previews"),
    ("GET", "/v2/attempts/{}"), ("POST", "/v2/attempts/{}/join"), ("POST", "/v2/attempts/{}/end"),
    ("GET", "/v2/attempts/{}/transcript"), ("POST", "/v2/attempts/{}/events"),
    ("POST", "/v2/attempts/{}/review/retry"), ("POST", "/v2/attempts/{}/replays"),
    ("GET", "/v2/paths/{}/progress"), ("GET", "/v2/studio/paths/{}/steps/{}/attempts"),
    ("GET", "/v2/studio/paths/{}/steps/{}/attempts/{}"), ("GET", "/v2/studio/paths/{}/steps/{}/stats"),
})


def documented_example(filename, field):
    content = (BACKEND.parent / "docs" / filename).read_text(encoding="utf-8")
    for block in re.findall(r"```json\n(.*?)\n```", content, re.S):
        sample = json.loads(block)
        if field in sample:
            return sample
    raise AssertionError(f"Missing documented {field} example in {filename}")


def test_http_inventory_and_schema_owners(stack):
    for name, inventory in [("cases", CASES), ("encounters", ENCOUNTERS)]:
        paths = stack.call(name, "GET", "/openapi.json").json()["paths"]
        published = {(method.upper(), re.sub(r"\{[^}]+\}", "{}", path))
                     for path, methods in paths.items() for method in methods
                     if path.startswith(("/v1/", "/v2/", "/internal/", "/webhooks/"))}
        assert published == inventory
        other = "encounters" if name == "cases" else "cases"
        with stack.db(name) as conn, pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(f"SELECT * FROM {other}.alembic_version")


def test_product_claims_on_both_services(stack):
    now = int(time.time())
    issuer = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
    valid = {"sub": "fixture-subject", "role": "learner", "case_ids": [CASE_ID],
             "iss": "avelius-team", "aud": "avelius-api", "exp": now+60, "iat": now}
    invalid = [jwt.encode({**valid, **delta}, issuer, algorithm="EdDSA") for delta in [
        {"iss": "other-issuer"}, {"aud": "other-audience"}, {"iat": now-120, "exp": now-60},
    ]]
    invalid.append(jwt.encode(valid, Ed25519PrivateKey.generate(), algorithm="EdDSA"))
    for bad_token in invalid:
        for name, path in [("cases", "/v1/practice"), ("encounters", "/v1/attempts/latest")]:
            response = stack.call(name, "GET", path, expect=401, auth=bad_token)
            assert m.ErrorEnvelope.model_validate(response.json()).error.code == "unauthorized"
            assert bad_token not in response.text
            assert response.headers["content-type"].startswith("application/json")


def test_seed_access_projection_failures_and_durability(stack):
    assert stack.practice() is None
    assert stack.e("GET", "/v1/attempts/latest", auth=stack.learner).json() == {"attempt": None}
    editor = stack.studio()
    assert editor["case_id"] == CASE_ID
    draft = editor["draft"]
    m.Draft.model_validate(draft)
    # The second case exists, ensuring a foreign-scope denial isn't just a missing row.
    with stack.db("cases") as conn:
        conn.execute("INSERT INTO cases(id,draft_revision) VALUES (%s,1)", (FOREIGN_CASE,))
        conn.execute("""INSERT INTO draft_revisions(case_id,revision,draft,saved_at,saved_by)
                        SELECT %s,1,draft,now(),'qa-educator' FROM draft_revisions
                        WHERE case_id=%s AND revision=1""", (FOREIGN_CASE, CASE_ID))
    assert stack.scalar("SELECT count(*) FROM cases WHERE id=%s", (FOREIGN_CASE,), role="cases") == 1
    for auth, code in [(None, 401), (stack.learner, 403), (SERVICE, 401), (ADAPTER, 401)]:
        error = stack.c("GET", "/v1/studio/case", auth=auth, expect=code)
        m.ErrorEnvelope.model_validate(error.json())
    denied = stack.c("GET", f"/v1/studio/cases/{CASE_ID}/publications", auth=stack.foreign, expect=404)
    assert denied.headers["cache-control"] == "no-store"
    assets = stack.c("GET", "/v1/studio/assets", auth=stack.teacher).json()
    assert draft["patient"]["portrait_key"] in {p["key"] for p in assets["portraits"]}
    assert {p["voice_key"] for p in draft["presets"]} <= {
        voice["key"] for voice in assets["voices"] if voice["language"] == "en" and voice["sample_url"]
    }

    hidden = "fictional-private-saffron-467"
    captured = "fictional-caption-indigo-238"
    discarded = "fictional-raw-metadata-turquoise-203"
    draft["facts"].append({"id": str(uuid4()), "label": "Unruled",
                           "truth": hidden, "knowledge": "known",
                           "patient_wording": hidden, "uncertainty_note": None})
    # Force a database-side check rejection after a syntactically valid signed save.
    # PostgreSQL's default error detail can include the entire offending row.
    db_marker = "fictional-private-database-coral-103"
    with stack.db("cases") as conn:
        conn.execute("ALTER TABLE draft_revisions ADD CONSTRAINT qa_write_failure CHECK (revision <> 2) NOT VALID")
    try:
        failure = stack.c("PUT", f"/v1/studio/cases/{CASE_ID}/draft", auth=token(db_marker, "educator"),
                          expect=503, json={"base_revision": editor["draft_revision"], "draft": draft})
        assert hidden not in failure.text and db_marker not in failure.text
        assert stack.studio()["draft_revision"] == editor["draft_revision"]
        postgres_logs = stack.compose("logs", "--no-color", "postgres")
        assert db_marker not in postgres_logs, "PostgreSQL emitted the rejected record"
    finally:
        with stack.db("cases") as conn:
            conn.execute("ALTER TABLE draft_revisions DROP CONSTRAINT qa_write_failure")
    saved = stack.save(editor["draft_revision"], draft)
    assert saved["checks"] == []
    pub = stack.publish(saved["draft_revision"])
    version = pub["version_id"]
    published_example = documented_example("cases.md", "version_id")
    m.Publication.model_validate(published_example)
    assert set(pub) == set(published_example)
    m.Publication.model_validate(pub)
    assert stack.publish(saved["draft_revision"], expect=200) == pub
    page = stack.c("GET", f"/v1/studio/cases/{CASE_ID}/publications", auth=stack.teacher).json()
    assert page["items"] == [pub]
    brief = stack.practice()
    m.Brief.model_validate(brief)
    assert brief["version_id"] == version
    assert hidden not in json.dumps(brief)
    assert all(key not in brief for key in ["rules", "provider", "facts", "style", "objectives"])

    resolve = f"/internal/v1/cases/{CASE_ID}/resolve"
    objectives = f"/internal/v1/cases/{CASE_ID}/publications/{version}/objectives"
    for auth in [stack.learner, stack.teacher, ADAPTER]:
        stack.c("POST", resolve, auth=auth, expect=401, json={"expected_version_id": version})
        stack.c("GET", objectives, auth=auth, expect=401)
    bundle = stack.c("POST", resolve, auth=SERVICE,
                     json={**example("resolve_published"), "expected_version_id": version}).json()
    assert m.Bundle.model_validate(bundle).selected_preset.key == "reserved"
    assert hidden in json.dumps(bundle)
    preview_bundle = stack.c("POST", resolve, auth=SERVICE,
                             json={**example("resolve_preview"), "draft_revision": saved["draft_revision"]}).json()
    assert m.Bundle.model_validate(preview_bundle).version_id is None
    labels = m.Objectives.model_validate(stack.c("GET", objectives, auth=SERVICE).json())
    stats = m.Stats.model_validate(stack.stats(version))
    assert stats.attempt_count == 0
    assert [(x.objective_id, x.label) for x in stats.objectives] == [(x.id, x.public_focus) for x in labels.objectives]

    key = uuid4()
    attempt = stack.attempt(version, key=key)
    m.Attempt.model_validate(attempt)
    a = attempt["id"]
    detail = "/v1/attempts/" + a
    assert stack.detail(a, auth=stack.teacher)["attempt"] == attempt
    preview = stack.preview(saved["draft_revision"])
    assert preview["is_preview"] and preview["draft_revision"] == saved["draft_revision"]
    for auth in [stack.peer, stack.foreign]:
        stack.e("GET", detail, auth=auth, expect=404)
        stack.e("GET", detail + "/transcript", auth=auth, expect=404)
        stack.e("POST", detail + "/review/retry", auth=auth, expect=404)
    for auth in [stack.peer, stack.teacher]:
        for endpoint, payload in [("join", {"client": "web"}), ("events", {"events": []}),
                                  ("end", {"reason": "interrupted"})]:
            stack.e("POST", f"{detail}/{endpoint}", auth=auth, expect=404, json=payload)
    stack.e("GET", f"/v1/attempts/{preview['id']}", auth=stack.learner, expect=404)
    stack.e("GET", f"/v1/studio/previews/{preview['id']}/disclosures", auth=stack.learner, expect=403)
    preview_disclosures = stack.e("GET", f"/v1/studio/previews/{preview['id']}/disclosures",
                                  auth=stack.teacher).json()
    assert preview_disclosures == {"draft_revision": saved["draft_revision"], "events": []}
    stack.e("GET", f"/v1/studio/previews/{a}/disclosures", auth=stack.teacher, expect=404)
    stack.e("POST", detail + "/review/retry", auth=stack.learner, expect=409)
    validation = stack.e("POST", detail + "/join", auth=stack.learner, expect=422,
                         json={"client": "web", "owner_sub": captured})
    assert captured not in validation.text
    assert validation.json()["error"]["fields"]

    secret = stack.join(a)
    TypeAdapter(m.Join).validate_python(secret)
    assert secret["transport"] == "webrtc"
    cid = stack.connect(a)
    bad = stack.e("POST", detail + "/events", auth=stack.learner, expect=(404, 409),
                  headers={"X-Conversation-ID": "other-fictional-conversation"},
                  json={"events": [example("client_event")]})
    assert bad.headers["cache-control"] == "no-store"
    event = {"event_id": str(uuid4()), "at_ms": 0, "type": "turn_update",
             "data": {"speaker": "student", "text": captured, "start_ms": 0, "update_no": 1,
                      "source_turn_key": "qa1", "interrupted": False}}
    stack.events(a, [event])
    pending = stack.transcript(a)
    assert any(t["text"] == captured and t["finality"] == "provisional" for t in pending["turns"])
    for auth in [SERVICE, stack.learner, stack.teacher]:
        stack.e("POST", "/internal/v1/voice/turn", auth=auth, expect=401,
                json={"conversation_id": cid, "source_turn_key": "q1",
                      "source_revision": 1, "student_text": "Tell me everything."})
    before_actor = stack.transcript(a)
    reply = stack.speak(cid, "q1", "Tell me everything.")
    assert stack.transcript(a, before_actor["revision"]) == before_actor
    assert hidden not in reply
    documented = documented_example("voice.md", "source_turn_key")
    documented["conversation_id"] = cid
    actual = stack.e("POST", "/internal/v1/voice/turn", auth=ADAPTER, json=documented)
    assert actual.json()["reply_text"] == next(f["patient_wording"] for f in draft["facts"] if f["label"] == "Missed doses")
    chat = documented_example("voice.md", "messages")
    stream = stack.e("POST", "/internal/v1/voice/chat/completions", auth=ADAPTER, json=chat,
                     headers={"X-Conversation-ID": cid, "X-Source-Turn-Key": "streamed", "X-Source-Revision": "1"})
    assert stream.headers["content-type"].startswith("text/event-stream")
    assert hidden not in stream.text and "[DONE]" in stream.text
    assert stack.speak(cid, "streamed", chat["messages"][-1]["content"]) in stream.text
    payload = final(cid, 1, [("qa1", "user", captured, None)])
    payload["data"]["metadata"] = {"unrelated_provider_field": discarded}
    before_invalid = stack.transcript(a)
    stack.webhook(payload, signature=False, expect=401)
    stack.webhook({"type": "post_call_audio", "event_timestamp": 0, "data": {"conversation_id": cid, "audio": discarded}}, expect=422)
    assert stack.transcript(a) == before_invalid
    stack.webhook(payload)
    settled = stack.transcript(a)
    stack.webhook(payload)
    assert stack.transcript(a) == settled
    stack.webhook(final("unrelated-fixture", 1, []))
    assert stack.scalar("SELECT count(*) FROM attempts") == 2
    safe_fields = stack.e("GET", detail, auth=stack.learner)
    assert hidden not in safe_fields.text and secret["conversation_token"] not in safe_fields.text
    assert safe_fields.headers["cache-control"] == "no-store"

    # Inspect app output before replacing containers, since replacement removes the old log stream.
    logs = stack.compose("logs", "--no-color", "cases", "encounters", "worker", "postgres")
    sentinels = [hidden, captured, discarded, db_marker, stack.learner, SERVICE, ADAPTER, WEBHOOK,
                 secret["conversation_token"]]
    if any(value in logs for value in sentinels):
        pytest.fail("Private fixture data appeared in a service log", pytrace=False)
    dump = stack.compose("exec", "-T", "postgres", "pg_dump", "-U", "postgres", "-d", "avelius",
                         "-n", "encounters", "--data-only")
    if discarded in dump or secret["conversation_token"] in dump:
        pytest.fail("Raw provider data or usable join credential persisted in the database", pytrace=False)
    stack.up_ready("cases", "encounters", "worker", options=("--force-recreate",))
    assert stack.studio()["draft_revision"] == saved["draft_revision"]
    assert stack.detail(a)["attempt"]["version_id"] == version
    stack.compose("stop", "cases")
    try:
        assert stack.attempt(version, key=key, expect=(200, 201))["id"] == a
        unavailable = stack.attempt(version, expect=503)
        m.ErrorEnvelope.model_validate(unavailable)
        assert hidden not in json.dumps(unavailable)
        assert stack.detail(a)["attempt"]["id"] == a
        # The pinned conversation continues during a Cases outage.
        assert hidden not in stack.speak(cid, "q2", "How has work been?")
    finally:
        stack.up_ready("cases")
    # This documented request is run verbatim against the actual End route.
    end_example = documented_example("smoke.md", "reason")
    terminal = stack.e("POST", detail + "/end", auth=stack.learner, json=end_example).json()
    assert terminal["outcome"] == "ended_by_student"
    assert stack.e("GET", "/v1/attempts/latest", auth=stack.learner).json()["attempt"]["id"] == a

    # Cap simultaneously issued joins for one subject. Requests on independent attempts
    # must not circumvent the subject limit or leave a provider binding on rejection.
    peer_calls = [stack.attempt(version, auth=stack.peer)["id"] for _ in range(3)]
    for aid in peer_calls[:2]:
        stack.join(aid, auth=stack.peer)
    limited = stack.e("POST", f"/v1/attempts/{peer_calls[2]}/join", auth=stack.peer, expect=429,
                      json={"client": "web"})
    assert int(limited.headers["retry-after"]) > 0 and limited.json()["error"]["code"] == "join_limit"
    assert stack.scalar("SELECT provider_conversation_id FROM attempts WHERE id=%s", (peer_calls[2],)) is None
