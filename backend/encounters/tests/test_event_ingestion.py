import hashlib
import hmac
import json
import os
import time
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import events, jobs, review, transcript, voice
from app.db import transaction
from app.main import app
from app.models import Attempt, DisclosureEvent, EventReceipt, Job, Turn
from attempt_helpers import auth, make_attempt, now, owner_records

http = TestClient(app)
WORDING = "I take a tablet once a day."


@pytest.fixture
def call():
    with owner_records() as owner:
        cid = f"fixture-{uuid4()}"
        start = now() - timedelta(seconds=5)
        with transaction() as session:
            a = make_attempt(session, owner, preview=True, provider_conversation_id=cid,
                             created_at=start, started_at=start, phase="active", closure="open")
            aid = a.id
        yield aid, cid, auth(owner, "educator")


def event(kind, data, at=0):
    return {"event_id": str(uuid4()), "type": kind, "data": data, "at_ms": at}


def caption(key, text, number=1, speaker="student", start=10):
    return event("turn_update", {"source_turn_key": key, "update_no": number, "speaker": speaker,
                                 "start_ms": start, "text": text, "interrupted": False}, start)


def post_batch(call, *items, headers=None):
    aid, _, credentials = call
    return http.post(f"/v1/attempts/{aid}/events", headers=credentials | (headers or {}),
                     json={"events": list(items)})


def read(call, revision=None):
    aid, _, credentials = call
    return http.get(f"/v1/attempts/{aid}/transcript", headers=credentials,
                    params={} if revision is None else {"revision": revision})


def packet(cid, entries, revision=1):
    # entries: key, native role, words, confirmed prefix
    data = {"conversation_id": cid, "transcript": [
        {"role": role, "message": words, "time_in_call_secs": 0}
        for _, role, words, _ in entries
    ]}
    if revision is not None:
        data["avelius_fixture"] = {"revision": revision, "turn_keys": [e[0] for e in entries],
                                   "played_prefixes": [e[3] for e in entries]}
    return {"type": "post_call_transcription", "event_timestamp": int(time.time()), "data": data}


def signed(payload, *, stamp=None, invalid=False):
    raw = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode()
    stamp = int(time.time()) if stamp is None else stamp
    digest = hmac.new(os.environ["WEBHOOK_SECRET"].encode(), str(stamp).encode() + b"." + raw,
                      hashlib.sha256).hexdigest()
    return http.post("/webhooks/elevenlabs", content=raw, headers={
        "Content-Type": "application/json", "ElevenLabs-Signature": f"t={stamp},v0={digest if not invalid else 'bad'}"})


def end(call):
    aid, _, credentials = call
    result = http.post(f"/v1/attempts/{aid}/end", headers=credentials, json={"reason": "ended_by_student"})
    assert result.status_code == 200
    return result.json()


def read_attempt(call):
    aid, _, credentials = call
    return http.get(f"/v1/attempts/{aid}", headers=credentials).json()


def test_batch_atomic_durable_retry_and_offset_validation(call, monkeypatch):
    aid, cid, _ = call
    note = caption("q1", "Usually", 2)
    older = caption("q1", "Stale", 1)
    with monkeypatch.context() as patch:
        patch.setattr(transcript, "publish", lambda *args: (_ for _ in ()).throw(RuntimeError("private sentinel")))
        bad = post_batch(call, note)
        assert bad.status_code == 503 and "private sentinel" not in bad.text
    assert read(call).json() == {"revision": 0, "turns": []}
    with transaction() as session:
        assert session.get(EventReceipt, (aid, "client", note["event_id"])) is None
    assert post_batch(call, note, note, older).status_code == 204
    initial = read(call).json()
    assert initial["revision"] == 1 and initial["turns"][0]["text"] == "Usually"
    assert initial["turns"][0]["verified_prefix_chars"] == 0
    assert post_batch(call, note).status_code == 204
    assert read(call).json() == initial
    assert post_batch(call, note, headers={"X-Conversation-ID": "foreign"}).status_code == 409
    assert post_batch(call, event("heartbeat", {}), headers={"X-Conversation-ID": cid}).status_code == 204
    end(call)
    assert post_batch(call, event("connected", {})).status_code == 204
    assert read_attempt(call)["attempt"]["phase"] == "ended"
    assert post_batch(call, caption("late", "Outside", start=999999)).status_code == 422


