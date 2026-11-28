"""Black-box helpers for the isolated Compose fixture. All participant data is fictional."""
import hashlib
import hmac
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import time
from uuid import UUID, uuid4

import httpx
import psycopg

BACKEND = Path(__file__).resolve().parents[3]
CASE_ID = "00000000-0000-0000-0000-000000000001"
FOREIGN_CASE = "00000000-0000-0000-0000-000000000099"
SERVICE = "qa-service-" + "s" * 36
ADAPTER = "qa-adapter-" + "a" * 36
WEBHOOK = "qa-webhook-" + "w" * 36


def free_ports(count):
    sockets = []
    try:
        for _ in range(count):
            listener = socket.socket()
            listener.bind(("127.0.0.1", 0))
            sockets.append(listener)
        return [listener.getsockname()[1] for listener in sockets]
    finally:
        for listener in sockets:
            listener.close()


def wait_for(read, ready, timeout=95):
    deadline = time.monotonic() + timeout
    while True:
        result = read()
        if ready(result):
            return result
        if time.monotonic() >= deadline:
            attempt = result.get("attempt", {}) if isinstance(result, dict) else {}
            state = {key: attempt.get(key) for key in ("id", "phase", "outcome", "transcript_revision",
                                                        "transcript_status", "review_status") if key in attempt}
            observed = result if isinstance(result, bool) else state
            raise AssertionError(f"Timed out waiting for durable fixture state (observed {observed})")
        time.sleep(0.2)


def token(subject, role="learner", case_id=CASE_ID):
    return subprocess.check_output([
        sys.executable, str(BACKEND / "tools/demo_token.py"), "--fixture",
        "--subject", subject, "--role", role, "--case", case_id,
    ], text=True).strip()


