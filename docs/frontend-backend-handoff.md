# Deployed client API handoff

These clients poll visible data every second and refresh on foreground entry. Voice uses the provider's bidirectional audio connection. The two-second update target starts when the backend commits. Review generation and voice latency are measured separately.

The [backend release runbook](backend-release.md) documents the deployed single-case route `GET /v1/practice` and its bearer requirement. The production proxy also needs a route for `GET /v1/learn/path`. During verification the former returned 401 without a token and the latter returned 404. The iPhone bundles five fictional patients so the presenter can explore learner screens until an ordered publication is available. Sample calls, grades and replays stay on the device. Each real attempt still requires the published contract.

## Existing interfaces

Both clients call `https://doubleu.team/v1/` directly and send no application access token for the single-presenter demo. The existing services expect scoped bearer credentials. The backend owner must reconcile that access policy at the demo deployment so Studio and the learner can use their respective routes. Provider join credentials remain short-lived and server-issued. The deployed origin must route Cases and Encounters under one host. Current canonical [models and examples](../backend/contracts/), [attempt lifecycle](attempts.md), [transcript events](transcript.md), [auth](access.md), [review](review.md) and [voice](voice.md) apply. Existing single-case Practice and Studio routes serve an individual case, while the new path routes below coordinate an ordered publication.

| Client action | Existing Encounters route and response |
| --- | --- |
| Join a created attempt | POST /v1/attempts/{id}/join with {"client":"ios"}. Issue a short-lived credential for the deployed transport. |
| Stream observations | POST /v1/attempts/{id}/events with {"events":[...]}. Commit connected before captions, reuse event UUIDs on retry, send heartbeat while connected. Return 204. |
| Finish | POST /v1/attempts/{id}/end with {"reason":"ended_by_student"} or interrupted. Return the terminal Attempt. Repeated End has the same effect. |
| Refresh result | GET /v1/attempts/{id} returns attempt and nullable review. GET /v1/attempts/{id}/transcript?revision=N returns revision and chronological turns. On 409 refresh detail. |
| Retry failed assessment | POST /v1/attempts/{id}/review/retry. Continue reading detail while it prepares. |

## New interfaces requested from the backend owner

These are client integration contracts. As each lands, add the canonical model and a versioned example to [shared contracts](../backend/contracts/avelius_contracts/) and link it here. Stable identifiers below are abbreviated for readability. Persist UUIDs for character, step, case, publication, attempt and moment. Arrays preserve display order.

### Educator workspace

**GET /v1/studio/path** returns the educator-scoped draft, revision, latest published draft revision, and assignable voices. **PUT /v1/studio/path** accepts the entire editable document with its base revision and returns the same envelope as GET. Saving characters and steps together preserves references and permits retrying a lost save by fetching the head. Preserve field IDs on edits. Validate referenced characters and voices and allow exactly one final exam. The character difficulty is the default for new assignments. Each step stores its effective difficulty.

```json
{"revision":4,"published_revision":3,"draft":{"title":"Conversation skills","characters":[{"id":"ch1","name":"Mara Weber","portrait_key":"mara","voice_key":"maya","attitude":"Reserved","difficulty":"Intermediate"}],"steps":[{"id":"s1","kind":"practice","title":"Understand the patient’s routine","topic":"Daily routines","character_id":"ch1","difficulty":"Intermediate","objectives":["Clarify changes on busy days."]},{"id":"s2","kind":"exam","title":"Final patient call","topic":"Respond to a concern","character_id":"ch1","difficulty":"Challenging","objectives":["Acknowledge the concern."]}]},"voices":[{"key":"maya","label":"Maya · Warm"}]}
```

PUT body is `{"base_revision":4,"draft":{...}}`. POST **/v1/studio/path/publications** with `{"draft_revision":5}` publishes one immutable snapshot and returns `{"version_id":"v2","draft_revision":5}`. Repeating the revision returns the same publication. A stale save or publish returns 409 and field errors return 422. Draft preview reads the saved/editor draft locally. Publishing must pin case content, rubric, actual voice binding and each assigned character.

### Learner home, briefs and progress