def test_webhook_auth_before_json_and_schema(call, monkeypatch):
    _, cid, _ = call
    payload = packet(cid, [("q", "user", "Usually.", None)])
    payload["data"]["metadata"] = {"private": "irrelevant"}
    assert signed(b"not json", invalid=True).status_code == 401
    assert signed(b"not json").status_code == 422
    assert signed(payload, stamp=int(time.time()) + 301).status_code == 401
    assert signed(payload, stamp=int(time.time()) - 301).status_code == 401
    assert signed(dict(payload, type="post_call_audio")).status_code == 422
    assert signed(packet("unrelated", [])).status_code == 200
    assert read(call).json()["revision"] == 0
    with monkeypatch.context() as patch:
        patch.setenv("ADAPTER_MODE", "elevenlabs")
        # Production mode requires TLS.
        with TestClient(app, base_url="https://testserver") as secure:
            patch.setattr(http, "post", secure.post)
            assert signed(payload).status_code == 422
    assert signed(payload).status_code == 200
    seen = read(call).json()
    payload["data"]["metadata"] = {"private": "discarded"}
    payload["event_timestamp"] += 1
    assert signed(payload).status_code == 200 and read(call).json() == seen
    with transaction() as session:
        receipts = list(session.scalars(select(EventReceipt).where(EventReceipt.attempt_id == call[0])))
        assert len(receipts) == 1 and "Usually." not in receipts[0].event_key


def test_pending_playback_and_retract_reveals_on_correction(call, monkeypatch):
    aid, cid, credentials = call
    provider = voice.FixtureAdapter()
    monkeypatch.setattr(provider, "playback_prefix", lambda *args: WORDING if args[-1] == 275 else "I take")
    monkeypatch.setattr(voice, "get_adapter", lambda: provider)
    play = event("playback", {"source_turn_key": "x:reply", "played_through_ms": 275, "interrupted": False})
    assert post_batch(call, play).status_code == 204
    with transaction() as session:
        a = session.get(Attempt, aid)
        assert "x:reply" in a.pending_playback
        fact_id = UUID(a.bundle["facts"][0]["id"])
        row = Turn(id=uuid4(), attempt_id=aid, speaker="patient", start_ms=150, text=WORDING,
                   finality="provisional", delivery="unverified", verified_prefix_chars=0,
                   source_keys={"approved": "x:reply"}, source_state={"fact_wordings": {str(fact_id): WORDING}})
        session.add(row)
        session.flush()
        session.add(DisclosureEvent(attempt_id=aid, fact_id=fact_id, state="permitted",
                                    patient_turn_id=row.id, at_ms=150))
    end(call)
    body = packet(cid, [("x", "user", "What do you take?", None), ("x:reply", "agent", WORDING, WORDING)])
    assert signed(body).status_code == 200
    url = f"/v1/studio/previews/{aid}/disclosures"
    assert http.get(url, headers=auth("foreign-reader")).status_code == 403
    seen = http.get(url, headers=credentials).json()
    assert sorted(e["state"] for e in seen["events"]) == ["permitted", "revealed"]
    previous = read(call).json()
    pid = previous["turns"][-1]["id"]
    correction = packet(cid, [("x", "user", "What do you take?", None), ("x:reply", "agent", WORDING, "I take")], 2)
    assert signed(correction).status_code == 200
    after = read(call).json()
    assert after["revision"] == previous["revision"] + 1
    assert after["turns"][-1]["id"] == pid and after["turns"][-1]["text"] == "I take"
    assert [e["state"] for e in http.get(url, headers=credentials).json()["events"]] == ["permitted"]
    assert read(call, previous["revision"]).status_code == 409
    assert read(call, after["revision"]).json() == after
    assert read_attempt(call)["attempt"]["transcript_status"] == "partial"


def test_unordered_conflict_uses_fetched_authority_and_rolls_back_until_available(call, monkeypatch):
    aid, cid, _ = call
    native = packet(cid, [(None, "user", "Initial account.", None)], None)
    assert signed(native).status_code == 200
    original = read(call).json()
    conflicting = packet(cid, [(None, "user", "Disputed account.", None)], None)
    assert signed(conflicting).status_code == 503
    assert read(call).json() == original
    provider = voice.FixtureAdapter()
    calls = []
    authoritative = packet(cid, [(None, "user", "Authoritative account.", None)], None)
    def fetch(bound):
        calls.append(bound)
        return authoritative["data"]
    monkeypatch.setattr(provider, "fetch_transcript", fetch)
    monkeypatch.setattr(voice, "get_adapter", lambda: provider)
    assert signed(conflicting).status_code == 200
    assert calls == [cid] and read(call).json()["turns"][0]["text"] == "Authoritative account."
    assert read(call).json()["turns"][0]["id"] == original["turns"][0]["id"]
    assert signed(conflicting).status_code == 200 and calls == [cid]