class Stack:
    def __init__(self, temp):
        self.name = "aveliusqa" + uuid4().hex[:12]
        cases_port, encounters_port, self.db_port = free_ports(3)
        self.env = dict(os.environ, CASES_PORT=str(cases_port),
                        ENCOUNTERS_PORT=str(encounters_port), POSTGRES_PORT=str(self.db_port))
        self.urls = {"cases": f"http://127.0.0.1:{cases_port}",
                     "encounters": f"http://127.0.0.1:{encounters_port}"}
        self.override = temp / "services.json"
        self.config = {
            "services": {
                "cases": {"image": f"{self.name}-cases",
                          "environment": {"ADAPTER_MODE": "fixture", "SERVICE_TOKEN": SERVICE}},
                "encounters": {"image": f"{self.name}-encounters",
                               "environment": {"SERVICE_TOKEN": SERVICE, "ADAPTER_TOKEN": ADAPTER,
                                               "WEBHOOK_SECRET": WEBHOOK}},
                "worker": {"image": f"{self.name}-encounters",
                           "environment": {"SERVICE_TOKEN": SERVICE, "ADAPTER_TOKEN": ADAPTER,
                                           "WEBHOOK_SECRET": WEBHOOK}},
            }
        }
        for name in ["worker", "encounters"]:
            self.config["services"][name]["environment"].update({
                "FINALIZE_WAIT_SECONDS": "2", "IDLE_TIMEOUT_SECONDS": "300",
                "MAX_JOINS_PER_MINUTE": "24", "JOIN_DEADLINE_SECONDS": "120",
            })
        ca = os.environ.get("AVELIUS_BUILD_CA") or ssl.get_default_verify_paths().cafile
        if ca:
            self.config["secrets"] = {"build_ca": {"file": ca}}
            for svc in ["cases", "encounters"]:
                self.config["services"][svc]["build"] = {"secrets": ["build_ca"]}
        self.use_candidates = bool(os.getenv("AVELIUS_CASES_IMAGE") and os.getenv("AVELIUS_ENCOUNTERS_IMAGE"))
        if self.use_candidates:
            for service in ("cases", "encounters", "worker"):
                key = "AVELIUS_CASES_IMAGE" if service == "cases" else "AVELIUS_ENCOUNTERS_IMAGE"
                self.config["services"][service]["image"] = os.environ[key]
        self.override.write_text(json.dumps(self.config))
        self.http = httpx.Client(trust_env=False, timeout=12)
        self.connected_at = {}
        self.offsets = {}

    def compose(self, *command, timeout=120):
        args = ["docker", "compose", "-p", self.name, "-f", str(BACKEND / "compose.yaml"),
                "-f", str(self.override), *command]
        run = subprocess.run(args, env=self.env, capture_output=True, text=True, timeout=timeout)
        if run.returncode:
            raise AssertionError(f"Compose {command[0]} failed: {run.stderr[-1800:]}")
        return run.stdout

    def up_ready(self, *services, options=()):
        self.compose("up", "-d", "--no-build", *options, *services)
        expected = {service: ("running", "healthy") for service in services}
        deadline = time.monotonic() + 120
        while True:
            rows = self.compose("ps", "--all", "--format", "{{.Service}} {{.State}} {{.Health}}", *services)
            observed = {}
            for line in rows.splitlines():
                name, state, *health = line.split()
                observed[name] = (state, " ".join(health))
            if observed == expected:
                return
            if time.monotonic() >= deadline or any(
                    state in {"dead", "exited"} or health == "unhealthy" for state, health in observed.values()):
                raise AssertionError(f"Fixture did not become healthy: {observed}, expected {expected}")
            time.sleep(0.5)

    def start(self):
        build_services = ("postgres",) if self.use_candidates else ("postgres", "cases", "encounters")
        self.compose("build", *build_services, timeout=420)
        self.up_ready("postgres")
        for service in ["cases", "encounters"]:
            self.compose("run", "--rm", "--no-deps", service, "alembic", "upgrade", "head")
        self.compose("run", "--rm", "--no-deps", "cases", "python", "-m", "app.seed")
        self.up_ready("cases", "encounters", "worker")
        self.learner = token("learner-one")
        self.peer = token("learner-two")
        self.teacher = token("educator-one", "educator")
        self.foreign = token("educator-other", "educator", FOREIGN_CASE)

    def close(self):
        self.http.close()
        self.compose("down", "-v", "--remove-orphans")
        # Remove only this run's tags; other local projects may share the PostgreSQL image.
        for service in ["cases", "encounters", "postgres"]:
            subprocess.run(["docker", "image", "rm", f"{self.name}-{service}"],
                           capture_output=True, timeout=30)

    def set_worker(self, **environment):
        config = self.config["services"]["worker"]["environment"]
        for name, value in environment.items():
            if value is None:
                config.pop(name, None)
            else:
                config[name] = str(value)
        self.override.write_text(json.dumps(self.config))
        self.compose("rm", "--stop", "--force", "worker")
        self.up_ready("worker", options=("--no-deps",))

    def db(self, role="encounters"):
        return psycopg.connect(host="127.0.0.1", port=self.db_port, dbname="avelius",
                               user=role, password=f"{role}_local", connect_timeout=5)

    def scalar(self, sql, params=(), *, role="encounters"):
        with self.db(role) as conn:
            return conn.execute(sql, params).fetchone()[0]

    def call(self, service, method, path, *, auth=None, expect=200, **kwargs):
        __tracebackhide__ = True  # HTTP request arguments can contain credential values.
        headers = kwargs.pop("headers", {}).copy()
        if auth:
            headers["Authorization"] = "Bearer " + auth
        response = self.http.request(method, self.urls[service] + path, headers=headers, **kwargs)
        accepted = (expect,) if isinstance(expect, int) else expect
        if response.status_code not in accepted:
            # Report the public error code; keep credentials, utterances, and drafts out of diagnostics.
            try:
                code = response.json().get("error", {}).get("code")
            except ValueError:
                code = None
            raise AssertionError(f"{method} {path} -> {response.status_code} ({code}); expected {accepted}")
        return response

    def c(self, method, path, **kwargs):
        __tracebackhide__ = True
        return self.call("cases", method, path, **kwargs)

    def e(self, method, path, **kwargs):
        __tracebackhide__ = True
        return self.call("encounters", method, path, **kwargs)

    def studio(self):
        return self.c("GET", "/v1/studio/case", auth=self.teacher).json()

    def save(self, revision, draft, *, expect=200):
        return self.c("PUT", f"/v1/studio/cases/{CASE_ID}/draft", auth=self.teacher, expect=expect,
                      json={"base_revision": revision, "draft": draft}).json()

    def publish(self, revision, *, expect=201):
        return self.c("POST", f"/v1/studio/cases/{CASE_ID}/publications", auth=self.teacher,
                      expect=expect, json={"draft_revision": revision}).json()

    def practice(self):
        return self.c("GET", "/v1/practice", auth=self.learner).json()["brief"]

    def attempt(self, version, *, key=None, expect=201, auth=None):
        return self.e("POST", "/v1/attempts", auth=auth or self.learner,
                      headers={"Idempotency-Key": str(key or uuid4())}, expect=expect,
                      json={"case_id": CASE_ID, "expected_version_id": version}).json()

    def preview(self, revision):
        return self.e("POST", f"/v1/studio/cases/{CASE_ID}/previews", auth=self.teacher, expect=201,
                      headers={"Idempotency-Key": str(uuid4())}, json={"draft_revision": revision}).json()

    def join(self, attempt_id, *, auth=None):
        return self.e("POST", f"/v1/attempts/{attempt_id}/join",
                      auth=auth or self.learner, json={"client": "web"}).json()

    def events(self, attempt_id, events, *, auth=None):
        return self.e("POST", f"/v1/attempts/{attempt_id}/events", expect=204,
                      auth=auth or self.learner, json={"events": events})

    def connect(self, attempt_id, *, auth=None):
        self.events(attempt_id, [{"event_id": str(uuid4()), "type": "connected", "at_ms": 0,
                                  "data": {}}], auth=auth)
        cid = self.scalar("SELECT provider_conversation_id FROM attempts WHERE id=%s", (attempt_id,))
        self.connected_at[cid] = time.monotonic()
        self.offsets[cid] = {"opening": 0}
        return cid

    def speak(self, conversation_id, key, words, revision=1):
        moment = int(time.monotonic() - self.connected_at[conversation_id])
        self.offsets[conversation_id].setdefault(key, moment)
        self.offsets[conversation_id].setdefault(key + ":reply", moment)
        reply = self.e("POST", "/internal/v1/voice/turn", auth=ADAPTER,
                       json={"conversation_id": conversation_id, "source_turn_key": key,
                             "source_revision": revision, "student_text": words}).json()
        assert set(reply) == {"reply_text"}
        return reply["reply_text"]

    def final(self, conversation, revision, turns):
        payload = final(conversation, revision, turns)
        for (key, *_), entry in zip(turns, payload["data"]["transcript"], strict=True):
            entry["time_in_call_secs"] = self.offsets[conversation][key]
        return payload

    def end(self, attempt_id, reason="ended_by_student", *, auth=None):
        return self.e("POST", f"/v1/attempts/{attempt_id}/end", auth=auth or self.learner,
                      json={"reason": reason}).json()

    def detail(self, attempt_id, *, auth=None):
        return self.e("GET", f"/v1/attempts/{attempt_id}", auth=auth or self.learner).json()

    def transcript(self, attempt_id, revision=None, *, auth=None):
        return self.e("GET", f"/v1/attempts/{attempt_id}/transcript", auth=auth or self.learner,
                      params={} if revision is None else {"revision": revision}).json()

    def stats(self, version):
        return self.e("GET", f"/v1/studio/cases/{CASE_ID}/stats", auth=self.teacher,
                      params={"version_id": version}).json()

    def webhook(self, payload, *, signature=True, expect=200):
        timestamp = str(int(time.time()))
        raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode()
        digest = hmac.new(WEBHOOK.encode(), timestamp.encode() + b"." + raw, hashlib.sha256).hexdigest()
        return self.e("POST", "/webhooks/elevenlabs", expect=expect, content=raw,
                      headers={"Content-Type": "application/json",
                               "ElevenLabs-Signature": f"t={timestamp},v0={digest if signature else '0'*64}"})


def final(conversation, revision, turns):
    # (source key, native role, transcript text, attested played prefix or None).
    return {
        "type": "post_call_transcription", "event_timestamp": int(time.time()),
        "data": {"conversation_id": conversation,
                 "transcript": [{"role": role, "message": words, "time_in_call_secs": 0}
                                for _, role, words, _ in turns],
                 "avelius_fixture": {"revision": revision,
                                     "turn_keys": [key for key, _, _, _ in turns],
                                     "played_prefixes": [prefix for _, _, _, prefix in turns]}},
    }


def assert_uuid(value):
    assert str(UUID(value)) == value
