# Version two path and encounter wire contract

Cases owns authoring, publication and public path projections. Encounters owns attempts, media and evidence. Both verify signed bearer claims and return `Cache-Control: no-store`. Path IDs and reusable character IDs have separate issuer grants. The private resolver and metadata routes use the internal service identity. A role mismatch returns 403 and an inaccessible object returns 404. Validation returns safe field paths under the existing v1 error envelope. Conflicts return 409 and an instruction to refresh. Requests over capacity return 429 and a retry interval. Dependency failures return 503. [Access conventions](access.md)

The repository contains backend services and design specifications. The educator client starts at the path builder, and the learner opens a published brief from Learn. The v1 single-case endpoints, tokens and wire examples continue to serve their original clients. See the [v2 typed schemas](../backend/contracts/avelius_contracts/v2.py) and [complete JSON examples](../backend/contracts/avelius_contracts/fixtures/v2/path.json).

| Operation | Request | Response or recovery |
|---|---|---|
| Save Studio path | PUT `/v2/studio/paths/{path}/draft` with `base_revision` and `draft`. Use 0 when creating a new scoped path. | Saved revision and editable draft. Reorder by sending the same stable step IDs in the desired order. |
| Select review model | Educator GET `/v2/studio/assets` for the approved models and default. Send the optional `review_model` on a step in the draft PUT. | The effective model is pinned with the published assessment policy. [Examples and errors](review.md#select-the-assessment-model) |
| Assign a character | GET/POST `/v2/studio/characters` and GET/PUT `/v2/studio/characters/{id}`. Send the expected character revision and the new values. | Scoped catalogue or versioned character. Save its ID and revision on the step. |
| Preview or publish | GET `/v2/studio/paths/{path}/preview?draft_revision=N`. POST `/v2/studio/paths/{path}/publications` with `{"draft_revision":1}`. | Preview is a public path with a null publication ID. Repeating a successful publication returns the existing publication. |
| Learn | GET `/v2/paths/{path}`, then GET `/v2/paths/{path}/steps/{step}/brief?publication_id=P`. | Practice includes public objectives. Exam includes neutral instructions and omits all rubric fields. |
| Internal pin | POST `/internal/v2/paths/{path}/steps/{step}/resolve` with exactly one of `expected_publication_id` or `draft_revision`. | Immutable assignment including public brief, patient-known card and private assessment input. A stale selector returns 409. |
| Historical metadata | GET `/internal/v2/paths/{path}/publications/{P}` or `…/{P}/steps/{step}/objectives`. | Public path metadata or private assessment input for a recorded version, including versions without attempts. |
| Start | POST `/v2/attempts` with `path_id`, `step_id`, `expected_publication_id`, and an Idempotency-Key header. For draft calls use POST `/v2/studio/paths/{path}/steps/{step}/previews` with `draft_revision`. | Recorded attempt including pin identities. Repeating the same request returns its attempt. An incompatible key reuse returns 409. |
| Join | POST `/v2/attempts/{a}/join`. | One-use Avelius admission, relative media path and UTC expiration. The ticket is transmitted in the first WebSocket frame. |
| Call | WSS `/v2/attempts/{a}/media` using the selected subprotocol. POST `/v2/attempts/{a}/events` for bounded call observations. POST `/v2/attempts/{a}/end` with `reason`. | Retries converge. Independent connection, closure, transcript and review fields describe remaining work. |
| Review | GET `/v2/attempts/{a}`, GET `/v2/attempts/{a}/transcript?revision=N`, POST `/v2/attempts/{a}/review/retry`. | Owner or scoped educator can open detail. Active exams have no rubric or feedback. Evidence references assessed, heard turns by stable ID. |
| Progress and Studio | GET `/v2/paths/{path}/progress?publication_id=P`; GET `/v2/studio/paths/{path}/steps/{step}/attempts` or `…/stats` with `publication_id=P`. | Subject-scoped counts or authorized Studio results. Paginated attempts accept a cursor. |
| Replay | POST `/v2/attempts/{a}/replays` with `moment_id`, `expected_revision`, and Idempotency-Key. | Separate practice child, or 409 for an obsolete checkpoint. |

Media uses `avelius.media.v2`, mono PCM16LE at 24 kHz and acknowledged source-sample offsets. Wait for server readiness before sending audio. A cutoff with no word alignment yields no patient quote. Provider session configuration stays inside Encounters. [Media protocol](v2-media.md)

Counts describe observable activity. Product decisions on passing, eligibility and additional rating bands are pending. Fixture dialogues and approved human evaluations are recorded separately.
