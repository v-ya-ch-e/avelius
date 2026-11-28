from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier, Event, current_thread
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from avelius_contracts.access import Claims, SafeError
from avelius_contracts.examples import example
from avelius_contracts.models import Bundle, Resolve
from app import attempts, cases_client
from app.db import transaction
from app.main import app
from app.models import Attempt
from attempt_helpers import auth, make_attempt, now, owner_records


@pytest.fixture
def resolver(monkeypatch):
    calls = []
    def resolve(case, selector):
        calls.append((case, selector))
        pin = Bundle.model_validate(example("preview_bundle" if selector.draft_revision else "bundle"))
        if selector.expected_version_id != pin.version_id:
            raise SafeError(409, "version_changed", "Refresh the practice brief.")
        if selector.draft_revision is not None and selector.draft_revision != pin.draft_revision:
            raise SafeError(409, "stale_draft", "Reload the saved draft.")
        return pin
    monkeypatch.setattr(cases_client, "resolve", resolve)
    return calls


BASE = example("resolve_published") | {"case_id": example("bundle")["case_id"]}
client = TestClient(app)


def test_start_replay_before_lookup_and_access(resolver, monkeypatch):
    with owner_records() as owner:
        headers = auth(owner) | {"Idempotency-Key": str(uuid4())}
        first = client.post("/v1/attempts", headers=headers, json=BASE)
        assert first.status_code == 201
        a = first.json()
        assert a["phase"] == "joining" and "draft_revision" not in a
        monkeypatch.setattr(cases_client, "resolve", lambda *args: pytest.fail("unexpected Cases request"))
        assert client.post("/v1/attempts", headers=headers, json=BASE).json() == a
        assert len(resolver) == 1
        changed = BASE | {"expected_version_id": str(uuid4())}
        assert client.post("/v1/attempts", headers=headers, json=changed).status_code == 409
        path = "/v1/attempts/" + a["id"]
        assert client.get(path, headers=auth("other")).status_code == 404
        assert client.get(path, headers=auth("educator", "educator", [])).status_code == 404
        assert client.get(path, headers=auth("educator", "educator")).json() == {"attempt": a, "review": None}
        with transaction() as session:
            stored = session.get(Attempt, UUID(a["id"]))
            assert stored.join_intent_at is None and stored.provider_conversation_id is None


def test_stale_start_no_rows_and_deliberate_new_keys(resolver):
    with owner_records() as owner:
        def post(body):
            return client.post("/v1/attempts", headers=auth(owner) | {"Idempotency-Key": str(uuid4())}, json=body)
        assert post(BASE | {"expected_version_id": str(uuid4())}).status_code == 409
        with transaction() as session:
            assert session.scalar(select(func.count()).select_from(Attempt).where(Attempt.owner_sub == owner)) == 0
        assert post(BASE).json()["id"] != post(BASE).json()["id"]


def test_serialized_same_key_after_outage(resolver, monkeypatch):
    key = uuid4()
    wait_at_lock = Barrier(2)
    committed = Event()
    enabled = True
    calls = []
    real_lock, real_resolve = attempts.lock_key, cases_client.resolve
    def lock(*args):
        wait_at_lock.wait(timeout=5)
        if current_thread().name.startswith("late"):
            assert committed.wait(timeout=5)
        real_lock(*args)
    def resolve(*args):
        calls.append(1)
        assert enabled
        return real_resolve(*args)
    monkeypatch.setattr(attempts, "lock_key", lock)
    monkeypatch.setattr(cases_client, "resolve", resolve)
    with owner_records() as owner:
        case = UUID(BASE["case_id"])
        args = (case, Resolve.model_validate(example("resolve_published")), key,
                Claims(sub=owner, role="learner", case_ids=[case]))
        with ThreadPoolExecutor(thread_name_prefix="late", max_workers=1) as pool:
            late = pool.submit(attempts.create_attempt, *args)
            first = attempts.create_attempt(*args)
            enabled = False
            committed.set()
            assert first == late.result(timeout=5)
        assert calls == [1]
        with transaction() as session:
            assert session.scalar(select(func.count()).select_from(Attempt).where(Attempt.owner_sub == owner)) == 1


