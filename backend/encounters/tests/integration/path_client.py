"""Fictional path clients using public API and media messages."""
import json
import ssl
from contextlib import contextmanager
from pathlib import Path

import httpx
import trustme
import subprocess
import sys
from uuid import UUID, uuid4

from websockets.sync.client import connect

from .harness import BACKEND, free_ports, wait_for

PATH = str(UUID(int=1000))
STEPS = [str(UUID(int=n)) for n in (1001, 1002, 1003)]
PRIVATE_MARKERS = ("ACTOR_PRIVATE", "EXAM_PRIVATE")
WIRE_KEYS = {
    "ready": {"type", "epoch"}, "audio": {"type", "turn_id", "offset_samples", "pcm"},
    "audio_end": {"type", "turn_id", "samples"}, "caption": {"type", "turn_id", "speaker", "text"},
    "stop": {"type", "turn_id"}, "state": {"type", "state"}, "pong": {"type"},
}


def path_token(subject, role="learner"):
    return subprocess.check_output([sys.executable, str(BACKEND / "tools/demo_token.py"),
        "--fixture", "--role", role, "--subject", subject, "--path", PATH,
        "--character", str(UUID(int=1011)), "--character", str(UUID(int=1012))], text=True).strip()


def private_free(value):
    raw = json.dumps(value)
    assert not any(marker in raw for marker in PRIVATE_MARKERS), "Private marker on learner channel"


class PathClient:
    def __init__(self, stack):
        self.stack = stack
        self.teacher = path_token("path-teacher", "educator")
        self.learner = path_token("path-learner")
        self.peer = path_token("path-peer")
        self.base = "/v2/studio/paths/" + PATH

    def publish(self):
        draft = self.stack.c("GET", self.base + "/draft", auth=self.teacher).json()
        result = self.stack.c("POST", self.base + "/publications", auth=self.teacher,
                              json={"draft_revision": draft["draft_revision"]}, expect=(200, 201)).json()
        return draft, result["publication_id"]

    def learn(self):
        view = self.stack.c("GET", "/v2/paths/" + PATH, auth=self.learner).json()
        private_free(view)
        return view

    def start(self, step_index, publication_id, key=None):
        step = STEPS[step_index]
        brief = self.stack.c("GET", f"/v2/paths/{PATH}/steps/{step}/brief", params={"publication_id": publication_id},
                             auth=self.learner).json()
        private_free(brief)
        attempt = self.stack.e("POST", "/v2/attempts", auth=self.learner, expect=201,
            headers={"Idempotency-Key": str(key or uuid4())},
            json={"path_id": PATH, "step_id": step, "expected_publication_id": brief["publication_id"]}).json()
        assert attempt["patient_name"] == brief["patient_name"]
        private_free(attempt)
        return attempt

    def detail(self, attempt_id):
        return self.stack.e("GET", f"/v2/attempts/{attempt_id}", auth=self.learner).json()

    def socket(self, path, origin=None):
        url = self.stack.urls["encounters"].replace("http", "ws", 1) + path
        return connect(url, origin=origin, subprotocols=["avelius.media.v2"], proxy=None,
                       ssl=getattr(self.stack, "tls_context", None), open_timeout=5, close_timeout=2)

    def call(self, attempt, turns, *, cutoff_at=None, on_active=None, wait_review=True):
        aid = attempt["id"]
        prefix = f"/v2/attempts/{aid}"
        admission = self.stack.e("POST", prefix + "/join", auth=self.learner).json()
        assert self.stack.e("POST", prefix + "/join", auth=self.learner).json() == admission
        def receive(ws):
            frame = json.loads(ws.recv(timeout=8))
            assert set(frame) == WIRE_KEYS[frame["type"]]
            private_free(frame)
            return frame
        with self.socket(admission["media_path"]) as ws:
            ws.send(json.dumps({"type": "admit", "ticket": admission["ticket"]}))
            assert receive(ws)["type"] == "ready"
            for index in range(1 if attempt["mode"] == "replay" else 0, turns + 1):
                if index:
                    ws.send(json.dumps({"type": "audio", "seq": index - 1, "pcm": "AAA="}))
                while True:
                    frame = receive(ws)
                    if frame["type"] == "audio_end":
                        receipt = "cutoff" if index == cutoff_at else "played"
                        ws.send(json.dumps({"type": receipt, "turn_id": frame["turn_id"],
                                            "samples": 0 if receipt == "cutoff" else frame["samples"]}))
                        break
                # Wait until the relay processed this receipt before the next action.
                ws.send(json.dumps({"type": "ping"}))
                while receive(ws)["type"] != "pong":
                    pass
                if index == 0 and on_active:
                    on_active()
            for _ in range(2):
                ended = self.stack.e("POST", prefix + "/end", auth=self.learner,
                                     json={"reason": "ended_by_student"}).json()
                assert ended["id"] == aid and ended["phase"] == "ended"
                private_free(ended)
            while receive(ws)["type"] != "state":
                pass
        if not wait_review:
            return self.detail(aid)
        return wait_for(lambda: self.detail(aid), lambda d: d["attempt"]["review_status"] == "available"
                        and d["attempt"]["closure"] == "confirmed")


