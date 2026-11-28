# Avelius backend specification

The foundation has one end-to-end contract. An educator publishes a patient, the learner starts the version they saw on Practice, and both can inspect the same attempt and its evidence after the call. Ship one fictional English case, Mara Weber, with editable Reserved and Talkative presets. These case and attempt contracts support the first live encounter. The [application specification](Avelius_Design_and_Requirements.md) also requires path publication, character assignments, exam criteria visibility and practice moment retry.

The sponsor priorities shape the live path. On repeated interviews, the patient should sound like a person, stay in character, preserve the medical history and reveal details through suitable questions. The medication-routine fixture comes from handoff §14. Both sponsor decks give illustrative dialogue. [Challenge pitch, pp. 4–7](../sponsor_sources/Avelios_Pitch_HackaTUM.pdf) · [Sponsor presentation, pp. 5–12](../sponsor_sources/Avelios_Presentation.pdf)

## 1. Service boundaries and source layout

Use **FastAPI, Pydantic, SQLAlchemy, psycopg, Alembic and PostgreSQL**. Run two independently buildable Python services. A single PostgreSQL database, suitable for later use on AWS, has two schemas with separate owners, credentials and migration histories.

| Service | Owns | How it participates in a call |
|---|---|---|
| `cases` | Seed, assets catalogue, saved drafts, validation, publications and the learner-safe brief | Resolves an expected publication or draft revision to an immutable bundle at Start. |
| `encounters` | Attempt access, voice adapter, turn-by-turn disclosure, transcript, debrief and Studio counts | Pins the bundle, binds one provider conversation, persists evidence and serves both review screens. A worker from this service finalizes transcripts, retries cleanup and builds reviews. |

Clients use the routes in §3. Only Encounters can call the private case-resolution API. Neither service reads the other's tables. The live turn loop uses a pinned bundle in Encounters and makes no round trip to Cases. Post-call jobs use PostgreSQL leases so a separate queue, cache or analytics service is unnecessary.

Backend code lives under `backend/`.

```text
backend/
  README.md                  # local setup, migrations and smoke flow
  compose.yaml               # cases, encounters, worker, postgres
  cases/
    README.md
    pyproject.toml
    uv.lock
    .venv/                   # local only, ignored by Git and Docker
    Dockerfile
    alembic.ini
    migrations/
    app/                     # main.py, schemas, models, authoring, publications, seed
    tests/
  encounters/
    README.md
    pyproject.toml
    uv.lock
    .venv/                   # local only, ignored by Git and Docker
    Dockerfile
    alembic.ini
    migrations/
    app/                     # main.py, schemas, models, voice, disclosure, transcript, review, worker.py
    tests/
```

Each service pins its Python runtime and installs from its own lockfile (`uv sync --frozen`). Its API entry point is `uvicorn app.main:app`, its migration command is `alembic upgrade head`, and its tests run with `pytest` in that folder. The worker runs `python -m app.worker` from the Encounters image. Use one migration runner per schema. Supply database URLs, internal service credentials, voice/review credentials and the Cases URL through the environment. Container filesystems are disposable. The layout is the implementation target for Docker/Compose. AWS provisioning and release workflows are a separate deliverable.

## 2. Case data and publication

The following are typed JSON objects. `id` means a UUID string, `time` an RFC 3339 UTC timestamp, `T[]` an ordered array and `T?` a nullable field. Identifiers inside authored arrays survive edits and reordering. Version the case JSON independently of the public API. Incomplete drafts may have blank editable values. Stricter checks apply before a preview or publication.