def test_finalize_deadline_late_final_and_review_fence(call, monkeypatch):
    aid, cid, _ = call
    tick = now()
    monkeypatch.setattr(jobs, "utcnow", lambda: tick)
    assert post_batch(call, caption("student", "How was your week?")).status_code == 204
    end(call)
    assert jobs.claim(tick + timedelta(seconds=59), kinds=["finalize"]) is None
    due = tick + timedelta(seconds=60)
    lease = jobs.claim(due, kinds=["finalize"])
    assert lease is not None and lease.attempt_id == aid
    assert jobs.complete(lease, events.finalize_handler(aid, 0, due), due)
    assert read_attempt(call)["attempt"]["transcript_status"] == "partial"
    assert read_attempt(call)["attempt"]["review_reason"] == "no_usable_transcript"
    body = packet(cid, [("student", "user", "How was your week?", None)])
    assert signed(body).status_code == 200
    old_revision = read(call).json()["revision"]
    lease = jobs.claim(due, kinds=["review"])
    assert lease.attempt_id == aid and lease.revision == old_revision
    stale_apply = review.review_handler(aid, old_revision, due)
    correct = packet(cid, [("student", "user", "What happened this week?", None)], 2)
    assert signed(correct).status_code == 200
    assert not jobs.complete(lease, stale_apply, due)
    detail = read_attempt(call)
    assert detail["review"] is None and detail["attempt"]["review_status"] == "preparing"
    assert detail["attempt"]["transcript_revision"] == old_revision + 1
    assert signed(body).status_code == 200 and read(call).json()["revision"] == old_revision + 1


def test_final_transaction_rolls_back_receipt_turns_and_review_job(call, monkeypatch):
    aid, cid, _ = call
    end(call)
    final = packet(cid, [("q", "user", "Usually?", None)])
    with monkeypatch.context() as patch:
        def fail(*args):
            raise RuntimeError("fixture transient storage failure")
        patch.setattr(jobs, "enqueue", fail)
        assert signed(final).status_code == 503
    assert read(call).json() == {"revision": 0, "turns": []}
    with transaction() as session:
        assert session.scalar(select(func.count()).select_from(EventReceipt).where(EventReceipt.attempt_id == aid)) == 0
        assert session.get(Attempt, aid).final_digest is None
    assert signed(final).status_code == 200
    assert read_attempt(call)["attempt"]["transcript_status"] == "complete"
    with transaction() as session:
        assert session.get(Job, (aid, "review", 1))


def test_no_text_unavailable_then_late_final_and_visible_review_withdrawal(call):
    aid, cid, _ = call
    end(call)
    assert signed(packet(cid, [])).status_code == 200
    assert read_attempt(call)["attempt"]["transcript_status"] == "unavailable"
    assert signed(packet(cid, [("q", "user", "What does a typical week look like for you?", None)], 2)).status_code == 200
    assert jobs.run_once({"review": review.review_handler}, clock=now)
    assert read_attempt(call)["review"]
    assert signed(packet(cid, [], 3)).status_code == 200
    detail = read_attempt(call)
    assert detail["review"] is None and detail["attempt"]["review_status"] == "unavailable"


def test_late_turn_relative_playback_cannot_extend_past_end(call, monkeypatch):
    aid, _, _ = call
    assert post_batch(call, caption("late-reply", "A later sentence.", speaker="patient", start=4000)).status_code == 204
    end(call)
    provider = voice.FixtureAdapter()
    monkeypatch.setattr(provider, "playback_prefix", lambda *args: pytest.fail("outside-call lookup"))
    monkeypatch.setattr(voice, "get_adapter", lambda: provider)
    for key, offset in [("late-reply", 2000), ("no-turn-yet", 9000)]:
        bad = event("playback", {"source_turn_key": key, "played_through_ms": offset, "interrupted": False})
        assert post_batch(call, bad).status_code == 422
        with transaction() as session:
            assert session.get(EventReceipt, (aid, "client", bad["event_id"])) is None
    # A buffered lookup has an unknown turn start. The later observation supplies that
    # start and makes it possible to reject the cutoff without discarding the caption.
    pending = event("playback", {"source_turn_key": "buffered", "played_through_ms": 2000, "interrupted": False})
    assert post_batch(call, pending).status_code == 204
    assert post_batch(call, caption("buffered", "Another sentence.", speaker="patient", start=4000)).status_code == 204
    with transaction() as session:
        assert not session.get(Attempt, aid).pending_playback
