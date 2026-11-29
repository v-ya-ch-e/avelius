from uuid import uuid4

import httpx
import jwt

from app import cases_client
from avelius_contracts.access import LEARNER_ACCOUNT_TOKEN_TYPE, STUDIO_COOKIE
from test_path_attempts import path_call


def test_account_access_checks_current_scope_and_owner_at_every_entry(path_call, monkeypatch):
    client, subject, pin = path_call
    monkeypatch.setenv("AVELIUS_ACCOUNTS_ENABLED", "1")
    learner = jwt.encode({"name": "first"}, "fictional-signer-000000000000000000",
                         headers={"typ": LEARNER_ACCOUNT_TOKEN_TYPE})
    peer = jwt.encode({"name": "second"}, "fictional-signer-000000000000000000",
                      headers={"typ": LEARNER_ACCOUNT_TOKEN_TYPE})
    identities = {
        learner: (subject, "learner", uuid4()), peer: ("other learner", "learner", uuid4()),
        "verified-cookie": ("course professor", "educator", uuid4()),
        "other-cookie": ("other professor", "educator", uuid4()),
    }
    enrolled = {learner}
    requests = []

    def result(status, body, headers=None):
        return httpx.Response(status, json=body, headers=headers,
                              request=httpx.Request("POST", "https://cases.example/internal/v2/auth/resolve"))

    def authority(method, path, body, headers):
        assert method == "POST" and path == "/internal/v2/auth/resolve"
        requests.append(body)
        token = body["credential"]
        name, role, account = identities[token]
        if token.endswith("cookie") and body["write"]:
            assert headers == {"Origin": "https://avelius.example", "X-Avelius-Studio": "1"}
        if body["role"] not in {None, role}:
            return result(403, error("forbidden"))
        if body["path_id"] and (token == "other-cookie" or role == "learner"
                                and token not in enrolled and not body["allow_pending_end"]):
            return result(404, error("not_found"))
        renewal = {"Set-Cookie": f"{STUDIO_COOKIE}=renewed; Path=/; Secure; HttpOnly"} if body["kind"] == "studio" else {}
        return result(200, {"subject": name, "role": role, "account_id": str(account), "case_ids": []}, renewal)

    def error(code):
        return {"error": {"code": code, "message": "Fixture error.", "fields": []}}

    monkeypatch.setattr(cases_client, "_request", authority)
    learner_headers = {"Authorization": f"Bearer {learner}"}
    peer_headers = {"Authorization": f"Bearer {peer}"}
    prof = {"Cookie": f"{STUDIO_COOKIE}=verified-cookie", "Origin": "https://avelius.example", "X-Avelius-Studio": "1"}
    other_prof = {"Cookie": f"{STUDIO_COOKIE}=other-cookie"}
    publication, path, step = str(pin.publication_id), str(pin.path_id), str(pin.step_id)
    response = client.post("/v2/attempts", headers=learner_headers | {"Idempotency-Key": str(uuid4())},
                           json={"path_id": path, "step_id": step, "expected_publication_id": publication})
    assert response.status_code == 201, response.json()
    aid = response.json()["id"]
    assert response.json()["publication_id"] == publication
    assert requests[-1]["path_id"] == path
    url = f"/v2/attempts/{aid}"
    mixed = client.get(url, headers={**prof, **learner_headers})
    assert mixed.status_code == 401 and mixed.json()["error"]["code"] == "ambiguous_credentials"
    assert client.get(url, headers=peer_headers).status_code == 404
    assert client.get(url, headers=other_prof).status_code == 404
    enrolled.add(peer)
    assert client.get(url, headers=peer_headers).status_code == 404
    assert client.get(url + "/transcript", headers=peer_headers).status_code == 404
    assert client.post(url + "/join", headers=peer_headers).status_code == 404
    assert client.post(url + "/join", headers=learner_headers).json()["media_path"] == url + "/media"
    assert client.get(url, headers=prof).headers["set-cookie"].startswith(f"{STUDIO_COOKIE}=renewed")
    assert client.get(f"/v2/paths/{path}/progress", headers=prof, params={"publication_id": publication}).status_code == 403
    cohort = f"/v2/studio/paths/{path}/steps/{step}/attempts/{aid}"
    pre = len(requests)
    assert client.get(cohort, headers=prof, params={"publication_id": publication}).json()["attempt"]["id"] == aid
    assert len(requests) == pre + 1
    assert client.get(cohort, headers=other_prof, params={"publication_id": publication}).status_code == 404

    enrolled.remove(learner)
    assert client.get(url, headers=learner_headers).status_code == 404
    assert client.post(url + "/join", headers=learner_headers).status_code == 404
    assert client.post(url + "/end", headers=peer_headers, json={"reason": "ended_by_student"}).status_code == 404
    assert client.post(url + "/end", headers=learner_headers, json={"reason": "ended_by_student"}).json()["id"] == aid
    assert requests[-1]["allow_pending_end"] is True
    assert client.get(url, headers=learner_headers).status_code == 404
    assert client.post(url + "/review/retry", headers=prof).status_code == 200

    monkeypatch.setattr(cases_client, "_request", lambda *_: result(401, error("service_unauthorized")))
    assert client.get(url, headers=prof).status_code == 503
    monkeypatch.setattr(cases_client, "_request", lambda *_: result(200, {}))
    failed_closed = client.get(url, headers=learner_headers)
    assert failed_closed.status_code == 503 and failed_closed.headers["retry-after"] == "3"

    def missing_trust_store(*args):
        raise FileNotFoundError("fictional-trust-store")

    monkeypatch.setattr(cases_client, "_request", missing_trust_store)
    unusable_tls = client.get(url, headers=learner_headers)
    assert unusable_tls.status_code == 503 and unusable_tls.headers["retry-after"] == "3"
    assert unusable_tls.json()["error"]["code"] == "authorization_unavailable"
    assert "fictional-trust-store" not in unusable_tls.text
    monkeypatch.setattr(cases_client, "_request", lambda *_: result(401, error("unauthorized")))
    assert client.get(url, headers=learner_headers).status_code == 401