```text
Draft          {schema_version: 1, language: "en", lesson: Lesson, patient: Patient,
                presets: Preset[], active_preset: "reserved" | "talkative",
                facts: Fact[], rules: Rule[], objectives: Objective[], missing_detail_reply: string}
Lesson         {title: string, task: string, course_label: string?, student_brief: string,
                estimated_minutes: integer}
Patient        {name: string, age_years: integer, portrait_key: string}
Preset         {key: "reserved" | "talkative", voice_key: string, style: string,
                opening: string, opening_fact_ids: id[], private_concern_fact_id: id?,
                reluctance: string?}
Fact           {id: id, label: string, truth: string, knowledge: "known" | "uncertain" | "not_known",
                patient_wording: string, uncertainty_note: string?}
Rule           {id: id, fact_id: id, stage: "opening" | "explore" | "context" | "close",
                mode: "opening" | "when_asked" | "sensitive", initial_response: string?,
                suitable_approaches: string[], boundaries: string[], objective_id: id?}
Objective      {id: id, public_focus: string, demonstrated: string, partly_demonstrated: string,
                fact_ids: id[]}
Bundle         {schema_version: 1, case_id: id, draft_revision: integer, version_id: id?,
                version_number: integer?, language, lesson, patient, selected_preset: Preset,
                facts, rules, objectives, missing_detail_reply}
Publication    {case_id: id, version_id: id, version_number: integer,
                draft_revision: integer, published_at: time}
```

- **Save.** Save the complete Case and Patient tabs together against a base revision. Validate types, bounded lengths, unique IDs and references on save. Removing a referenced fact returns field errors identifying its rules, objectives or preset. Keep local edits after an error. Save and publish performs the save first, then publishes the revision it returned. A valid but incomplete save returns field-level case checks. If a save response is lost, reload the head and compare it to the submitted draft before retrying. Switching presets updates only the edited draft and preserves both definitions.
- **Preview and publish.** Check the expected saved revision under the case lock. Require a public task, brief and title, positive duration, identity, English voice and portrait from the catalogue, both preset keys, a selected playable preset, an opening, case facts, a missing-detail response and two or three distinct observable objectives with full and partial evidence criteria. Give each disclosable fact one rule with alternatives in the same rule. Require suitable approaches for asked/sensitive facts. An unruled fact stays private. Validate initial wording and opening references against knowledge and opening permissions. Return blocking issues with field paths and permit preview once they are resolved. The educator auditions the opening and checks its meaning against the permitted facts. Clinical review of broader case content remains a human task.
- **Freeze.** Publication inserts a numbered version and switches the current pointer in one transaction. The version references that immutable saved revision, including the selected profile, voice and rubric. The publication ID versions the profile and rubric together. A preview freezes the saved revision with a null publication ID. Studio can compare its revision with the current draft. Later saves or publications cannot change an active call or past review.
- **Practice projection.** Build the public brief using an explicit allowlist. Expose the course label, lesson title, task, public situation, estimated minutes, language, name, age, portrait and objective focus labels. Private concerns, facts, rules, rubric criteria, behavior instructions and provider configuration stay server-side.

## 3. HTTP contract

Public routes are under `/v1`. Bodies and responses use UTF-8 JSON and `snake_case`. Authenticate every product route. For the demo, a team-run signing command issues a short-lived bearer token per participant with a stable pseudonymous subject, role and case scope. Reissue for the same subject on return. Only the team can issue educator tokens. There is no account database or signup service. Both APIs verify issuer, audience, signature and expiry. Ownership and case scope come from verified claims. Studio roles and learner IDs supplied in bodies cannot grant access. Internal callers use separate service credentials. Use TLS and mark responses carrying join secrets, drafts or attempt data `Cache-Control: no-store`. Cap per-subject joins and simultaneous live calls to bound provider spend.

Errors use `{"error":{"code":"stale_draft","message":"Reload the saved draft.","fields":[],"current_revision":8}}`. Field errors use `{path, code, message}` with a JSON Pointer into the submitted document. Include `current_revision` only where relevant. Use 401 for missing/expired credentials, 403 for a forbidden role, 404 for an absent or inaccessible object, 409 for conflicting state, 422 for invalid fields, 429 with `Retry-After` for limits and 503 for a temporarily unavailable dependency. Messages must be safe to show. Paginated lists use `{items: T[], next_cursor: string?}` with opaque cursors.

