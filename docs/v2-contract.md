# Version two course and encounter wire contract

Cases owns authoring, publication and public course projections. Encounters owns attempts, media and evidence. Both verify signed bearer claims and return `Cache-Control: no-store`. Course IDs and reusable character IDs have separate issuer grants. Existing `/paths` URLs and `path_id` fields identify courses. The private resolver and metadata routes use the internal service identity. A role mismatch returns 403 and an inaccessible object returns 404. Validation returns safe field paths under the shared error envelope. Conflicts return 409 and an instruction to refresh. Requests over capacity return 429 and a retry interval. Dependency failures return 503. [Access conventions](access.md)

The educator publishes a saved draft in Studio. The learner starts a call from a published brief in Learn. Retained single-case attempts use the [read-only archive](attempts.md#historical-single-case-attempts). See the [v2 typed schemas](../backend/contracts/avelius_contracts/v2.py) and [complete JSON examples](../backend/contracts/avelius_contracts/fixtures/v2/path.json).

| Operation | Request | Response or recovery |
|---|---|---|
| Save Studio course | PUT `/v2/studio/paths/{path}/draft` with `base_revision` and `draft`. Use 0 when creating a new scoped course. | Saved revision and editable draft. Send ordered `lessons` and a `lesson_id` on each step. Preserve stable IDs when moving lessons or steps. |
| Select review model | Educator GET `/v2/studio/assets` for the approved models and default. Send the optional `review_model` on a step in the draft PUT. | The effective model is pinned with the published assessment policy. [Examples and errors](review.md#select-the-assessment-model) |
| Assign a character | GET/POST `/v2/studio/characters` and GET/PUT `/v2/studio/characters/{id}`. Send the expected character revision and the new values. | Scoped catalogue or versioned character. Save its ID and revision on the step. |
| Publish | POST `/v2/studio/paths/{path}/publications` with `{"draft_revision":1}`. | Repeating a successful publication returns the existing publication. |
| Learn | GET `/v2/paths/{path}` with an optional `publication_id=P` selector. The response contains ordered lessons and briefs. | Practice includes public objectives. The exam brief contains a neutral task. A missing publication returns 404 and a superseded brief selector returns 409. |
| Internal pin | POST `/internal/v2/paths/{path}/steps/{step}/resolve` with `expected_publication_id`. | Immutable assignment including public brief, patient-known card and private assessment input. A stale selector returns 409. |
| Historical metadata | GET `/internal/v2/paths/{path}/publications/{P}` or `…/{P}/steps/{step}/objectives`. | Public path metadata or private assessment input for a recorded version, including versions without attempts. |
| Start | POST `/v2/attempts` with `path_id`, `step_id`, `expected_publication_id`, and an Idempotency-Key header. | Recorded attempt including pin identities. Repeating the same request returns its attempt. An incompatible key reuse returns 409. |
| Join | POST `/v2/attempts/{a}/join`. For original practice, use `?live_progress=true` to opt into practice progress and automatic wrap-up. | One-use Avelius admission, relative media path and UTC expiration. The ticket is transmitted in the first WebSocket frame. |
| Call | WSS `/v2/attempts/{a}/media` using the selected subprotocol. Playout receipts use the socket. POST `/v2/attempts/{a}/end` with `reason`. | Retries converge. Independent connection, closure, transcript and review fields describe remaining work. |
| Live practice objectives | GET `/v2/attempts/{a}/live-progress`. | Only the learner who owns the active opted-in original practice can read provisional statuses. Unsupported modes, ended attempts and inaccessible attempts return 404. |
| Review | GET `/v2/attempts/{a}`, GET `/v2/attempts/{a}/transcript?revision=N`, POST `/v2/attempts/{a}/review/retry`. | Owner or scoped educator can open detail. Active exams have no rubric or feedback. Evidence references assessed, heard turns by stable ID. Detail and review retry return `passed` for the current revision. While final evaluation is preparing or failed, `review` stays null and optional `recap` can contain `transcript_revision` and a brief patient account based on saved verified dialogue. The final review's `summary` synthesizes the conversation and `summary_evidence` carries its supporting excerpts. |
| Progress and Studio | GET `/v2/paths/{path}/progress?publication_id=P`; GET `/v2/studio/paths/{path}/steps/{step}/attempts` or `…/stats` with `publication_id=P`. | Subject-scoped counts or authorized Studio results. Paginated attempts accept a cursor. |
| Replay | POST `/v2/attempts/{a}/replays` with `moment_id`, `expected_revision`, and Idempotency-Key. | Separate practice child, or 409 for an obsolete checkpoint. Join its own media route and speak at the selected learner turn. End returns the child attempt. Read its review on the child detail route. |

Media uses `avelius.media.v2`, mono PCM16LE at 24 kHz and acknowledged source-sample offsets. After readiness, send capture-paced frames continuously, including silence before and between utterances. While muted, send only zero-valued samples. Only audible patient output needs a playout receipt. A delayed learner caption cannot cancel output. A cutoff with no word alignment yields no patient quote. Provider session configuration stays inside Encounters. [Media protocol](v2-media.md)

Activity counts record calls. Each progress step also reports `completed` and `can_start`. A normally ended original with an available review scoring at least 50% on its current transcript revision completes the step. All preceding steps in the publication must pass before starting a later one. Starting a locked step returns HTTP 409 with `step_locked`. A later failed attempt preserves an earlier qualifying pass. A corrected review can change eligibility. `passed` is true for a qualifying attempt, false for an original with a score that did not qualify, and null when no current score is assessable or the call is a replay.

When a qualifying attempt expires, the completion for that learner, step and publication remains. Attempt counts and IDs cover the retained records. This lets an expired pass continue to unlock subsequent steps without storing its score or dialogue.

Live practice progress returns a snapshot, for example `{"revision":7,"objectives":[{"id":"00000000-0000-0000-0000-000000000101","label":"Check understanding","status":"partly_demonstrated"}]}`. Status is `pending`, `partly_demonstrated` or `demonstrated`. Results use publication order and stable IDs. Repeat the read while connected. Evaluate each response even when the transcript `revision` stays the same because a background result can arrive later. A correction can downgrade a mark. The response contains no evidence text, grading criteria or score.

After confirmed playout of a practice farewell, the server can persist `outcome: "objectives_completed"` and send the matching media state. The client opens the existing attempt summary. If the media event is lost, read attempt detail to recover. The owner End endpoint still accepts only `ended_by_student` and `interrupted`. A delayed End preserves the first terminal result.

## Lesson structure

The draft lists lessons as `{id, title, description?}`. The optional public description is plain text, trimmed at both ends and limited to 400 characters. A missing field preserves an existing description by lesson ID. An empty string clears it. Each step names its lesson by `lesson_id`. Cases orders steps by lesson, preserving their submitted order within each lesson. Duplicate lesson IDs or unknown step membership return 422. Empty lessons can be saved. Publication requires each lesson to contain a step and the only exam to be last in the course.

Learn returns ordered `lessons` with `id`, `title`, an optional `description` and ordered `step_ids`. For example, a fictional lesson can appear as follows.

```json
{
  "id": "00000000-0000-0000-0000-000000008011",
  "title": "Follow-up care",
  "description": "Learn to explain follow-up in plain language so patients can act on it. Review how to ask an open question first.",
  "step_ids": ["00000000-0000-0000-0000-000000008012"]
}
```

The ordered lesson memberships reproduce the flat `steps` order used by progress and admission. Each step keeps its own `topic`. New publications read lesson metadata from their immutable draft revision. Older revisions derive lesson IDs from the first step of each consecutive run of the same `clinical_area`. The brief mirrors the lesson title in `clinical_area` for older learner apps. Older drafts accept the previous authoring shape until an explicit lesson layout is saved.
