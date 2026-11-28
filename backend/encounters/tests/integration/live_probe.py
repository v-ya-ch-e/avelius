"""Manually invoked, bounded provider smoke with synthetic speech and disposable data."""
import audioop
import base64
import io
import json
import os
import re
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
from tempfile import TemporaryDirectory
import time
import wave

import httpx

from .harness import BACKEND, Stack, wait_for
from .path_client import PATH, STEPS, WIRE_KEYS, private_free, proxied_path

VOICE = "gpt-live-1.1"
LIVE_PROFILE = dict(line.split("=", 1) for line in
                    (BACKEND.parent / "deploy/production-live.env").read_text(encoding="utf-8").splitlines())
REVIEW_POLICY = LIVE_PROFILE["AVELIUS_REVIEWER_POLICY_VERSION"]
REVIEW = REVIEW_POLICY.split("/", 1)[1]


def configure(stack):
    services = stack.config["services"]
    voice_version = "live-en-v1/" + VOICE
    services["cases"]["environment"].update(
        AVELIUS_PROVIDER_CONFIG_VERSION=voice_version, AVELIUS_REVIEWER_POLICY_VERSION=REVIEW_POLICY,
        AVELIUS_REVIEW_MODELS=REVIEW)
    services["encounters"]["environment"].update(
        AVELIUS_PROVIDER_CONFIG_VERSION=voice_version, AVELIUS_VOICE_MODE="openai", OPENAI_REALTIME_MODEL=VOICE,
        OPENAI_REALTIME_API_KEY="${OPENAI_REALTIME_API_KEY:?}",
        AVELIUS_OPENAI_RETENTION_VERIFIED="1", AVELIUS_OPENAI_PROJECT_VERIFIED="1",
        AVELIUS_VOICE_MAX_SECONDS="55", AVELIUS_VOICE_DAILY_CALLS="1",
        MAX_GLOBAL_CALLS="1", MAX_SIMULTANEOUS_CALLS="1", MAX_JOINS_PER_MINUTE="1")
    services["worker"]["environment"].update(
        AVELIUS_REVIEW_MODE="openai", OPENAI_REVIEW_API_KEY="${OPENAI_REVIEW_API_KEY:?}",
        AVELIUS_REVIEW_MODELS=REVIEW, AVELIUS_OPENAI_PROJECT_VERIFIED="1",
        AVELIUS_REVIEW_DAILY_REQUESTS="4", AVELIUS_OBSERVATIONS_PER_CALL="0")


def synthesize(words):
    audio = subprocess.check_output(["espeak", "--stdout", "-v", "en-us", "-s", "155", words])
    with wave.open(io.BytesIO(audio)) as wav:
        assert wav.getnchannels() == 1 and wav.getsampwidth() == 2
        pcm, _ = audioop.ratecv(wav.readframes(wav.getnframes()), 2, 1, wav.getframerate(), 24000, None)
        return pcm


