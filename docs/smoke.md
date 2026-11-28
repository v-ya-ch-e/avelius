# Encounter smoke and live exercise

From `backend/encounters`, run the HTTP gate and then run the complete loop twice. Each invocation allocates an isolated Compose project with its own ports, PostgreSQL volume, migrations and Mara seed. The services use the locked dependencies, separate database logins and fixture adapters. No ElevenLabs credential is used. A Docker Compose v2 daemon, uv and the development dependencies are required. Set `AVELIUS_BUILD_CA` if package downloads require a custom CA bundle.

```sh
uv sync --frozen
uv run --frozen pytest -q tests/integration/test_http_contracts.py
uv run --frozen pytest -q -s tests/integration/test_encounter_loop.py
uv run --frozen pytest -q -s tests/integration/test_encounter_loop.py
```

Q1 checks access, response projections, the two private Cases contracts, adapter authentication, webhook authentication, the OpenAPI route inventory and isolation after an API outage or container replacement. This fictional body ends the authenticated learner's active attempt through `POST /v1/attempts/{attempt_id}/end`. A repeat returns the terminal attempt.

```json
{"reason":"ended_by_student"}
```

Q2 publishes Reserved, previews a changed draft, and publishes Talkative during a Reserved call. It also finishes a second, interrupted call and a failed start on Reserved. It sends signed fixture finals, replays and corrects evidence, stops the worker and forces invalid fixture feedback before retry. The line beginning `Q2_FIXTURE_EVIDENCE` contains the actual version IDs, attempt ID, transcript revisions, linked turn IDs and counts for that run. Test fixture transcripts, playback attestations and process restarts provide deterministic backend evidence.

## Published path fixture

Run `uv run --frozen pytest -q -s tests/integration/test_path_loop.py` from Encounters. It publishes Mara's path and changes the draft during a synthetic call. It interrupts a response, repeats End, corrects a student final while the worker is stopped, and compares the revised evidence in learner and Studio reads. The second scenario exercises Leyla's explanation task, a different character assignment, a separate child replay and exam criteria visibility. The proxy uses both production routing blocks with a disposable TLS root. Only synthetic microphone frames, scripted transcripts and simulated playback receipts are used. [Client media contract and live verification](v2-media.md)

## Historical v1 live exercise

Use one private ElevenLabs account, the selected English voice, one microphone-enabled iPhone client and the private browser preview connected to a reachable development callback. Budget one fictional session of up to three minutes per client, six minutes total. End one session during playback and the other while the patient reply is pending. Confirm zero audio retention and the configured transcript expiry at the provider before beginning. The educator should audition the approved opening. Record the device, OS, SDK, transport, voice, timings, observed playback boundary and closure status. Save the measurement results without raw audio, transcripts or credentials.

| Check | Required observation |
|---|---|
| Start and join (A01–A02) | Explain transcription, deny and allow permission on each client, verify zero attempts on denial, actual pinned voice and opening, failed join recovery and private diagnostics. |
| Timing and interruption (A03–A06) | Measure real end-of-speech to first audible reply and barge-in onset to final audible output. Repeat mid-sentence, silence, topic changes, corrections and refocusing. Record patient interjection at a pause separately from simultaneous speech. |
| Captions, mute, recovery and End (A07–A10) | Measure the audible cutoff against corroborated playback, toggle captions and microphone separately, change route or background the phone, exhaust a reconnect, End during playback and pending speech, repeat offline End, verify local silence, SDK closure, provider closure and retained turns. |
| Client handoff (A09–A13) | Open the same exchange and neighbors on learner Debrief and private Studio. Inspect partial, unavailable and retry states, labels, larger text and keyboard focus. |
