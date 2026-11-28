import socket
import ssl
import subprocess
import sys
import threading
import time
from pathlib import Path
from uuid import UUID

import httpx
import jwt
import pytest
import trustme
import uvicorn
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from avelius_contracts.access import Claims, SafeError, adapter_auth, educator, install, learner, require_case, service_auth
from avelius_contracts.models import Wire
from avelius_contracts.keys import FIXTURE_PUBLIC
from app.main import app

CASE = UUID(int=1)
SIGNER = Path(__file__).resolve().parents[2] / "tools" / "demo_token.py"
FIXTURE_KEY = Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
probe = FastAPI()
install(probe)


class Input(Wire):
    name: str


@probe.post("/case/{case_id}/{owner}")
def scoped(case_id: UUID, owner: str, payload: Input, claims: Claims = Depends(learner)):
    require_case(claims, case_id)
    if owner != claims.sub:
        raise SafeError(404, "not_found", "Resource not found.")
    return {"display_name": payload.name}


@probe.get("/studio", dependencies=[Depends(educator)])
def studio():
    return {}


@probe.get("/service", dependencies=[Depends(service_auth)])
@probe.get("/adapter", dependencies=[Depends(adapter_auth)])
def private():
    return {}


@probe.get("/error/{status}")
def error_route(status: int):
    if status == 429:
        raise SafeError(429, "rate_limited", "Try again later.", retry_after=5)
    if status == 409:
        raise SafeError(409, "stale_draft", "Reload the saved draft.", current_revision=8)
    raise RuntimeError("fictional-private-log-sentinel")


@pytest.fixture(scope="module")
def signed():
    result = subprocess.run([sys.executable, str(SIGNER), "--fixture", "--subject", "visitor",
                             "--case", str(CASE), "--role", "learner"],
                            capture_output=True, check=True, text=True)
    return result.stdout.strip()


def headers(token):
    return {"Authorization": "Bearer " + token}


@pytest.mark.parametrize("change", ["missing", "expired", "issuer", "audience", "signature", "role"])
def test_invalid_claims(signed, change):
    claims = jwt.decode(signed, options={"verify_signature": False})
    changes = {"expired": {"exp": 0}, "issuer": {"iss": "stranger"}, "audience": {"aud": "elsewhere"},
               "role": {"role": "admin"}}
    claims.update(changes.get(change, {}))
    key = Ed25519PrivateKey.generate() if change == "signature" else FIXTURE_KEY
    token = jwt.encode(claims, key, algorithm="EdDSA")
    r = TestClient(probe).post(f"/case/{CASE}/visitor", json={"name": "Mara"},
                               headers={} if change == "missing" else headers(token))
    assert r.status_code == 401 and r.json()["error"]["code"] == "unauthorized"


def test_subject_role_scope_and_private_boundaries(signed):
    client = TestClient(probe)
    args = {"json": {"name": "Zoë"}, "headers": headers(signed)}
    path = f"/case/{CASE}/visitor"
    ok = client.post(path, **args)
    assert ok.json() == {"display_name": "Zoë"} and b"Zo\xc3\xab" in ok.content
    assert ok.headers["cache-control"] == "no-store"
    other = jwt.decode(signed, options={"verify_signature": False})
    other.update(iat=int(time.time())-2)
    assert client.post(path, json=args["json"], headers=headers(jwt.encode(other, FIXTURE_KEY, algorithm="EdDSA"))).status_code == 200
    assert client.post(f"/case/{UUID(int=2)}/visitor", **args).status_code == 404
    assert client.post(f"/case/{CASE}/peer", **args).status_code == 404
    assert client.get("/studio", headers=headers(signed)).status_code == 403
    for route, credential in [("/service","local-service-aaaaaaaaaaaaaaaaaaaaaaaa"),("/adapter","local-adapter-aaaaaaaaaaaaaaaaaaaaaaaa")]:
        assert client.get(route, headers=headers(signed)).status_code == 401
        assert client.get(route, headers=headers(credential)).status_code == 200
        assert client.post(path, json=args["json"], headers=headers(credential)).status_code == 401


def test_safe_responses(signed):
    client = TestClient(probe)
    invalid = client.post(f"/case/{CASE}/visitor", json={"name": "Zoë", "sub/role": "educator"}, headers=headers(signed))
    assert invalid.status_code == 422
    assert invalid.json()["error"]["fields"][0]["path"] == "/sub~1role"
    for status in (409, 429, 503):
        result = client.get(f"/error/{status}")
        assert result.status_code == status and "sentinel" not in result.text
        assert ("current_revision" in result.json()["error"]) == (status == 409)
        assert result.headers.get("retry-after") == ("5" if status == 429 else None)
    assert TestClient(app).get("/missing").json()["error"]["code"] == "not_found"


def test_real_tls_transport(tmp_path, monkeypatch, signed):
    monkeypatch.setenv("LOCAL_HTTP", "0")
    monkeypatch.setenv("DEMO_PUBLIC_KEY", FIXTURE_PUBLIC)
    path = f"/case/{CASE}/visitor"
    assert TestClient(probe).post(path, headers=headers(signed), json={"name": "test"}).status_code == 403
    ca = trustme.CA()
    leaf = ca.issue_cert("localhost")
    cert, key = tmp_path/"cert.pem", tmp_path/"key.pem"
    leaf.cert_chain_pems[0].write_to_path(cert)
    leaf.private_key_pem.write_to_path(key)
    context = ssl.create_default_context()
    ca.configure_trust(context)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(probe, ssl_certfile=str(cert), ssl_keyfile=str(key), log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(0.01)
            assert server.started
            url = f"https://localhost:{sock.getsockname()[1]}" + path
            with httpx.Client(verify=context, trust_env=False) as client:
                assert client.post(url, headers=headers(signed), json={"name": "test"}).status_code == 200
        finally:
            server.should_exit = True
            thread.join(timeout=5)
