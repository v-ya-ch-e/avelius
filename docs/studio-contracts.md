# Browser integration with Cases and Encounters

The [typed DTOs](../backend/contracts/avelius_contracts/v2.py) and [shared examples](../backend/contracts/avelius_contracts/fixtures/v2/path.json) describe the v2 wire format. Studio validates responses at the [client boundary](../frontend-case-studio/src/lib/contracts/index.ts).

## Identity and operations

Enter a team-issued short-lived credential in the masked sign-in field over HTTPS. Plain HTTP is supported on loopback for disposable development credentials. The issuer owns the Ed25519 key. Cases must verify the educator role and grants before rendering a private workspace. The tab keeps the short-lived educator credential in session storage after successful sign-in. Reload revalidates the credential and resumes the URL. Sign-out and rejected credentials clear the stored token. Keep private workspace data in memory. A 401 requires reauthentication. A 403 clears the session. A scoped 404 clears inaccessible content after rechecking the relevant grant. Never log the bearer or service error body. [Access and safe error format](access.md)

| Owner and operation | Input and successful result | Failure and recovery |
|---|---|---|
| Cases · workspace | Authorized educator identity, path summaries including description/counts/status, optional current path. Typed `Workspace` view. | GET /v2/studio/paths returns Workspace with lowercase draft/published; the service chooses a current path for a single-row catalogue. A missing entry route cannot mean an authenticated empty catalogue. |
| Cases · characters | Educator GET /v2/studio/characters and GET /v2/studio/characters/{id} read scoped Character records. POST collection sends Character with a client-generated ID and revision 1; repeating identical input returns the original creation. PUT item sends Character with the opened revision; its acknowledgement increments the revision. The catalogue supplies Maya, Lina and Alex voice keys. | GET collection returns a bare array. GET /v2/studio/assets returns voice and portrait keys and labels, attitudes and difficulties. Studio offers bundled fictional portraits and saves the selected key in `portrait_key`. The character grid and assignment picker use labelled initials when a local image is missing. Keep changed input on 409. |
| Cases · draft | Educator GET/PUT /v2/studio/paths/{path}/draft. PUT sends {base_revision,draft}, returns DraftView. Send ordered lessons with optional learner-facing descriptions and one lesson_id per step. A null difficulty_override inherits. Lesson, step, character, case, fact, reaction and objective IDs survive edits. Empty lessons, null assignments or empty criteria can represent incomplete work. | A stale base, case revision or assigned character revision returns 409. Invalid lesson membership returns 422. After an ambiguous PUT compare a fresh draft to the submitted revision and values before retry. Never retry an unchanged stale base as a new write. |
| Cases · assembled content and readiness | Draft cases expose the private educator fields. GET /v2/studio/paths/{path}/steps/{step}/assignment?draft_revision=N returns the reviewed brief and actor card. DraftView.checks contains field-linked readiness issues for that draft revision. | Cases checks the referenced character revision at save and publish. Publication checks case readiness for the assigned cases. Unassigned cases stay in the draft. Cases decides readiness. |
| Cases · publication | Educator POST /v2/studio/paths/{path}/publications with {draft_revision}, returns Publication. GET collection lists historical publications. The same accepted head has one immutable publication. | Following ambiguous success look up path and submitted revision before replaying the same intent. 422 preserves the previous live version. Publish rejects a concurrent character update. |
| Encounters · activity | Scoped educator GET /v2/studio/paths/{path}/steps/{step}/stats or /attempts with publication_id=P and an optional cursor on attempts. Stats carries explicit zero and assessable counts. | The attempt list returns {items,next_cursor}. Lists and stats include original practice and exam attempts for the selected publication. A 503 must leave counts unavailable. Never combine totals across publications. |
| Encounters · student results | GET /v2/studio/paths/{path}/results with a publication and an optional assignment. Returns published step titles, a summary across the selected scope, and a page of student results. | The course owner sees enrolled display names. Team credential access returns pseudonymous rows for recorded learners. Retry 503 without substituting zero counts. |
| Encounters · evidence | GET /v2/attempts/{a}, GET /v2/attempts/{a}/transcript?revision=N, POST /v2/attempts/{a}/review/retry. Attempt detail includes independent outcome, review and transcript state. Match citations to delivered text and stable turn ID at the assessed revision. | A correction invalidates stale evidence. An eligible failed review retries on the same attempt. GET /v2/studio/paths/{path}/steps/{step}/attempts/{a}?publication_id=P includes the immutable published assignment. Rubric identity is the published step. The response also identifies case, character, and reviewer policy revisions. |

