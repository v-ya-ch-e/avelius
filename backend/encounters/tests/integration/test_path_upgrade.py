"""Rehearse a binary upgrade and rollback against one populated, disposable PostgreSQL volume."""
import json
import os
from pathlib import Path
import subprocess
from uuid import uuid4

from .harness import Stack, wait_for

BASELINE = "dc364c4b4217e1d03afc0819b507afb18815acdc"
SERVICES = ("cases", "encounters", "worker")


def baseline_images(stack):
    """CI checks out this SHA separately. Local rehearsals can use the previously built pair."""
    tags = {svc: f"av2-baseline-{svc}:{BASELINE[:7]}" for svc in ("cases", "encounters")}
    source = os.getenv("AVELIUS_ROLLBACK_SOURCE")
    if source:
        checkout = Path(source).resolve()
        head = subprocess.check_output(["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip()
        assert head == BASELINE, "Rollback checkout must match the pinned historical release"
        for svc, tag in tags.items():
            command = ["docker", "build", "--tag", tag, "--file", str(checkout / "backend" / svc / "Dockerfile")]
            ca = stack.config.get("secrets", {}).get("build_ca", {}).get("file")
            if ca:
                command.extend(["--secret", f"id=build_ca,src={ca}"])
            subprocess.run([*command, str(checkout / "backend")], check=True, timeout=420)
    for tag in tags.values():
        subprocess.run(["docker", "image", "inspect", tag], check=True, capture_output=True, timeout=15)
    return tags


def set_images(stack, images, *, legacy=False, admissions=False):
    for service in SERVICES:
        stack.config["services"][service]["image"] = images["encounters" if service == "worker" else service]
    api = stack.config["services"]["encounters"]
    api["environment"]["AVELIUS_V2_ADMISSIONS"] = "1" if admissions else "0"
    if legacy:
        # The earlier uvicorn image predates the path socket driver.
        api["command"] = ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
    else:
        api.pop("command", None)
    stack.override.write_text(json.dumps(stack.config))


def verify_running_images(stack, images):
    ids = {}
    for service in SERVICES:
        image = images["encounters" if service == "worker" else service]
        expected = subprocess.check_output(["docker", "image", "inspect", "--format", "{{.Id}}", image],
                                           text=True).strip()
        container = stack.compose("ps", "-q", service).strip()
        running = subprocess.check_output(["docker", "inspect", "--format", "{{.Image}}", container],
                                          text=True).strip()
        assert running == expected
        ids[service] = running
    return ids


def old_call(stack, publication):
    attempt = stack.attempt(publication)["id"]
    stack.join(attempt)
    return attempt, stack.connect(attempt)


def finish_legacy(stack, attempt, cid):
    words = "What does a typical week look like for you?"
    answer = stack.speak(cid, "week", words)
    stack.end(attempt)
    stack.webhook(stack.final(cid, 1, [("week", "user", words, None), ("week:reply", "agent", answer, answer)]))


def legacy_history(stack):
    draft = stack.studio()
    draft["draft"]["lesson"]["title"] = "Educator's saved medication interview"
    saved = stack.save(draft["draft_revision"], draft["draft"])
    publication = stack.publish(saved["draft_revision"])["version_id"]
    historical, cid = old_call(stack, publication)
    finish_legacy(stack, historical, cid)
    detail = wait_for(lambda: stack.detail(historical), lambda d: d["attempt"]["review_status"] == "available")
    transcript = stack.transcript(historical, detail["review"]["transcript_revision"])
    assert transcript["turns"] and detail["review"]["objectives"]

    active, active_cid = old_call(stack, publication)
    queued, queued_cid = old_call(stack, publication)
    stack.compose("stop", "worker")
    finish_legacy(stack, queued, queued_cid)
    assert stack.scalar("SELECT count(*) FROM jobs WHERE attempt_id=%s AND kind='review'", (queued,)) == 1
    return dict(publication=publication, historical=historical, detail=detail, transcript=transcript,
                draft=stack.studio(), active=active, active_cid=active_cid, queued=queued)


def check_legacy(stack, old):
    assert stack.studio() == old["draft"]
    assert stack.practice()["version_id"] == old["publication"]
    assert stack.detail(old["historical"]) == old["detail"]
    assert stack.transcript(old["historical"]) == old["transcript"]


def migrate_candidate(stack):
    heads = {}
    for service in ("cases", "encounters"):
        stack.compose("run", "--rm", "--no-deps", service, "alembic", "upgrade", "head")
        head = stack.compose("run", "--rm", "--no-deps", service, "alembic", "heads").strip().splitlines()
        assert len(head) == 1
        version = head[0].split()[0]
        with stack.db(service) as db:
            assert db.execute("SELECT version_num FROM alembic_version").fetchall() == [(version,)]
        heads[service] = version
    stack.compose("run", "--rm", "--no-deps", "cases", "python", "-m", "app.seed")
    return heads


def parked_job(stack, attempt):
    with stack.db() as conn:
        return conn.execute("""SELECT revision, tries, lease_id FROM path_jobs
                               WHERE attempt_id=%s AND kind='review' ORDER BY revision""", (attempt,)).fetchall()


def test_restore_prior_images_and_resume_current_queue(tmp_path):
    from .path_client import PathClient

    stack = Stack(tmp_path)
    try:
        candidates = {s: stack.config["services"][s]["image"] for s in ("cases", "encounters")}
        if not stack.use_candidates:
            stack.compose("build", "cases", "encounters", timeout=420)
        baseline = baseline_images(stack)
        set_images(stack, baseline, legacy=True)
        stack.use_candidates = True
        stack.start()
        verify_running_images(stack, baseline)
        old = legacy_history(stack)
        set_images(stack, candidates)
        heads = migrate_candidate(stack)
        # The original API binaries can read the additive schema before replacement.
        check_legacy(stack, old)
        stack.up_ready(*SERVICES, options=("--no-deps",))
        check_legacy(stack, old)
        assert stack.detail(old["active"])["attempt"]["phase"] == "active"
        assert stack.scalar("SELECT provider_conversation_id FROM attempts WHERE id=%s", (old["active"],)) == old["active_cid"]
        finish_legacy(stack, old["active"], old["active_cid"])
        for attempt in (old["active"], old["queued"]):
            wait_for(lambda: stack.detail(attempt), lambda d: d["attempt"]["review_status"] == "available")
        assert stack.scalar("SELECT count(*) FROM path_attempts") == 0
        assert stack.scalar("SELECT count(*) FROM path_publications", role="cases") == 0

        client = PathClient(stack)
        _, publication = client.publish()
        set_images(stack, candidates, admissions=True)
        stack.up_ready("encounters", options=("--no-deps",))
        key = str(uuid4())
        attempt = client.start(0, publication, key=key)
        stack.compose("stop", "worker")
        client.call(attempt, 1, wait_review=False)
        attempt_id = attempt["id"]
        queued = parked_job(stack, attempt_id)
        assert len(queued) == 1 and queued[0][1:] == (0, None)

        # Park admissions first and keep the current schema and source rows in place.
        set_images(stack, candidates)
        stack.up_ready("encounters", options=("--no-deps",))
        stack.e("POST", "/v2/attempts", auth=client.learner, headers={"Idempotency-Key": str(uuid4())}, expect=503,
                json={"path_id": attempt["path_id"], "step_id": attempt["step_id"], "expected_publication_id": publication})
        frozen = stack.e("GET", f"/v2/attempts/{attempt_id}/transcript", auth=client.learner).json()
        assert frozen["revision"] == queued[0][0] and frozen["turns"]
        set_images(stack, baseline, legacy=True)
        stack.up_ready(*SERVICES, options=("--no-deps",))
        check_legacy(stack, old)
        verify_running_images(stack, baseline)
        # Exercise an old worker on a real old job while a v2 job remains parked.
        legacy, cid = old_call(stack, old["publication"])
        finish_legacy(stack, legacy, cid)
        wait_for(lambda: stack.detail(legacy), lambda d: d["attempt"]["review_status"] == "available")
        assert parked_job(stack, attempt_id) == queued

        set_images(stack, candidates, admissions=True)
        stack.up_ready(*SERVICES, options=("--no-deps",))
        ids = verify_running_images(stack, candidates)
        assert client.start(0, publication, key=key)["id"] == attempt_id
        completed = wait_for(lambda: stack.e("GET", f"/v2/attempts/{attempt_id}", auth=client.learner).json(),
                             lambda d: d["attempt"]["review_status"] == "available")
        assert completed["review"]["transcript_revision"] == frozen["revision"]
        assert stack.e("GET", f"/v2/attempts/{attempt_id}/transcript", auth=client.learner).json() == frozen
        assert stack.scalar("SELECT count(*) FROM path_attempts") == 1 and parked_job(stack, attempt_id) == []
        assert stack.scalar("SELECT count(*) FROM path_reviews WHERE attempt_id=%s", (attempt_id,)) == 1
        check_legacy(stack, old)
        print("Q3_UPGRADE_FIXTURE " + json.dumps({"baseline": BASELINE[:7], "heads": heads, "image_ids": ids,
                                                  "v1_attempt": old["historical"], "v2_attempt": attempt_id,
                                                  "v2_revision": frozen["revision"]}))
    finally:
        stack.close()