@contextmanager
def proxied_path(stack, tmp, *, external_tls=False):
    port, = free_ports(1)
    config = tmp / "Caddyfile"
    # The fixture supplies its own root. Both listeners retain the production route blocks.
    ca = trustme.CA()
    cert = ca.issue_cert("localhost", "www.localhost", "proxy")
    ca.cert_pem.write_to_path(tmp / "root.pem")
    cert.cert_chain_pems[0].write_to_path(tmp / "cert.pem")
    cert.private_key_pem.write_to_path(tmp / "key.pem")
    release = (BACKEND.parent / "deploy/api.Caddyfile").read_text()
    release = release.replace("https://{$PUBLIC_HOST}:8443", "https://proxy:8443")
    release = release.replace("www.{$PUBLIC_HOST} {", "www.{$PUBLIC_HOST} {\n tls /tls/cert.pem /tls/key.pem")
    release = release.replace("https://proxy:8443 {", "https://proxy:8443 {\n tls /tls/cert.pem /tls/key.pem")
    config.write_text(release)
    stack.config["services"]["proxy"] = {
        "image": "caddy@sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0",
        "ports": [f"127.0.0.1:{port}:443"],
        "volumes": [f"{config}:/etc/caddy/Caddyfile:ro", f"{tmp}:/tls:ro"],
        "environment": {"PUBLIC_HOST": "localhost"}}
    if external_tls:
        import certifi
        with (tmp / "root.pem").open("ab") as bundle:
            bundle.write(Path(certifi.where()).read_bytes())
    for name in ("encounters", "worker"):
        service = stack.config["services"][name]
        service["environment"]["CASES_URL"] = "https://proxy:8443"
        # As in production, Caddy terminates TLS and forwards the original WSS scheme.
        if name == "encounters":
            service["environment"]["FORWARDED_ALLOW_IPS"] = "*"
        service["volumes"] = [f"{tmp}/root.pem:/srv/backend/encounters/.venv/lib/python3.12/site-packages/certifi/cacert.pem:ro"]
    stack.override.write_text(json.dumps(stack.config))
    try:
        stack.start()
        stack.compose("up", "-d", "proxy")
        stack.tls_context = ssl.create_default_context(cafile=str(tmp / "root.pem"))
        stack.http.close()
        stack.http = httpx.Client(verify=stack.tls_context, trust_env=False, timeout=10)
        stack.urls = {"cases": f"https://localhost:{port}", "encounters": f"https://localhost:{port}"}
        def proxy_ready():
            try:
                return stack.http.get(stack.urls["cases"]).status_code == 200
            except httpx.TransportError:
                return False
        wait_for(proxy_ready, bool)
        yield PathClient(stack)
        # Inspect the actual buffers printed by the containers without printing them in CI.
        logs = stack.compose("logs", "--no-color", "proxy", "cases", "encounters", "worker")
        for marker in (*PRIVATE_MARKERS, "What does a typical week look like for you?"):
            assert marker not in logs, "Content was written to a routine log"
    finally:
        stack.close()