def exercise(p):
    # The client simulates playout with a 24 kHz sample clock. No sound leaves a physical speaker.
    print("Publishing the isolated practice path.", flush=True)
    _, publication = p.publish()
    attempt = p.start(0, publication)
    aid = attempt["id"]
    call = f"/v2/attempts/{aid}"
    admission = p.stack.e("POST", call + "/join", auth=p.learner).json()
    silence = bytes(48000)
    speech = silence * 5 + synthesize("Could you walk me through a typical morning and your medication routine?")
    speech += silence * 7 + synthesize("What changes on a busy day?") + silence * 10
    received, finished, play_at = {}, {}, {}
    caps = set()
    try:
        with p.socket(admission["media_path"]) as ws:
            ws.send(json.dumps({"type":"admit","ticket":admission["ticket"]}))
            assert json.loads(ws.recv(timeout=22))["type"] == "ready"
            print("Live provider ready. Starting simulated microphone and playout.", flush=True)
            started, next_packet, seq = time.monotonic(), 0.0, 0
            while time.monotonic() - started < 46:
                now = time.monotonic()
                if now >= next_packet and seq * 2400 < len(speech):
                    pcm = speech[seq*2400:(seq+1)*2400]
                    ws.send(json.dumps({"type":"audio","seq":seq,"pcm":base64.b64encode(pcm).decode()}))
                    seq += 1
                    next_packet = started + seq * .05
                for turn in list(finished):
                    if now >= play_at[turn]:
                        ws.send(json.dumps({"type":"played","turn_id":turn,"samples":finished.pop(turn)}))
                if seq * 2400 >= len(speech) and not finished and caps == {"patient","student"}:
                    break
                try:
                    raw = ws.recv(timeout=.02)
                except TimeoutError:
                    continue
                frame = json.loads(raw)
                assert set(frame) == WIRE_KEYS[frame["type"]]
                private_free(frame)
                turn = frame.get("turn_id")
                if frame["type"] == "audio":
                    samples = len(base64.b64decode(frame["pcm"], validate=True)) // 2
                    assert frame["offset_samples"] == received.get(turn, 0)
                    received[turn] = frame["offset_samples"] + samples
                    play_at[turn] = max(now, play_at.get(turn, now)) + samples / 24000
                elif frame["type"] == "audio_end":
                    assert frame["samples"] == received[turn] > 0
                    finished[turn] = received[turn]
                elif frame["type"] == "stop":
                    finished.pop(turn, None)
                    ws.send(json.dumps({"type":"cutoff","turn_id":turn,"samples":0}))
                elif frame["type"] == "caption":
                    caps.add(frame["speaker"])
            assert received and caps == {"patient","student"}, "Missing audio or corroborated captions"
            p.stack.e("POST", call + "/end", auth=p.learner, json={"reason":"ended_by_student"})
    finally:
        p.stack.e("POST", call + "/end", auth=p.learner, json={"reason":"ended_by_student"})
    print("Call ended. Waiting for confirmed closure and the reviewed revision.", flush=True)
    previous = None
    def status():
        nonlocal previous
        detail = p.detail(aid)
        attempt = detail["attempt"]
        current = tuple(attempt[key] for key in ("closure", "transcript_status", "review_status", "review_reason"))
        if current != previous:
            print("Attempt status (closure, transcript, review, reason):", *current, flush=True)
            previous = current
        return detail
    detail = wait_for(status, lambda d: d["attempt"]["review_status"] in {"available","failed","unavailable"}
                      and d["attempt"]["closure"] in {"confirmed","unconfirmed"}, timeout=140)
    assert detail["attempt"]["closure"] == "confirmed"
    assert detail["attempt"]["review_status"] == "available", detail["attempt"]["review_reason"]
    rev = detail["review"]["transcript_revision"]
    turns = p.stack.e("GET", call + "/transcript", auth=p.learner, params={"revision":rev}).json()["turns"]
    approved = {t["id"]:t["text"] for t in turns if t["delivery"] in {"captured","played"}}
    evidence = [e for row in detail["review"]["objectives"] for e in row["evidence"]]
    assert evidence and all(e["quote"] in approved[e["turn_id"]] for e in evidence)
    inspection = p.stack.e("GET", f"/v2/studio/paths/{PATH}/steps/{STEPS[0]}/attempts/{aid}",
        auth=p.teacher, params={"publication_id":publication}).json()
    assert inspection["review"] == detail["review"] and detail["attempt"]["transcript_revision"] == rev
    assert inspection["pin"]["reviewer_policy_version"] == REVIEW_POLICY
    print(f"Live {VOICE}, review {REVIEW}, simulated playout, attempt {aid}, revision {rev}, "
          f"{len(evidence)} verified citations, confirmed closure", flush=True)


def review_only():
    from app.assessment import Sample, assess
    from avelius_contracts.examples import example_v2

    os.environ.update(AVELIUS_REVIEW_MODE="openai", AVELIUS_REVIEW_MODELS=REVIEW, AVELIUS_OPENAI_PROJECT_VERIFIED="1")
    words = "Could you walk me through a typical morning and your medication routine?"
    turn = dict(id=str(uuid4()), speaker="student", text=words, start_ms=1000, finality="final",
                delivery="captured", verified_prefix_chars=len(words))
    objectives = example_v2("draft")["steps"][0]["objectives"][:1]
    review = assess(Sample(uuid4(), 1, objectives, [turn], "practice", True,
                           reviewer_policy_version=REVIEW_POLICY))
    assert review["objectives"] and review["objectives"][0]["evidence"]
    print(f"Independent {REVIEW} Responses assessment and citation check passed with fictional text.")


def main():
    if not all(os.getenv(k) for k in ("OPENAI_REALTIME_API_KEY","OPENAI_REVIEW_API_KEY")):
        raise SystemExit("Both scoped provider keys are required.")
    # Metadata is diagnostic. Restricted project keys can disallow model listing.
    for key, model in (("OPENAI_REALTIME_API_KEY", VOICE), ("OPENAI_REVIEW_API_KEY", REVIEW)):
        result = httpx.get("https://api.openai.com/v1/models/" + model,
                           headers={"Authorization":"Bearer " + os.environ[key]}, timeout=10)
        print(f"Model metadata {model}: HTTP {result.status_code}", flush=True)
    with TemporaryDirectory() as tmp:
        stack = Stack(Path(tmp))
        configure(stack)
        with proxied_path(stack, Path(tmp), external_tls=True) as client:
            try:
                exercise(client)
            except Exception:
                logs = stack.compose("logs", "--no-color", "encounters")
                for message in re.findall(r"Live provider check: [a-zA-Z0-9 _()]+", logs):
                    print(message[:130], flush=True)
                raise


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--review-only"]:
            review_only()
        else:
            main()
    except Exception as error:
        # Do not display a message or traceback that could include credentials or private content.
        raise SystemExit("Paid backend smoke failed (" + type(error).__name__ + ").") from None
