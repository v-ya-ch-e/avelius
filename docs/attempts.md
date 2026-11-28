# Attempt identity and persistence

Encounters owns the attempt, conversation binding, transcript, disclosure records, revision-specific reviews and jobs. The saved pin includes the profile and rubric returned by Cases. A PostgreSQL trigger protects the pin and the provider conversation binding. Public attempt projections derive patient identity, preset, publication number and duration from the stored record. Preview projections include the saved draft revision.

Encounters migrations run as the Encounters role with `alembic upgrade head`. PostgreSQL 17 enforces uniqueness even when a disclosure has a null opening trigger. Attempt deletion cascades to child records.

## Worker and retention

The worker claims due jobs with a 30-second lease and skips rows claimed by another worker. Completion checks lease identity and expiry under lock and commits the result with removal of the job. Review completion also requires the same transcript revision. Transient failure backs off for one, two and four seconds and a fourth failure marks current analysis retryable. Close failure leaves remote closure explicitly unconfirmed. Exhausted finalization settles the evidence available locally.

Set `AVELIUS_RETENTION_DAYS` to 1–90 days (default 7). Production issuance requires the provider to enforce the matching expiry and disable raw audio storage. Local expiry removes attempts and all dependent rows. Expired temporary encrypted join credentials are erased separately.

## Start and retrieve

A learner sends `POST /v1/attempts` with `{"case_id":"00000000-0000-0000-0000-000000000001","expected_version_id":"00000000-0000-0000-0000-000000000002"}` and a UUID `Idempotency-Key` header. A case educator sends `POST /v1/studio/cases/{case_id}/previews` with the same header and `{"draft_revision":1}`. Success returns 201 and the [Attempt response](../backend/contracts/avelius_contracts/fixtures/v1/attempt.json). The published response omits the draft revision. A preview includes it and sets both publication identifiers to null.

Retry a lost Start with the same subject, key and payload. Concurrent identical requests see the winner's current state. Changing a key's input returns 409 `key_reused`. A new deliberate Start uses a fresh key. A stale expected publication yields 409 `version_changed` and the learner reloads Practice. Previewing a stale or incomplete head returns 409 or 422. Cases resolution has a three-second timeout per HTTP operation and a dependency outage returns a safe 503. Replaying a committed Start needs no Cases access.

`GET /v1/attempts/latest` returns `{"attempt":null}` or the learner's most recent ended, connected call. `GET /v1/attempts/{id}` returns `{"attempt":…,"review":null}` until the current revision's analysis is available. The owner and scoped case educators can read a published attempt. Only scoped educators can read a preview. Missing or inaccessible objects return 404. All reads use the stored pin.

## Join, reconnect and End

Only the call owner can `POST /v1/attempts/{id}/join` with `{"client":"web"}` or `{"client":"ios"}`. The response is a [WebRTC token](../backend/contracts/avelius_contracts/fixtures/v1/join_webrtc.json) or [WebSocket signed URL](../backend/contracts/avelius_contracts/fixtures/v1/join_websocket.json) with an expiry. The server serializes join requests, commits issuance intent first, then stores the bound conversation and encrypted temporary credential before replying. Supply a Fernet key in `JOIN_ENCRYPTION_KEY`. Successful connection erases the saved secret. A lost response can replay the same unexpired credential with the same client. An uncertain issuance or expired credential requires End and a fresh deliberate Start. A reconnect may obtain one credential for the same provider conversation when the adapter supports resume. Recoverable join errors carry the attempt detail URL in the `Location` header.

By default a subject can start six joins per 60 seconds, with two simultaneous joined calls. The service admits at most twelve simultaneous issued or issuing calls across all subjects. A closing or unconfirmed call keeps its slot until provider confirmation or expiry. Configure `MAX_JOINS_PER_MINUTE`, `JOIN_WINDOW_SECONDS`, `MAX_SIMULTANEOUS_CALLS` and `MAX_GLOBAL_CALLS` for the exercise. A 429 has `Retry-After` in seconds. A joining attempt times out after `JOIN_DEADLINE_SECONDS` (default 30). Bound connected/heartbeat events refresh activity. Silence of the heartbeat stream for `IDLE_TIMEOUT_SECONDS` (default 60) plus ten seconds of reconnect grace ends the attempt as interrupted.

`POST /v1/attempts/{id}/end` accepts `{"reason":"ended_by_student"}` or `{"reason":"interrupted"}` and returns the terminal Attempt, HTTP 200, after committing closure and finalization jobs. The SDK stops local input and playback independently. A call that never connected has zero duration and outcome `failed_to_start`. Duplicate or offline End delivery preserves the recorded outcome and identity. Use the same detail URL while remote closure and debrief proceed. Set `FINALIZE_WAIT_SECONDS` for the initial wait (default 60). Calls with final evidence or no bound voice session can settle immediately.

