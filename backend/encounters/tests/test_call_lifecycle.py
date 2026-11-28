from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier, Event
from uuid import UUID

import pytest
from avelius_contracts.access import Claims
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import jobs, lifecycle, voice
from app.db import transaction
from app.main import app
from app.models import Attempt, Job
from attempt_helpers import auth, make_attempt, now, owner_records

http = TestClient(app)


class Provider(voice.FixtureAdapter):
    def __init__(self, clock):
        super().__init__(clock)
        self.issues = self.resumes = self.closes = 0

    def issue(self, aid, bundle, client):
        self.issues += 1
        return super().issue(aid, bundle, client)

    def resume(self, cid, client):
        self.resumes += 1
        return super().resume(cid, client)

    def close(self, cid):
        self.closes += 1
        return super().close(cid)


@pytest.fixture
def clock_voice(monkeypatch):
    clock = [now()]
    provider = Provider(lambda: clock[0])
    monkeypatch.setattr(voice, "get_adapter", lambda: provider)
    monkeypatch.setattr(jobs, "utcnow", lambda: clock[0])
    return clock, provider


def stored(owner, stamp):
    with transaction() as session:
        return make_attempt(session, owner, created_at=stamp, last_activity_at=stamp).id


def join(aid, owner, client="web"):
    return http.post(f"/v1/attempts/{aid}/join", headers=auth(owner), json={"client": client})


def end(aid, owner, reason="ended_by_student"):
    return http.post(f"/v1/attempts/{aid}/end", headers=auth(owner), json={"reason": reason})


def signal(aid, event, stamp):
    with transaction() as session:
        lifecycle.observe(session.get(Attempt, aid, with_for_update=True), event, stamp)


@pytest.mark.parametrize(("client", "transport", "field"), [
    ("web", "webrtc", "conversation_token"), ("ios", "websocket", "signed_url")])
def test_simultaneous_joins_share_one_encrypted_credential(clock_voice, client, transport, field):
    clock, provider = clock_voice
    with owner_records() as owner:
        aid = stored(owner, clock[0])
        barrier = Barrier(2)
        def contender(_):
            barrier.wait(timeout=10)
            return join(aid, owner, client)
        with ThreadPoolExecutor(2) as pool:
            pair = list(pool.map(contender, range(2)))
        assert [r.status_code for r in pair] == [200, 200]
        credential = pair[0].json()
        assert pair[1].json() == credential and provider.issues == 1
        assert credential["transport"] == transport and set(credential) == {field, "expires_at", "transport"}
        with transaction() as session:
            a = session.get(Attempt, aid)
            assert a.join_intent_at and a.provider_conversation_id == "fixture-" + str(aid)
            assert credential[field].encode() not in a.join_secret_enc
        detail = http.get(f"/v1/attempts/{aid}", headers=auth(owner))
        assert detail.status_code == 200 and credential[field] not in detail.text
        assert pair[0].headers["cache-control"] == "no-store"


def test_ambiguous_or_crashed_issuance_never_recreates(clock_voice, monkeypatch):
    clock, provider = clock_voice
    with owner_records() as owner:
        aid = stored(owner, clock[0])
        def ambiguous(*args):
            provider.issues += 1
            with transaction() as session:
                assert session.get(Attempt, aid).join_intent_at
            raise voice.AmbiguousIssue("provider diagnostic")
        monkeypatch.setattr(provider, "issue", ambiguous)
        first = join(aid, owner)
        assert first.status_code == 503 and first.headers["location"].endswith(str(aid))
        assert "provider diagnostic" not in first.text
        assert join(aid, owner).status_code == 409
        assert provider.issues == 1
        assert end(aid, owner).json()["outcome"] == "failed_to_start"
        with transaction() as s:
            assert s.get(Attempt, aid).closure == "unconfirmed"