All product API requests use same-origin paths, no-store, scoped bearer and cancellation on navigation. Surface 422 JSON pointer issues at the edited field, retry 429 after its interval, retain pending values on transport/503 failures, and resolve a lost acknowledgement before submitting another operation. See the [v2 API contract](v2-contract.md) for learner, internal and media routes.

The backend exposes the educator-only `review_models` catalogue on the assets response and an optional `review_model` on each draft step. The Studio control can use the catalogue's default and approved IDs, submit the selected ID, and send null to restore the default. Existing saves without this field preserve an explicit selection. [Review model API](review.md#select-the-assessment-model)

The course layout carries lesson titles, descriptions and membership. The v2 draft still requires `topic` for compatibility. Studio sends `Practice` for new practice steps and carries existing values forward when saving. The exam task stays neutral. [Lesson structure and compatibility](v2-contract.md#lesson-structure)

## Feature boundaries

The workspace selects by course ID and step ID. The step sheet receives a copy of a saved DraftView and submits the complete PathDraft against its opened revision. Its character picker returns a stable ID and revision. Private case and rubric controls edit that same pending form. Evidence receives course, step, publication and optional attempt IDs and verifies each response against them. An authenticated empty response and an unavailable transport render different states.

The workspace catalogue lists unused signed course grants as `available_path_ids`. **Add → Course** saves a new draft with `base_revision: 0` using one of those IDs. It creates a starter lesson containing the editable final exam. Creation requires a spare grant, and a second creation for the same ID returns a stale revision. The browser checks the saved draft after a lost response before retrying.

## Student results

`GET /v2/studio/paths/{path}/results` requires an educator Studio session with ownership of the path or a team credential with a path grant. Pass `publication_id` from that course's publication history. Omit `step_id` to aggregate the version, or pass a practice or exam step ID from that publication. The optional `limit` defaults to 25 and accepts 1–100. Send the returned `next_cursor` with the same path, publication and assignment to read the next page. Rows with an attempt in scope appear first, most recent first. Refresh starts from the first page.

```http
GET /v2/studio/paths/11111111-1111-4111-8111-111111111111/results?publication_id=22222222-2222-4222-8222-222222222222&step_id=33333333-3333-4333-8333-333333333333
```

```json
{
  "path_id": "11111111-1111-4111-8111-111111111111",
  "publication_id": "22222222-2222-4222-8222-222222222222",
  "step_id": "33333333-3333-4333-8333-333333333333",
  "steps": [
    {"step_id": "33333333-3333-4333-8333-333333333333", "title": "Clarify the routine", "mode": "practice"},
    {"step_id": "44444444-4444-4444-8444-444444444444", "title": "Final patient call", "mode": "exam"}
  ],
  "summary": {"student_count": 1, "active_student_count": 1, "scored_attempt_count": 1, "average_score_percent": 75},
  "items": [
    {
      "student_id": "4f19392da8010e6f2b96224ebd4708eed1a38be80877a58bffbf2478cc090928",
      "display_name": "Nadia Patel",
      "attempt_count": 1,
      "passed_step_count": 1,
      "latest_attempt": {
        "id": "55555555-5555-4555-8555-555555555555",
        "step_id": "33333333-3333-4333-8333-333333333333",
        "phase": "ended",
        "outcome": "ended_by_student",
        "review_status": "available",
        "created_at": "2026-11-28T11:45:00Z",
        "score_percent": 75,
        "assessable_count": 2,
        "objective_count": 3,
        "passed": true
      }
    }
  ],
  "next_cursor": null
}
```

The summary covers all pages and uses current evidence from retained original practice and exam calls. `student_count` includes active enrolled students available to the owner and students with recorded calls anywhere in the version. `active_student_count` counts students with at least one attempt matching the filter. `average_score_percent` is the rounded arithmetic mean of attempts with a visible current score, or null when none are scored. The row's `passed_step_count` counts distinct assignments with a qualifying retained review in scope. `latest_attempt` is null when the student has no attempts in scope. A call can have a status while its score and pass result are null. Use its step and attempt IDs with the selected publication to open evidence.

The server returns 401 for an invalid session, 403 for the wrong role, 404 for an inaccessible path, publication or step, and 422 for malformed input or a cursor from another scope. An unavailable authorization or publication service returns 503. The endpoint is read-only and uses non-cacheable responses.