The iPhone currently targets the token-free v1 demo contract below. Its path read returned HTTP 404 on 28 November. The backend release branch defines path and progress reads by published path ID under v2, scoped learner bearer access, and a different media transport. A live rehearsal on that release needs the mobile v2 integration and a provisioned demo path and learner identity. The iPhone keeps scripted activity local and restores its last confirmed live path during outages. [Backend v2 wire contract](https://github.com/v-ya-ch-e/avelius/blob/codex/release-backend-v2/docs/v2-contract.md)

**GET /v1/learn/path** returns `{"path":null}` until published. Otherwise return the following learner-safe document. Bundle five designed patients with portrait keys daniel, leyla, mara, jonas, eva. Support new characters with a stable portrait key or the neutral avatar. Scope progress to the same server-resolved demo learner across app launches. The server sets availability, current step and completion. Labels, durations and objectives come from the publication. Return an empty objectives array for exams until completion. A completed step may expose its latest attempt ID. Optional brief_presentation (page or sheet) selects the brief. Ending any attempt opens its own call summary immediately, including older publications carrying completion_view. A replay summary links back to the original attempt.

```json
{"path":{"version_id":"v2","title":"Conversation skills","steps":[{"id":"s1","kind":"practice","title":"Understanding the patient’s routine","topic":"Daily routines","patient_name":"Mara Weber","age_years":46,"portrait_key":"mara","brief":"Explore her daily routine.","estimated_minutes":4,"objectives":["Clarify what changes on busy days."],"status":"current","can_start":true,"latest_attempt_id":null}]}}
```

Supported status values are completed, current and upcoming. **POST /v1/learn/steps/{step_id}/attempts** with `{"expected_version_id":"v2"}` and a UUID Idempotency-Key returns the existing flat Attempt shape. Resolve the demo learner's path, step, case and character atomically. Return 409 version_changed when the publication is stale and enforce access to the step on the server. Only completed eligible original attempts advance progress.

### Assessment and moment replay

Extend current Review with optional `"rating":{"percent":83,"label":"Strong"}`. Compute it from the pinned rubric using one, half or zero points per assessable criterion. Exclude cannot_assess from the denominator. Omit the rating when nothing is assessable. Return current-revision evidence only. Derive exam feedback and objective results for every published character from their pinned rubric.

**POST /v1/attempts/{parent}/replays** accepts `{"moment_id":"m1","transcript_revision":2}` with a fresh Idempotency-Key for each deliberate replay. Return a new flat Attempt. Check ownership, published version, moment and transcript revision. Restore only permitted history up to that checkpoint. Keep the original result intact and exclude replays from original progress. Duplicate delivery with the same key returns the same branch. Use 409 revision_changed for superseded moments.

### Deployment and rehearsal

Provide a reachable provider callback and validated per-character private voice bindings. Configure ios_transport=webrtc for the pinned ElevenLabs Swift 4.0.0 private voice client. Its signed WebSocket mode is text-only. Confirm the on-device join transport and reconnect capability with the app. Serve the web bundle and its assets on doubleu.team or allow the Studio origin through CORS. Client API requests send JSON bodies and Idempotency-Key where applicable. Never embed credentials in a build. Verify blocked microphone, join credential expiry, lost Start/End responses and corrected transcripts before the live rehearsal. [Walkthrough](../plans_and_specs/FRONTEND_DEMO_SCOPE.md)

The backend development branch also defines a ticketed PCM WebSocket protocol. The installed client currently accepts the WebRTC join contract. Before switching the deployed transport, coordinate the join response, client rendering receipts, interruption cutoff and physical-device playback test with the iOS owner. The branch records a loopback handshake. [Versioned media proposal](https://github.com/v-ya-ch-e/avelius/blob/ec3eea3/docs/v2-media.md)

The backend owner also supplies authored facts and recall limits for Daniel, Leyla, Jonas and Eva, per-step provider bindings, the exam eligibility policy, and authoritative rating labels. Check provider-supported playback evidence and same-session resume on the real device. A lost provider connection can finish with partial evidence. The frontend displays the backend's assessed result and keeps previews and replays separate from original progress.