def test_subject_limits_serialize_concurrent_issuance(clock_voice, monkeypatch):
    clock, provider = clock_voice
    monkeypatch.setenv("MAX_SIMULTANEOUS_CALLS", "1")
    monkeypatch.setenv("MAX_JOINS_PER_MINUTE", "1")
    with owner_records() as owner:
        ids = [stored(owner, clock[0]) for _ in range(2)]
        barrier = Barrier(2)
        def contender(aid):
            barrier.wait(timeout=10)
            return join(aid, owner)
        with ThreadPoolExecutor(2) as pool:
            responses = list(pool.map(contender, ids))
        assert sorted(r.status_code for r in responses) == [200, 429]
        good = next(i for i, r in enumerate(responses) if r.status_code == 200)
        assert responses[1-good].headers["retry-after"] == "60"
        assert end(ids[good], owner).status_code == 200
        assert join(ids[1-good], owner).status_code == 429
        assert provider.issues == 1


def test_heartbeat_consumption_single_resume_and_expiry(clock_voice):
    clock, provider = clock_voice
    with owner_records() as owner:
        aid = stored(owner, clock[0])
        first = join(aid, owner).json()
        signal(aid, "connected", clock[0])
        with transaction() as session:
            assert session.get(Attempt, aid).join_secret_enc is None
        clock[0] += timedelta(seconds=50)
        signal(aid, "heartbeat", clock[0])
        clock[0] += timedelta(seconds=61)
        lifecycle.expire_calls(clock[0])
        resume = join(aid, owner)
        assert resume.status_code == 200 and resume.json() != first
        assert join(aid, owner).json() == resume.json()
        signal(aid, "connected", clock[0])
        assert join(aid, owner).status_code == 409
        assert (provider.issues, provider.resumes) == (1, 1)
        clock[0] += timedelta(seconds=71)
        lifecycle.expire_calls(clock[0])
        assert end(aid, owner).json()["outcome"] == "interrupted"
        signal(aid, "connected", clock[0])
        assert join(aid, owner).status_code == 409


def test_no_resume_and_expired_secret_without_second_create(clock_voice, monkeypatch):
    clock, provider = clock_voice
    monkeypatch.setenv("JOIN_DEADLINE_SECONDS", "100")
    with owner_records() as owner:
        aid = stored(owner, clock[0])
        assert join(aid, owner).status_code == 200
        clock[0] += timedelta(seconds=61)
        assert join(aid, owner).json()["error"]["code"] == "join_unconfirmed"
        signal(aid, "connected", clock[0])
        provider.can_resume = False
        assert join(aid, owner).json()["error"]["code"] == "resume_unavailable"
        assert provider.issues == 1 and provider.resumes == 1


def test_join_deadline_access_and_failed_start(clock_voice):
    clock, provider = clock_voice
    with owner_records() as owner:
        aid = stored(owner, clock[0])
        assert end(aid, "outsider").status_code == 404
        assert join(aid, "outsider").status_code == 404
        clock[0] += timedelta(seconds=31)
        assert join(aid, owner).status_code == 409
        assert provider.issues == 0
        data = end(aid, owner).json()
        assert data["outcome"] == "failed_to_start" and data["duration_ms"] == 0 and data["started_at"] is None
        assert end(aid, owner).json() == data


def test_explicit_end_durable_despite_remote_failure_and_retry(clock_voice, monkeypatch):
    clock, provider = clock_voice
    with owner_records() as owner:
        aid = stored(owner, clock[0])
        assert join(aid, owner).status_code == 200
        signal(aid, "connected", clock[0])
        clock[0] += timedelta(seconds=4)
        first = end(aid, owner)
        assert first.status_code == 200 and first.json()["duration_ms"] == 4000
        signal(aid, "heartbeat", clock[0])
        assert end(aid, owner, "interrupted").json() == first.json()
        with transaction() as s:
            assert s.get(Job, (aid, "finalize", 0)).run_after == clock[0] + timedelta(seconds=60)
            assert s.get(Attempt, aid).closure == "closing"
        outcomes = iter([False, True])
        monkeypatch.setattr(provider, "close", lambda _: next(outcomes))
        handlers = {"close": lifecycle.close_handler}
        assert jobs.run_once(handlers, lambda: clock[0])
        with transaction() as s:
            assert s.get(Attempt, aid).phase == "ended" and s.get(Job, (aid, "close", 0)).tries == 1
        clock[0] += timedelta(seconds=1)
        assert jobs.run_once(handlers, lambda: clock[0])
        with transaction() as s:
            assert s.get(Attempt, aid).closure == "confirmed" and not s.get(Job, (aid, "close", 0))