def test_preview_revision_and_owner_boundaries(resolver):
    with owner_records() as owner:
        headers = auth(owner, "educator") | {"Idempotency-Key": str(uuid4())}
        path = f"/v1/studio/cases/{BASE['case_id']}/previews"
        assert client.post(path, headers=headers, json={"draft_revision": 2}).status_code == 409
        preview = client.post(path, headers=headers, json={"draft_revision": 1})
        assert preview.status_code == 201
        data = preview.json()
        assert data["is_preview"] and data["version_id"] is None and data["draft_revision"] == 1
        aid = UUID(data["id"])
        assert client.get(f"/v1/attempts/{aid}", headers=auth(owner)).status_code == 404
        assert client.get(f"/v1/attempts/{aid}", headers=auth("peer", "educator")).status_code == 200
        with transaction() as session, pytest.raises(SafeError) as error:
            attempts.get_attempt(session, aid, Claims(sub="peer", role="educator", case_ids=[UUID(BASE["case_id"])]),
                                 owner_only=True)
        assert error.value.status == 404


def test_latest_ended_connected_independent_of_brief():
    end = now()
    with owner_records() as owner:
        with transaction() as session:
            for i, outcome in enumerate(("ended_by_student", "interrupted")):
                winner = make_attempt(session, owner, created_at=end - timedelta(days=1),
                    started_at=end - timedelta(minutes=5), ended_at=end - timedelta(seconds=3-i),
                    outcome=outcome, phase="ended")
            expected = winner.id
            make_attempt(session, owner)
            make_attempt(session, owner, preview=True, phase="ended", outcome="interrupted",
                         created_at=end, started_at=end, ended_at=end)
            make_attempt(session, owner, phase="ended", outcome="failed_to_start", created_at=end, ended_at=end)
        assert client.get("/v1/attempts/latest", headers=auth(owner)).json()["attempt"]["id"] == str(expected)
        assert client.get("/v1/attempts/latest", headers=auth("another")).json()["attempt"] is None


def test_service_client_validates_pin_objectives_and_errors(monkeypatch):
    import httpx
    case, version = UUID(BASE["case_id"]), UUID(BASE["expected_version_id"])
    responses = iter([(200, example("bundle")), (200, example("objectives")),
                      (200, example("preview_bundle")), (404, {}), (503, {"private": "fixture-sentinel"})])
    def request(method, url, **kwargs):
        assert kwargs["timeout"] <= 3 and kwargs["headers"]["Authorization"].startswith("Bearer ")
        assert kwargs["follow_redirects"] is False
        if method == "POST":
            assert url.endswith(f"/{case}/resolve") and kwargs["json"] == example("resolve_published")
        else:
            assert method == "GET" and url.endswith(f"/{case}/publications/{version}/objectives")
        status, payload = next(responses)
        return httpx.Response(status, json=payload, request=httpx.Request(method, url))
    monkeypatch.setattr(httpx, "request", request)
    selector = Resolve(expected_version_id=version)
    assert cases_client.resolve(case, selector).version_id == version
    assert cases_client.objectives(case, version).model_dump(mode="json") == example("objectives")
    for expected in (503, 404, 503):
        with pytest.raises(SafeError) as ex:
            cases_client.resolve(case, selector)
        assert ex.value.status == expected and "fixture-sentinel" not in ex.value.message


def test_private_service_requests_bypass_inherited_proxy(monkeypatch):
    import json
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread

    received = []
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            received.append((self.server.server_port, self.headers.get("Authorization")))
            body = json.dumps(example("objectives")).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as origin, ThreadingHTTPServer(("127.0.0.1", 0), Handler) as proxy:
        servers = [origin, proxy]
        threads = [Thread(target=server.serve_forever, daemon=True) for server in servers]
        for thread in threads:
            thread.start()
        try:
            proxy_url = f"http://127.0.0.1:{proxy.server_port}"
            for variable in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
                monkeypatch.setenv(variable, proxy_url)
            for variable in ("NO_PROXY", "no_proxy"):
                monkeypatch.delenv(variable, raising=False)
            monkeypatch.setenv("CASES_URL", f"http://127.0.0.1:{origin.server_port}")
            monkeypatch.setenv("SERVICE_TOKEN", "fixture-origin-only")
            result = cases_client.objectives(UUID(BASE["case_id"]), UUID(BASE["expected_version_id"]))
            assert result.model_dump(mode="json") == example("objectives")
            assert received == [(origin.server_port, "Bearer fixture-origin-only")]
        finally:
            for server in servers:
                server.shutdown()
            for thread in threads:
                thread.join(timeout=2)