## Path attempt identity and relay admission

A path-scoped learner sends `POST /v2/attempts` with an `Idempotency-Key` UUID and the path, step and expected publication IDs from the brief. A scoped educator can instead send `{"draft_revision":1}` to `POST /v2/studio/paths/{path}/steps/{step}/previews`. Both return the recorded attempt. A matching retry returns that same ID, including after republishing or pausing admissions. Different inputs under the same key or a stale publication return 409. Missing or inaccessible assignments return 404. Version one attempts retain their original identifier, bundle, endpoints and queue.

For example, a learner starts with the following fictional body.

```json
{"path_id":"00000000-0000-0000-0000-0000000003e8","step_id":"00000000-0000-0000-0000-0000000003e9","expected_publication_id":"10000000-0000-4000-8000-000000000001"}
```

The owner sends `POST /v2/attempts/{id}/join` with their bearer. The response includes `transport` set to `avelius.media.v2`, `media_path`, a one-use `ticket`, and a UTC `expires_at`. Repeat Join before redemption for the same ticket. Send the ticket in the first media frame within its 15-second lifetime. Redemption commits the binding intent before upstream creation. A lost provider binding leaves Finish available. Reconnect requires a detached client and a live copy of the original upstream on the serving relay. A spent or expired ticket gives 401. Capacity exhaustion gives 429. Disabled admissions and unverified live configuration give 503.

The owner sends `{"reason":"ended_by_student"}` or `{"reason":"interrupted"}` to `POST /v2/attempts/{id}/end`. Repeating End preserves the first terminal timestamp and outcome. Read `GET /v2/attempts/{id}` for the current attempt and its review. Only the owner and an educator scoped to the path can inspect the attempt. A learner cannot open a preview. Upstream closure and transcript completeness have their own status fields. The normal release rollback leaves this additive schema in place so compatible readers continue to serve earlier evidence.

## Learn progress and educator inspection

A learner opens `GET /v2/paths/{path}/progress?publication_id=P` for the published step order and activity under their verified subject. Each step reports how many calls connected, how many ended by the learner, interrupted calls, failed starts, the most recently created attempt, the current joining or active attempt and the latest finished connected attempt. The last field includes interrupted calls for review. A new publication has zero counts. Review opens, previews and replay children do not create progress.

An educator with the path grant opens `GET /v2/studio/paths/{path}/steps/{step}/attempts?publication_id=P&limit=25` for the latest original attempts. The result contains `items` and an optional `next_cursor`; pass the cursor with the same path, step and publication. Mismatched cursors return 422. Select `…/attempts/{id}?publication_id=P` for the same attempt and revision as the learner plus immutable case, character and configuration identities. The rubric is scoped to that step in that publication. A mismatch returns 404. The marker-free [Studio detail example](../backend/contracts/avelius_contracts/fixtures/v2/path.json) shows the response fields.

The same educator may read `…/stats?publication_id=P`. This returns the counts by outcome and the pinned objectives, including zero rows for an empty publication. Each original attempt contributes once per objective. A credit or miss requires a current assessment, a missing transcript contributes to cannot assess, and pending or failed review stays separate. Superseded reviews do not count while a correction is being assessed.

## Practice moment replay

The original learner sends `POST /v2/attempts/{parent}/replays` with an `Idempotency-Key` and `{"moment_id":"00000000-0000-4000-8000-000000000123","expected_revision":2}`. With replay enabled, the result is a new attempt in replay mode, referencing the parent. Use its ID for Join, End and review. Retrying that key recovers the same child. A deliberate Try again uses a fresh key on the original parent.

The checkpoint is the learner action referenced by the selected moment. The server copies the original private assignment and restores only delivered dialogue preceding that action. The original patient can respond to a different follow-up with the same knowledge and disclosure rules. Later replies, scores and coaching do not enter the replay history. A changed revision, missing assessment or unavailable checkpoint returns 409 with an instruction to refresh. An inaccessible or expired parent returns 404. Preview, exam and replay-child calls cannot create another practice checkpoint. Disable new child creation with `AVELIUS_V2_REPLAY=0`; existing evidence remains available under its normal access policy.

Studio inspection includes a `disclosures` journal for the displayed transcript revision. Each entry identifies the patient turn, optional heard fact, observed state and any preceding learner turn. Uncertain delivery has no fact ID. Replay history retains only disclosure IDs evidenced in its preceding heard exchange.