def test_end_during_remote_issuance(clock_voice, monkeypatch):
    clock, provider = clock_voice
    called, release = Event(), Event()
    original = provider.issue
    def pause(*args):
        called.set()
        assert release.wait(timeout=10)
        return original(*args)
    monkeypatch.setattr(provider, "issue", pause)
    with owner_records() as owner:
        aid = stored(owner, clock[0])
        with ThreadPoolExecutor(1) as pool:
            pending = pool.submit(join, aid, owner)
            assert called.wait(timeout=5)
            assert end(aid, owner).json()["phase"] == "ended"
            release.set()
            assert pending.result().status_code == 409
        with transaction() as s:
            a = s.get(Attempt, aid)
            assert a.closure == "closing" and a.join_secret_enc is None
            assert s.get(Job, (aid, "close", 0))


def test_failed_privacy_preflight_creates_no_conversation(clock_voice, monkeypatch):
    clock, provider = clock_voice
    monkeypatch.setattr(provider, "check_retention", lambda _: False)
    with owner_records() as owner:
        aid = stored(owner, clock[0])
        assert join(aid, owner).status_code == 503 and provider.issues == 0
        monkeypatch.setattr(provider, "check_retention", lambda _: True)
        assert join(aid, owner).status_code == 200 and provider.issues == 1


def test_global_limits_serialize_different_subjects(clock_voice, monkeypatch):
    clock, provider = clock_voice
    monkeypatch.setenv("MAX_GLOBAL_CALLS", "1")
    with owner_records() as first, owner_records() as second:
        requests = [(stored(owner, clock[0]), owner) for owner in (first, second)]
        barrier = Barrier(2)
        def contender(args):
            barrier.wait(timeout=10)
            return join(*args)
        with ThreadPoolExecutor(2) as pool:
            responses = list(pool.map(contender, requests))
        assert sorted(r.status_code for r in responses) == [200, 429]
        assert provider.issues == 1
        good = next(i for i, r in enumerate(responses) if r.status_code == 200)
        assert end(*requests[good]).status_code == 200
        assert join(*requests[1-good]).status_code == 429
        assert jobs.run_once({"close": lifecycle.close_handler}, lambda: clock[0])
        assert join(*requests[1-good]).status_code == 200


def test_delayed_liveness_before_sweep_cannot_rescue_abandoned_call(clock_voice):
    clock, provider = clock_voice
    with owner_records() as owner:
        active = stored(owner, clock[0])
        pending = stored(owner, clock[0])
        for aid in (active, pending):
            assert join(aid, owner).status_code == 200
        signal(active, "connected", clock[0])
        clock[0] += timedelta(seconds=71)
        signal(active, "heartbeat", clock[0])
        signal(pending, "connected", clock[0])
        lifecycle.expire_calls(clock[0])
        assert end(active, owner).json()["outcome"] == "interrupted"
        assert end(pending, owner).json()["outcome"] == "failed_to_start"


def test_expiry_during_issue_keeps_remote_identity_for_close(clock_voice, monkeypatch):
    clock, provider = clock_voice
    original = provider.issue
    def delayed(*args):
        credential = original(*args)
        clock[0] += timedelta(seconds=31)
        return credential
    monkeypatch.setattr(provider, "issue", delayed)
    with owner_records() as owner:
        aid = stored(owner, clock[0])
        assert join(aid, owner).status_code == 409
        with transaction() as session:
            a = session.get(Attempt, aid)
            assert a.phase == "ended" and a.provider_conversation_id and a.join_secret_enc is None
            assert session.get(Job, (aid, "close", 0)) is not None