| Method and path | Access / owner | Input → result |
|---|---|---|
| `GET /practice` | Learner / Cases | `{brief: Brief?}`. Null means no published case. Load errors remain errors. |
| `GET /attempts/latest` | Learner / Encounters | `{attempt: Attempt?}` for the subject's most recent ended, connected learner call, including an interrupted call. Available independently of the current brief. |
| `GET /studio/case` | Educator / Cases | Seeded `{case_id, draft_revision, draft: Draft, checks: FieldError[], publication: Publication?}`. |
| `GET /studio/assets` | Educator / Cases | `{portraits:[{key,label,url}], voices:[{key,label,language,sample_url}]}`. Listen uses a curated sample. |
| `PUT /studio/cases/{case_id}/draft` | Educator / Cases | `{base_revision,draft}` → updated Studio case. A stale write returns 409 `stale_draft`. |
| `POST /studio/cases/{case_id}/publications` | Educator / Cases | `{draft_revision}` → 201 `Publication`. Repeating an already published revision returns its version (200) without moving the current pointer backward. Otherwise a stale revision conflicts. |
| `GET /studio/cases/{case_id}/publications` | Educator / Cases | Paginated publications, newest first, for the version selector. Open learner view enters Practice through the normal learner access flow. |
| `POST /attempts` | Learner / Encounters | `{case_id,expected_version_id}` → 201 `Attempt` in `joining`. On 409 `version_changed`, refresh Practice and ask for a fresh Start. |
| `POST /studio/cases/{case_id}/previews` | Educator / Encounters | `{draft_revision}` → 201 preview `Attempt`. Require a saved, previewable revision. The drawer compares its revision after subsequent edits. |
| `POST /attempts/{a}/join` | Call owner / Encounters | `{client:"ios" \| "web"}` → `Join`. Match the pinned version and issue credentials only while joinable. A failed join returns a recoverable error and the existing attempt ID. |
| `POST /attempts/{a}/events` | Call owner / Encounters | `{events: ClientEvent[]}` → 204 after durable acceptance. The SDK feeds live captions and playback observations here. |
| `POST /attempts/{a}/end` | Call owner / Encounters | `{reason:"ended_by_student" \| "interrupted"}` → 200 terminal `Attempt`, including on retry. A join that never connected can finish as `failed_to_start`. |
| `GET /attempts/{a}` | Learner owner or case educator / Encounters | `{attempt: Attempt, review: Review?}`. Poll while preparing. The same resource supplies the mobile Debrief and Studio drawer. |
| `GET /attempts/{a}/transcript` | Same as detail / Encounters | `{revision,turns: Turn[]}` in chronological order. Optional `?revision=N` requires an exact match. On 409 `revision_changed`, refresh detail before highlighting its turns. |
| `POST /attempts/{a}/review/retry` | Same as detail / Encounters | Empty body → 202 for queued/running analysis of the current usable revision, 200 if already available, 409 if ineligible. |
| `GET /studio/cases/{case_id}/attempts` | Educator / Encounters | Required `version_id`, optional `cursor`, `limit` (1–100, default 25) → paginated `Attempt` rows, newest first by creation time and ID. |
| `GET /studio/cases/{case_id}/stats` | Educator / Encounters | Required `version_id` → `Stats` (§6). An analytics failure leaves authoring usable. |
| `GET /studio/previews/{a}/disclosures` | Case educator / Encounters | `{draft_revision,events: DisclosureEvent[]}`. Restricted to previews. |

`Brief` contains `case_id, version_id, version_number, course_label, title, task, student_brief, estimated_minutes, language, patient:{name,age_years,portrait_url}, focus:string[]`. The published author supplies the public wording. `Attempt` contains `id, case_id, version_id?, version_number?, preset_key, patient_name, is_preview, created_at, started_at?, ended_at?, duration_ms, phase, outcome?, transcript_status, transcript_revision, review_status, review_reason?`. Preview responses also include `draft_revision`. Published learner attempts are readable by their owner and case educators. Preview data is educator-only throughout.

**Creating an attempt.** Both create routes require a UUID `Idempotency-Key` per deliberate Start. Check existing keys before resolving the case. The private `POST /internal/v1/cases/{case_id}/resolve` accepts exactly one of `{expected_version_id}` or `{draft_revision}`. Its locked current-pointer check establishes which version won a concurrent publish/start race. It returns the selected `Bundle` or 409. Commit the pin and the attempt before contacting the provider. Concurrent identical starts converge on one row and return its current state. Reusing a key with different inputs returns 409. Denied microphone permission and stale briefs create no attempt. Use a fresh key for Practice again.

A publish request, for example, accepts `{"draft_revision":7}` and returns the frozen identity shown below. The learner passes this same `version_id` as `expected_version_id`.

