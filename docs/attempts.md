# Attempt identity, progress and replay

## Start, Join and End

A path-scoped learner sends `POST /v2/attempts` with an `Idempotency-Key` UUID and the path, step and expected publication IDs from the brief. Start returns the recorded attempt. A matching retry returns that same ID, including after republishing or pausing admissions. Different inputs under the same key or a stale publication return 409. Missing or inaccessible assignments return 404.

For example, a learner starts with the following fictional body.

```json
{"path_id":"00000000-0000-0000-0000-0000000003e8","step_id":"00000000-0000-0000-0000-0000000003e9","expected_publication_id":"10000000-0000-4000-8000-000000000001"}
```

The owner sends `POST /v2/attempts/{id}/join` with their bearer. The response includes `transport` set to `avelius.media.v2`, `media_path`, a one-use `ticket`, and a UTC `expires_at`. Repeat Join before redemption for the same ticket. Send the ticket in the first media frame within its 15-second lifetime. Redemption commits the binding intent before upstream creation. A lost provider binding leaves Finish available. Reconnect requires a detached client and a live copy of the original upstream on the serving relay. A spent or expired ticket is rejected on the media socket. Capacity exhaustion gives 429. Disabled admissions and unverified live configuration give 503.

The owner sends `{"reason":"ended_by_student"}` or `{"reason":"interrupted"}` to `POST /v2/attempts/{id}/end`. Repeating End preserves the first terminal timestamp and outcome. Read `GET /v2/attempts/{id}` for the current attempt and its review. Only the owner and an educator scoped to the path can inspect the attempt. Upstream closure and transcript completeness have their own status fields. The normal release rollback leaves this additive schema in place so compatible readers continue to serve earlier evidence.

The server can end an opted-in practice with `objectives_completed` after verified farewell playback. It records the end once and grades the same attempt after closure. Course progress counts both manual and automatic successful ends. Studio counts `objectives_completed` separately from `ended_by_student`. A step still requires a qualifying final score.

## Learn progress and educator inspection

A learner opens `GET /v2/paths/{path}/progress?publication_id=P` for the published step order and activity under their verified subject. Each step reports how many calls connected, how many ended by the learner, interrupted calls, failed starts, the most recently created attempt, the current joining or active attempt and the latest finished connected attempt. The last field includes interrupted calls for review. A new publication has zero counts. Opening a review and replaying a moment leave learner progress unchanged. The server reports `completed` and `can_start` for each step, and `passed` for the current reviewed attempt. [Progress and eligibility](v2-contract.md)

An educator with the path grant opens `GET /v2/studio/paths/{path}/steps/{step}/attempts?publication_id=P&limit=25` for the latest original attempts. The result contains `items` and an optional `next_cursor`; pass the cursor with the same path, step and publication. Mismatched cursors return 422. Select `…/attempts/{id}?publication_id=P` for the same attempt and revision as the learner plus immutable case, character and configuration identities. The rubric is scoped to that step in that publication. A mismatch returns 404. The fictional [Studio detail example](../backend/contracts/avelius_contracts/fixtures/v2/path.json) shows the response fields.

The same educator may read `…/stats?publication_id=P`. This returns the counts by outcome and the pinned objectives, including zero rows for an empty publication. Each original attempt contributes once per objective. A credit or miss requires a current assessment, a missing transcript contributes to cannot assess, and pending or failed review stays separate. Superseded reviews do not count while a correction is being assessed.

## Practice moment replay

The original learner sends `POST /v2/attempts/{parent}/replays` with an `Idempotency-Key` and `{"moment_id":"00000000-0000-4000-8000-000000000123","expected_revision":2}`. With replay enabled, the result is a new attempt in replay mode, referencing the parent. Use its ID for Join, End and review. Retrying that key recovers the same child. A deliberate Try again uses a fresh key on the original parent.

The checkpoint is the learner action referenced by the selected moment. The server copies the original private assignment and restores only delivered dialogue preceding that action. The original patient can respond to a different follow-up with the same knowledge and disclosure rules. Later replies, scores and coaching do not enter the replay history. A changed revision, missing assessment or unavailable checkpoint returns 409 with an instruction to refresh. An inaccessible or expired parent returns 404. Only the original learner’s practice attempt can be the parent of a replay. Disable new child creation with `AVELIUS_V2_REPLAY=0`; existing evidence remains available under its normal access policy.

Studio inspection includes a `disclosures` journal for the displayed transcript revision. Each entry identifies the patient turn, optional heard fact, observed state and any preceding learner turn. Uncertain delivery has no fact ID. Replay history retains only disclosure IDs evidenced in its preceding heard exchange.

## Historical single-case attempts

Use the original case grant and the same learner pseudonym for retained v1 records. Historical reads use the stored publication, reviewer and provider identities. These records are independent of path progress and Studio statistics. The Encounters worker applies the configured retention period to both attempt formats. The default is seven days.

| Read | Access and result |
|---|---|
| GET `/v1/attempts/latest` | A learner receives their most recent ended, connected single-case attempt in scope, or `{"attempt":null}`. |
| GET `/v1/attempts/{id}` | Returns the stored `attempt` and its current saved `review`, or `review:null` when a result is unavailable. |
| GET `/v1/attempts/{id}/transcript?revision=N` | Returns `revision` and ordered `turns`. Omit the query to read the current revision. A revision mismatch returns 409 `revision_changed` with `current_revision`. |

Detail and transcript are available to the learner owner or an educator with the original case grant. Historical preview records require an educator case grant. Missing or out-of-scope records return 404. [Fictional attempt](../backend/contracts/avelius_contracts/fixtures/v1/attempt.json) · [Review](../backend/contracts/avelius_contracts/fixtures/v1/review.json) · [Transcript turn](../backend/contracts/avelius_contracts/fixtures/v1/turn.json)
