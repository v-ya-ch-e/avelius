"""Fictional post-release encounter, executed inside the candidate Encounters image."""
import base64
import json
import signal
import sys
import time
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from websockets.sync.client import connect

PATH = str(UUID(int=1000))
CHARACTERS = [str(UUID(int=1011)), str(UUID(int=1012))]
CASES = "http://cases:8000"
ENCOUNTERS = "http://encounters:8000"
MARKERS = ("ACTOR_PRIVATE_V2", "EXAM_PRIVATE_V2")


def token(role):
    now = datetime.now(UTC)
    claims = dict(sub="release-fixture-" + role, role=role, case_ids=[], path_ids=[PATH],
                  character_ids=CHARACTERS, iss="avelius-team", aud="avelius-api",
                  iat=now, exp=now + timedelta(minutes=5))
    return jwt.encode(claims, Ed25519PrivateKey.from_private_bytes(bytes(range(32))), algorithm="EdDSA")


def request(client, method, url, role_token, *, start_key=None, **kwargs):
    headers = {"Authorization": "Bearer " + role_token}
    if start_key:
        headers["Idempotency-Key"] = start_key
    response = client.request(method, url, headers=headers, **kwargs)
    response.raise_for_status()
    return response.json()


def frame(ws):
    raw = ws.recv(timeout=6)
    if any(marker in raw for marker in MARKERS):
        raise ValueError("A private fixture marker reached the media client")
    return json.loads(raw)


def play_turn(ws):
    audio_samples = 0
    while True:
        event = frame(ws)
        if event["type"] == "audio":
            audio_samples += len(base64.b64decode(event["pcm"], validate=True)) // 2
        if event["type"] == "audio_end":
            assert event["samples"] == audio_samples > 0
            ws.send(json.dumps(dict(type="played", turn_id=event["turn_id"], samples=audio_samples)))
            ws.send('{"type":"ping"}')
            while frame(ws)["type"] != "pong":
                pass
            return


def prove(client):
    teacher, learner = token("educator"), token("learner")
    studio = f"{CASES}/v2/studio/paths/{PATH}"
    draft = request(client, "GET", studio + "/draft", teacher)
    publication = request(client, "POST", studio + "/publications", teacher,
                          json=dict(draft_revision=draft["draft_revision"]))["publication_id"]
    path = request(client, "GET", f"{CASES}/v2/paths/{PATH}", learner)
    step = path["steps"][0]["step_id"]
    brief = request(client, "GET", f"{CASES}/v2/paths/{PATH}/steps/{step}/brief", learner,
                    params=dict(publication_id=publication))
    assert brief["mode"] == "practice" and brief["patient_name"] == "Mara Weber"
    key = str(uuid4())
    start = dict(path_id=PATH, step_id=step, expected_publication_id=brief["publication_id"])
    attempt = request(client, "POST", ENCOUNTERS + "/v2/attempts", learner, start_key=key, json=start)
    aid = attempt["id"]
    call = f"{ENCOUNTERS}/v2/attempts/{aid}"
    admission = request(client, "POST", call + "/join", learner)
    with connect("ws://encounters:8000" + admission["media_path"], subprotocols=["avelius.media.v2"],
                 proxy=None, open_timeout=5, close_timeout=2) as ws:
        ws.send(json.dumps(dict(type="admit", ticket=admission["ticket"])))
        assert frame(ws)["type"] == "ready"
        play_turn(ws)
        ws.send(json.dumps(dict(type="audio", seq=0, pcm="AAA=")))
        play_turn(ws)
        for _ in range(2):
            ended = request(client, "POST", call + "/end", learner, json=dict(reason="ended_by_student"))
            assert ended["id"] == aid and ended["phase"] == "ended"
    for _ in range(80):
        detail = request(client, "GET", call, learner)
        if detail["attempt"]["review_status"] == "available" and detail["attempt"]["closure"] == "confirmed":
            break
        time.sleep(0.25)
    assert detail["review"] and detail["review"]["objectives"]
    revision = detail["review"]["transcript_revision"]
    assert detail["attempt"]["transcript_revision"] == revision
    turns = request(client, "GET", call + "/transcript", learner, params=dict(revision=revision))["turns"]
    heard = {turn["id"]: turn["text"] for turn in turns}
    evidence = [e for objective in detail["review"]["objectives"] for e in objective["evidence"]]
    assert evidence and all(item["quote"] in heard[item["turn_id"]] for item in evidence)
    cohort = f"{ENCOUNTERS}/v2/studio/paths/{PATH}/steps/{step}"
    params = dict(publication_id=publication)
    stats = request(client, "GET", cohort + "/stats", teacher, params=params)
    inspection = request(client, "GET", cohort + f"/attempts/{aid}", teacher, params=params)
    assert stats["attempt_count"] == 1 and stats["ended_by_student"] == 1
    assert inspection["attempt"] == detail["attempt"] and inspection["review"] == detail["review"]
    assert inspection["pin"]["publication_id"] == publication and inspection["pin"]["step_id"] == step
    print(json.dumps(dict(fixture="passed", publication_id=publication, attempt_id=aid, revision=revision)))


if __name__ == "__main__":
    signal.alarm(90)
    try:
        with httpx.Client(timeout=5, trust_env=False) as http:
            prove(http)
    except Exception as error:
        # Keep signed tokens, provider events and transcript contents out of release logs.
        print(f"Fixture encounter failed ({type(error).__name__}).", file=sys.stderr)
        sys.exit(1)