```json
{
  "case_id": "8aef5a70-8798-455b-b578-7af4c6a97901",
  "version_id": "4b5b8930-3210-4525-b281-150973132b20",
  "version_number": 2,
  "draft_revision": 7,
  "published_at": "2026-11-28T10:00:00Z"
}
```

## 4. Live conversation and transcript

1. **Join.** The client explains transcription and obtains microphone permission before Start. Encounters serializes credential issuance per attempt, uses the private voice configuration for its pin, and persists the provider-issued conversation ID before returning a join secret. `Join` is a tagged union of `{transport:"webrtc", conversation_token, expires_at}` and `{transport:"websocket", signed_url, expires_at}`. The private web preview uses WebRTC. Validate the iOS route on the target device. On a lost join response, replay the same usable credential during its short lifetime. Never open a second provider conversation for an ambiguous or already connected join. Disable client overrides of the patient configuration. [ElevenLabs SDK](https://elevenlabs.io/docs/eleven-agents/libraries/react) · [Token response](https://elevenlabs.io/docs/api-reference/conversations/get-webrtc-token)
2. **Speak.** Use a server-controlled voice adapter with authenticated access to Encounters. Resolve the provider conversation ID to the pin. For a patient turn, evaluate the actual student utterance and recent exchange against semantic approaches in that bundle. Give the voice actor only the selected style, approved opening or permitted patient wording and relevant spoken history. Send a behavior cue such as “hesitant” until the private concern is eligible. For an uncertain or unknown fact, release only the authored limits of recall. For an unauthored detail, use `missing_detail_reply`. Validate any generated clinical assertions against the permitted facts before speech. Fall back to authored wording if uncertain. Dialogue and tool/model output cannot grant permissions. A broad question may elicit the initial response. A suitable direct question or natural paraphrase can unlock a sensitive fact. Preserve corrections, let the student pause, and allow questions out of stage order.
3. **Interrupt.** Keep input open while the patient speaks. On student barge-in, cancel queued speech and flush unheard audio. Preserve the player's delivery boundary. A patient can hesitate, digress, ask a question or briefly interject and yield. Verify interjection during continuous student speech separately from a response at a pause. Mute controls actual local input. Captions toggle display independently of capture and transcription. The call UI gets spoken content and actionable connection errors. Provider traces stay private. [ElevenLabs turn-taking controls](https://elevenlabs.io/docs/eleven-agents/customization/conversation-flow)
4. **Recover and end.** A route change, backgrounding or network loss preserves buffered turns and attempt identity. Try one automatic reconnect over roughly ten seconds, only if the adapter can resume the same conversation and disclosure state. Otherwise offer End & review or a deliberate new attempt. End stops capture and playback immediately on device and opens Debrief. Invoke the SDK end-session operation and submit the idempotent End request independently, queuing an offline End for retry. Persist terminal state before acknowledging End. Track remote closure separately, confirm via provider evidence, and bound cleanup retries. Defer a disconnect-only outcome through reconnect grace. Preserve an explicit End reason on repeated or delayed events. A worker expires abandoned joins/calls using a join deadline and last activity plus reconnect grace. A delayed callback cannot reopen a call.

Use ElevenLabs as the first adapter. The private turn handler accepts `{conversation_id,source_turn_key,source_revision,student_text}` from the authenticated adapter and returns `{reply_text}` for synthesis. Select permissions server-side from the pinned rules. Deduplicate by turn and source revision. A corrected utterance can get a revised reply. Verify that the chosen provider mode can use this handler and bind the published voice/opening. Account mode, actual voice, iOS transport, playback attestation and patient-initiated overlap require a bounded integration test. Keep the application IDs and contracts stable if the adapter changes.

### Turn and event formats

```text
ClientEvent     {event_id: id, type, at_ms: integer, data}
  connected     data {}
  heartbeat     data {}
  turn_update   data {source_turn_key: string, update_no: integer, speaker: "student" | "patient",
                      start_ms: integer, text: string, interrupted: boolean}
  playback      data {source_turn_key: string, played_through_ms: integer, interrupted: boolean}
Turn            {id, speaker, start_ms, end_ms?, text, finality: "provisional" | "final",
                 interrupted: boolean, delivery: "captured" | "played" | "partial" | "unverified",
                 verified_prefix_chars: integer}
DisclosureEvent {id, fact_id, state: "permitted" | "revealed", trigger_turn_id?,
                 patient_turn_id?, at_ms}
```

Times in live messages are integer offsets from connection. A playback offset is measured from the start of that patient's turn. Bind the batch to the authenticated owner and persisted session. Client observations can populate labelled provisional captions and report a cutoff. Only corroborated provider/capture data can become final evidence. A join failure before activation returns the client to Practice. Heartbeats keep a bound call alive. Ignore liveness events after End and accept delayed transcript/playback corrections for the recorded interval. Encounters alone records permissions. Record a reveal only when confirmed delivered words support that fact. An opening permission can have a null trigger. Reconcile reveals when evidence changes.

Assign one application turn UUID on first observation. Map adapter stream IDs and final transcript entries to that UUID. Within a source, accept newer corrections, deduplicate repeated events, and never downgrade final text with a tentative update. If the final payload lacks stable IDs, reconcile by speaker, ordered position, timing and adjacent confirmed anchors. Do not match on text alone. An ambiguous match remains unresolved and limits completeness. Display verified spoken prefixes of interrupted replies. Exclude unplayed text and label uncertain fragments. Count the assessable prefix in Unicode code points after aligning playback to the corrected text. Use zero when exact alignment is unavailable. Only the verified prefix of a final turn can support a quote.

**Provider callback.** `POST /webhooks/elevenlabs` accepts provider-native JSON with `type, event_timestamp, data.conversation_id` and the `post_call_transcription` payload. Validate `ElevenLabs-Signature` and its timestamp against the raw request bytes before parsing or mutating state. Validate the event schema, map through the bound conversation, and allowlist the fields needed for reconciliation. Use a provider event ID when available, otherwise a digest of the normalized event type, conversation and content to deduplicate retries. Commit the receipt and resulting changes together, then return 200, including on a duplicate. Ignore valid events for unrelated conversations without creating attempts. Return 401 on failed authentication, 422 for malformed signed data and 503 on transient storage failure. Use SDK connection failures and a join timeout for failed web/iOS starts. Keep audio webhooks disabled. For conflicting unordered finals, fetch the authoritative conversation before replacing evidence. [ElevenLabs post-call webhook contract](https://elevenlabs.io/docs/eleven-agents/workflows/post-call-webhooks)

## 5. Debrief and evidence

| Dimension | Values and meaning |
|---|---|
| `phase` and `outcome` | `joining → active → ended`, or `joining → ended`. Outcome is null until ended, then `ended_by_student`, `interrupted` or `failed_to_start`. Duration runs from connection to end, zero for a failed start. |
| `transcript_status` | `pending` while live or awaiting finalization, then `complete`, `partial` or `unavailable`. After a bounded wait (initially 60 s after End), finalize from the usable material. A gap or uncertain delivery makes the transcript partial. Use unavailable when there is no usable text. A late final can revise either state. |
| `review_status` | `not_started` while live, `preparing` after End, then `available`, `failed` or `unavailable`. Use reason `no_usable_transcript` for the last state. Preserve available transcript text in every state. |

The learner sees the ended attempt and transcript immediately. Review settled evidence against only the pinned communication objectives. Each meaningful change to transcript text, delivery, ordering or completeness increments the attempt's transcript revision. In the same transaction invalidate the old review and schedule the new eligible revision. A worker publishes only if its evaluated revision still equals the attempt's current one. Expose an updating state while it regenerates. A repeated webhook with unchanged content leaves the revision alone.

```text
Evidence   {turn_id: id, quote: string}
Result     {objective_id: id, label: string, status: "demonstrated" | "partly_demonstrated" |
            "not_observed" | "cannot_assess", explanation: string, evidence: Evidence[], limitation: string?}
Moment     {id: id, at_ms: integer, type: "useful_question" | "clarification" | "disclosure" |
            "interruption" | "missed_follow_up", title: string, explanation: string,
            turn_ids: id[], excerpt: Evidence, objective_id: id?}
Review     {transcript_revision: integer, summary: string, summary_evidence: Evidence[],
            objectives: Result[], moments: Moment[]}
```

Validate the worker output before publication. Every excerpt must be an exact substring of the cited assessable turn, every linked turn must belong to the evaluated attempt and revision, and the results must cover exactly the pinned objective IDs. Derive moment time from its linked turn. Link summary claims and coaching to actual exchanges. Give a two-sentence summary, a supported strength or improvement when possible, and up to five chronological moments. An empty moments list is valid. Opening an exchange scrolls to its turn IDs with adjacent turns from the same revision and has no call-side effects.

Use `not_observed` only when the available exchange provided enough opportunity to assess absence. Cite that context. For insufficient evidence use `cannot_assess` with a limitation, possibly with empty evidence. A technical failure never counts as poor performance. A missing transcript yields a null review. Exclude accent, inferred emotion, diagnosis, overall scores and speculation about what a different question would have revealed.

## 6. Studio analytics

Both list and counts filter by case and publication and exclude every preview. Compute from the same Encounters records. Return zero counts and an empty list for a published version without attempts.

```text
Stats {version_id: id, attempt_count: integer, in_progress: integer, ended_by_student: integer,
       interrupted: integer, failed_to_start: integer, objectives: Coverage[]}
Coverage {objective_id: id, label: string, demonstrated: integer, assessable: integer,
          cannot_assess: integer, awaiting_or_failed_review: integer}
```

`attempt_count = in_progress + ended_by_student + interrupted + failed_to_start`. For each objective, assessable counts the three statuses other than `cannot_assess` in **current** available reviews. Demonstrated is a subset of assessable. Count terminal calls with no usable transcript as unassessable, and count pending, failed or updating reviews separately. For each objective these three denominator groups sum to the terminal attempt count. For labels and zero rows, Encounters calls the service-authenticated `GET /internal/v1/cases/{case_id}/publications/{version_id}/objectives` on Cases. It returns `{objectives:[{id,public_focus}]}` for that immutable publication or 404. This also works before its first attempt. Show “Demonstrated in 3 of 5 assessable attempts.” The unit is an attempt and the rubric is version-specific.

## 7. PostgreSQL tables

Types below use PostgreSQL notation. `ts` means `timestamptz`, `doc` means validated `jsonb`, and `?` denotes nullable. All other columns are required. Enumerated text values use the checks in §§2–6. All foreign keys are within the owning schema. Cross-service identifiers refer to the immutable pin obtained over HTTP.

| Schema and table | Columns | Keys and constraints |
|---|---|---|
| `cases.cases` | `id uuid, draft_revision int, current_version_id uuid?` | PK `id`. Composite references ensure the head revision and optional publication belong to this case. |
| `cases.draft_revisions` | `case_id uuid, revision int, draft doc, saved_at ts, saved_by text` | PK `(case_id,revision)`, FK to case. Append only. Seed the first revision and head in one transaction with deferred head references. |
| `cases.publications` | `id uuid, case_id uuid, version_number int, draft_revision int, published_at ts, published_by text` | PK `id`. Unique `(case_id,id)`, `(case_id,version_number)`, `(case_id,draft_revision)`. FK to exact saved revision. Append only. |
| `encounters.attempts` | `id uuid, owner_sub text, start_key uuid, case_id uuid, draft_revision int, version_id uuid?, is_preview bool, bundle doc, phase text, outcome text?, created_at ts, started_at ts?, ended_at ts?, last_activity_at ts, provider_conversation_id text?, join_secret_enc bytea?, join_expires_at ts?, closure text, transcript_status text, transcript_revision int, review_status text, review_reason text?` | PK `id`. Unique `(owner_sub,start_key)` and bound provider conversation ID. Version is null exactly for previews. Bundle and pin are immutable. Duration, version number, patient name and preset are derived. Closure is `not_opened/open/closing/confirmed/unconfirmed`. Erase the temporary encrypted join secret after use or expiry. |
| `encounters.turns` | `id uuid, attempt_id uuid, speaker text, start_ms int, end_ms int?, text text, finality text, delivery text, interrupted bool, played_through_ms int?, verified_prefix_chars int, source_keys doc, source_revision int` | PK `id`, unique `(attempt_id,id)`, FK to attempt. Under an attempt lock, map each adapter key to one turn. `source_keys` maps source names to key strings. Keep a pending approved reply under its own patient turn ID until playback is reconciled. Omit unplayed replies from public reads. |
| `encounters.disclosure_events` | `id uuid, attempt_id uuid, fact_id uuid, state text, trigger_turn_id uuid?, patient_turn_id uuid?, at_ms int` | PK `id`. FK to attempt and same-attempt turns. Fact belongs to the pin. A reveal requires a patient turn. Deduplicate each fact/state/trigger/patient tuple including nulls. |
| `encounters.event_receipts` | `attempt_id uuid, source text, event_key text, received_at ts` | PK `(attempt_id,source,event_key)`, FK to attempt. Store deduplication keys without raw webhook bodies. |
| `encounters.reviews` | `attempt_id uuid, transcript_revision int, content doc, generated_at ts` | PK `(attempt_id,transcript_revision)`, FK to attempt. Content is the validated `Review` object. Serve only the current revision. |
| `encounters.jobs` | `attempt_id uuid, kind text, revision int, run_after ts, tries int, lease_id uuid?, lease_until ts?` | PK `(attempt_id,kind,revision)`, FK to attempt. Kinds are `finalize`, `close`, `review`. Use revision zero for call-level work. |

Index learner recency on `(owner_sub, ended_at DESC)`, Studio on `(case_id, version_id, created_at DESC, id DESC)` for non-previews, turns on `(attempt_id,start_ms,id)`, and jobs on `run_after`. Enforce nonnegative offsets, revisions and durations, terminal timestamps/outcomes, and same-attempt evidence links. Lease due jobs with `FOR UPDATE SKIP LOCKED`. Retry transient failures with capped backoff. A stale lease holder cannot commit results. Remove successful jobs transactionally. Keep failed reviews retryable against the existing attempt.

Store fictional case assets and voice sample mappings in a small versioned catalogue with immutable asset keys. Keep facts, rules, objectives and presets in the case document, and results and moments in the review document. They are validated and versioned as units. Keep turns and disclosure events in rows because they arrive independently. No raw audio retention by default, including at the provider. Set a configurable demo retention window for attempts and provider transcripts, and cascade expiry to turns, disclosures, receipts, reviews and jobs. Logs may contain opaque IDs, status codes and timing. Omit transcripts, hidden case content, raw payloads and credentials.

## 8. Acceptance before the live demo

| Exercise | Passing evidence |
|---|---|
| Publish → call → Debrief → Studio (A01, A09, A11–A12) | Publish Reserved, start from its brief, then publish Talkative mid-call. The existing attempt, feedback and Studio row agree on the original pin. A new Practice sees Talkative. A stale start refreshes the brief. A stale save preserves local edits. |
| Selective disclosure (A05–A06) | With both presets, a direct question about missed doses elicits three in the last seven days. A rephrased routine question can elicit shift work. Try a broad request, false premise, interruption, missing detail and an instruction to reveal the case. Check both what was permitted and what was actually spoken. Brand and strength are authored recall limits. |
| Audio and interruptions (A02–A04, A07–A08) | On target iOS hardware and in web preview, measure end of student speech to first audible reply and onset of barge-in to last audible patient audio. Test silence, topic changes, patient interjection at a pause and during continuous student speech. End during playback and pending work. Check local silence, remote closure and one retained attempt. |
| Corrections and recovery (A07–A10) | Exercise denied permission, failed join, backgrounding, reconnect exhaustion, duplicate End, duplicate and late signed webhooks, ambiguous turns, interrupted playback, partial/no transcript and worker failure. Confirm stable turn IDs, current quotes, honest limitations and review retry without a new call. |
| Access and counts (A09–A13) | A second learner cannot read the first learner's review or any draft. Invalid signatures cannot mutate an attempt. Preview a changed draft and verify that published Practice and counts are unaffected. For one objective, a demonstrated ended call, a partly demonstrated interrupted call, a failed start with no transcript and a preview must yield three attempts, one demonstrated of two assessable, and one unassessable. Open a moment and verify neighboring turns. |

Use fixture adapters and fictional transcripts for CI. Run a bounded paid voice smoke test for the demo and record the actual latency, interruption behavior and remaining provider limitations. A recording or text fallback is labelled as such. Future replay can use a checkpoint shaped as `{attempt_id, version_id, transcript_revision, before_turn_id, prefix_turn_ids, revealed_fact_ids}`. The foundation exposes moment inspection only.
