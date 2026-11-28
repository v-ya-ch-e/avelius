# Backend implementation plan for OpenAI patient calls

Deliver a traceable conversation first, then use the same contracts for different patients, practice replay and the final exam. The [backend specification](BACKEND_SPEC.md) defines the target and the [application specification](APP_SPEC.md) defines what the learner and educator must experience. This plan is for implementation agents. It changes no live provider configuration.

## Integration status

The v2 path loop runs through public HTTPS and WSS with isolated PostgreSQL and a background worker. The fixture suite covers Mara, Leyla, an alternative character assignment, exam visibility, progress and replay. An actual v1 image pair and a populated database exercise upgrade and application rollback. [Fixture gates](../docs/smoke.md) · [Upgrade record](../docs/v2-upgrade.md)

V2 device and provider sign-off remains open. A verified OpenAI project, explicit time and spend budget, target clients, educator sign-off for additional content and real audio measurements are required before enabling paid voice. Production infrastructure recovery also requires a deployed environment. Keep the plan through those gates.

## Original baseline and release slices

| Existing entry point | Reuse | Change in the new version |
|---|---|---|
| [Cases](../backend/cases/app), [contracts](../backend/contracts/avelius_contracts) | Optimistic draft saves, atomic publication, stable IDs, catalogue and allowlisted briefs | Compose many steps, character revisions, case-specific reactions and arbitrary rubrics into immutable path snapshots. Keep v1 readers. |
| [Start and access](../backend/encounters/app/attempts.py), [lifecycle](../backend/encounters/app/lifecycle.py) | Owner checks, idempotency, pinned bundles, close/finalize jobs | Bind mode, publication and step, issue Avelius media admission, distinguish upstream loss from client reconnect. |
| [Voice](../backend/encounters/app/voice.py), [turn policy](../backend/encounters/app/voice_policy.py) | Adapter seam, fictional examples, disclosure test questions | New private Realtime transport; compose the whole actor card before first audio. Keep the v1 adapter scoped to existing contracts while draining. |
| [Reconciliation](../backend/encounters/app/reconciliation.py), [evidence](../backend/encounters/app/review_evidence.py), [worker](../backend/encounters/app/worker.py) | Stable turns, verified prefixes, revision fencing, durable job leases | Normalize streaming identities and playout receipts; generalize evaluation beyond the local Mara criteria; add private observations and checkpoints. |
| [CI](../.github/workflows/backend.yml), [production manifests and proxy](../deploy), [API and device runbooks](../docs/README.md) | Independent service suites, disposable databases, fixture integration, gated release | Add v2 fixture, privacy probes, upgrade/rollback and media upgrade tests. Enable paid voice separately from deployment of read endpoints. |

**Slice 1.** An educator publishes a path, the learner starts Mara from its practice brief and both inspect the same attempt. Prove it with deterministic fixtures first and a bounded OpenAI device call before calling it live. Include a valid final exam in the fixture publication even when testing only the first practice step. Test different assignments with fixtures from the start.

**Slice 2.** Demonstrate a fundamentally different task (Leyla explaining next steps and checking understanding), official ratings and private exam criteria end to end. Exercise the path with at least two practice steps and one final exam. Use clinician/educator-reviewed fictional content before claiming any additional patient is ready for live use.

**Slice 3.** Deliver stable moment replay, progress and Studio aggregation with corrections and interruption recovery, then enable the supported scope for learners. Provide partial-rollout capability per feature; return an honest unavailable state for a disabled feature.

## How to dispatch work

Use one integration owner and up to three implementation lanes concurrently. The integrator may own a packet such as fixture development while lanes build against frozen examples. Start each packet from a commit containing its prerequisites; fixture authors can start against example contracts without waiting for a live service. Use separate worktrees and focused commits. Include test output, migration head, wire examples and remaining verification gaps in the handoff.

| Wave | Packets that can overlap | Merge boundary |
|---|---|---|
| 0 | C0 contract freeze; V0 transport feasibility can run concurrently using only a synthetic card | Freeze contracts before dependent schema/route implementation. The feasibility findings settle the media contract before live enablement. |
| 1 | A1 authoring; E1 attempts; V1 relay against the fake upstream. Integrator writes Q1 black-box fixtures | Wait for the owning schema heads and contract fixtures to be available on the integration branch. |
| 2 | A2 publication/projection; E2 transcript ingestion; R1 reviewer against frozen fixture snapshots | Merge A1 before A2; E1 before E2. The relay and evidence lanes integrate their event interface at Q1. |
| 3 | R2 observations/finalization; P1 progress/Studio; D1 deployment preparation. Integrator wires and runs Q1 | Q1 combines A2, E1, V1, E2 and R1/R2 plus the P1 Studio read into the actual publish → call → review flow. D1 can prepare manifests before that gate passes. |
| 4 | X1 replay; Q2 exam and second-patient validation; V2 bounded device proof for Slice 1 once privacy and smoke gates pass | Merge mode-specific negative tests and replay checkpoints before releasing wider-path features. |
| 5 | Q3 upgrade/rollback and full regression; final V2 checks for enabled clients | Release only the verified scope, after checks on the exact integrated revision. |

**Shared files.** C0 owner edits shared DTOs, fixtures and authorization claim formats. Each service has one Alembic owner who allocates revision numbers and merges migrations in order. E1 owns Encounters router mounting, common attempt models and shared transport interfaces; E2, R2 and X1 submit schema requests to E1 or take explicit sequential ownership. R2 owns worker registration, job-kind dispatch and version compatibility. D1 owns Compose, proxy, runtime variables, release scripts and CI wiring. The integrator owns cross-service harness changes and removes feature wiring only after an independent lane has handed it off. Domain agents may write their isolated router, migrations on an assigned head, unit tests and domain docs. A change to a frozen contract goes through C0 with an example and impacted consumers before merging.

**Critical path.** C0 → A1/A2 and E1 → E2; V0 → V1; R1 → R2. These and the P1 Studio read converge at Q1. Q1 plus D1 unlock the first web/device proof. X1 and P1 may continue against settled fixtures while device access or clinical approval for a second case is pending. Failures in device access block a live claim, not offline engineering work.

### Merge dependencies

A predecessor means that its interface and acceptance fixtures are merged before final integration of the dependent packet. Isolated development can begin earlier. Q3 is the full-scope release; the first bounded demo needs only Q1, D1 and the Mara portion of V2.

| Packet | Predecessors for integration | Primary handoff |
|---|---|---|
| V0 | — | Media feasibility evidence and explicit device gaps |
| C0 | V0 | Frozen v2 contract and two-task fixture set |
| A1 | C0 | Authoring storage and compatible data seed |
| E1 | C0 | Pin resolver client, lifecycle and admission |
| V1 | V0, C0, E1 | Private relay and normalized fake/real events |
| A2 | A1 | Atomic path publications, bundle and public briefs |
| E2 | E1, V1 | Transcript snapshots and delivery constraints |
| R1 | C0 | General rubric evaluator and negative examples |
| R2 | E2, R1 | Revision-fenced observer and final review |
| P1 | E1, A2, R1 | Authorized progress, Studio detail and counts |
| Q1 | A2, V1, E2, R2, P1 | Integrated first fixture call |
| D1 | V0, C0 | Proxy, runtime mode, budgets and deployment rehearsal |
| X1 | A2, E1, E2, R2 | Replay eligibility, state restoration and tests |
| Q2 | Q1, P1 | Second-task and exam acceptance results |
| V2 | Q1, D1 | Bounded device measurements for enabled scope |
| Q3 | Q2, X1, V2, D1 | Verified release, upgrade and recovery record |

## Work packets

### C0 · Contract and fixture freeze

**Owner:** contracts/integration. **Depends on:** current v1 contract and APP_SPEC. Inventory normal entry points in web/iOS prototypes, v1 HTTP docs, Studio, proxy route matching, token issuance and private Cases resolution. Freeze response/error examples for authoring, Start, Join, media events, progress, transcript, review, replay and exam visibility. Define exact media codecs/sample rates, channels, sequence and cutoff units, frame/backpressure limits, idle/heartbeat behavior and version negotiation with V0. For browsers specify how the client redeems a one-use ticket without putting permanent credentials in a WebSocket URL (for example authenticated initial frame, short admission deadline). Reject media until admission succeeds.

Provide four distinct typed projections: educator source, public brief, private actor card and private assessment input. Include sample revision and identity fields for all references. Deliver a fixture path with two distinct tasks and an exam, two characters usable on the same step, a synthetic secret marker in actor-only content and a different marker in exam criteria. Keep all existing v1 golden examples. **Exit:** both service parsers and mock client round-trip each v2 example, private keys/markers absent in public serializations. Record decisions on scope, progress policy and rating bands separately from proven contracts.

### V0 · Private media feasibility

**Owner:** voice. **Depends on:** present adapter boundary. Use a synthetic card and local fake upstream first. Probe a server-owned OpenAI Realtime WebSocket and an allowlisted client media protocol. Identify usable upstream model/voice, transcript item identities, cancellation/truncation semantics, close signals and bounded buffering. Compare required device audio formats to the relay. Capture a redacted event sequence and identify which events can substantiate full playout versus an uncertain cutoff. Feed the wire decisions to C0. **Exit:** the client cannot read the configuration or issue arbitrary provider updates; loss of upstream produces an explicit interrupted outcome. With no paid access, mark the live claims pending and keep the fake upstream available to V1.

### A1 · Authoring and database upgrade

**Owner:** Cases. **Depends on:** C0. Extend Cases models, authoring validation, seed and schema migrations. Add stable character, path and step identities, authored case content, setup for reactions and objective editing, draft snapshots and concurrency tokens. Create/update/assign/reorder with explicit role and scope checks. A change of character preserves the teaching case and prompts the author to resolve conflicting identity details. Preserve existing v1 IDs and history. Supply a repeatable additive migration or seed bridge for an existing Mara installation; do not auto-publish new path content or overwrite educator edits. **Exit:** empty and populated upgrade tests, two concurrent editors, rejected references, individually editable cases, reassignment and repeated seed all pass. Hand A2 an actual database fixture with old and new content.

### E1 · Attempt pin, identity and admission

**Owner:** Encounters core. **Depends on:** C0; use a stub v2 resolver until A2 merges. Extend private Cases client, auth checks, persisted attempt mode, parent/key fields and schema constraints. Decode historical v1 and new pins explicitly. Make Start, preview and join retries converge under locks; allocate one-use short-lived media admission, persist a binding intent, and fence simultaneous relay ownership. Fix one mapping from learner identity/attempt to provider session. Erase spent credentials. Define eligible reconnect and idempotent offline End. **Exit:** stale publication, wrong scope, duplicate Start, double ticket redemption, ambiguous upstream creation, lost join response, interrupted and never-connected calls produce the documented state. Handoff contains schema ownership for later packets.

### V1 · Realtime relay, client contract and actor behavior

**Owner:** voice. **Depends on:** V0 media design and C0; use E1's frozen admission interface. Add an OpenAI adapter beside the fixture/legacy adapter, an authenticated client media handler, private upstream connection, bounded queue/backpressure, heartbeat and release drain. Configure the full actor card once and expose only speech, safe captions and product state. Keep raw provider session and control events off learner channels; reject unknown client messages. Avoid per-turn tool calls or scoring waits. Emit normalized source identities and playout/cancellation evidence to E2. Coordinate sample client integration with web/iOS owners, including audio routes, mute and player cutoff. **Exit:** a fake streaming peer sees one card and one upstream session, can interrupt pending or playing audio, cannot overwrite case settings, and cannot retrieve either marker through control messages. Slow scoring has no effect on media progression.

### A2 · Atomic publication and public projections

**Owner:** Cases. **Depends on:** A1 and C0. Implement snapshot compilation, expected revisions, apply-once publication, private step resolve, learner path/brief and educator preview. Compose public learner data separately from actor/assessor views. Scope shared character editing and publication metadata. Preserve step IDs under reorder, verify final exam placement and detect a character edit racing publication. Add examples and error cases in the Cases API docs. **Exit:** old/current publications and previews remain distinct, exam brief and learner-mode preview reveal no grading metadata, a mid-call publish changes only later starts, incomplete drafts cannot replace the current publication.

### E2 · Streaming evidence and corrections

**Owner:** transcript. **Depends on:** C0 and E1, consuming V1 fixtures. Map provider event/item/response IDs, application turn IDs, client frame sequencing, playout acks and reconnect epochs. Implement bounded event ingestion, deduplication, stable ordering, source precedence and late-revision fencing; never persist audio frames or raw private prompts. Reconcile user transcription asynchronously with provider items. Establish full/partial/unknown delivered text rules; support interrupted turns with zero assessable patient words. Separate observed disclosure and disclosure-policy violation from the student's actions. **Exit:** out-of-order student final, duplicate deliveries, interrupted audio with no word alignment, stale client ack, disconnect and late correction reproduce the same stable transcript from fixtures. Show that a generated but unheard number cannot be quoted, disclosed in learner text or rewarded.

### R1 · Evidence-based assessment for arbitrary steps

**Owner:** assessment. **Depends on:** C0; consume immutable fixture snapshots. Add independent OpenAI Responses adapter and deterministic CI substitute. Input includes the pinned rubric and assessable dialogue, each marked with speaker, turn ID and revision. Require structured results; validate coverage, allowed status, quoted text, valid opportunity and absence of unsupported conclusions. Derive fractional scores, counts and moments on the server. Preserve old review decoding. Design a small educator-labelled evaluation set for different skills and valid paraphrases; include medically plausible yet unsupported additions. **Exit:** Mara and Leyla fixtures exercise different objectives and yield traceable judgments; invented IDs, swapped speakers, incorrect quotes, arbitrary instructions in dialogue, partial, refusal, timeout and no evidence produce honest results. Pass the 50%, 83% and empty-denominator examples.

### R2 · Background processing and visibility

**Owner:** jobs and review. **Depends on:** E2 and R1. Extend leased work without blocking the media loop. Give observations bounded input, coalescing/debounce, per-attempt and global usage caps; enqueue final review with higher priority than obsolete observations. Atomically invalidate superseded results, release expired leases, publish only current revisions and persist processing errors independently of skill outcomes. Apply visibility at every response constructor: educator draft, learner preview, active practice, active exam, completed exam and replay. Enforce review retry ownership. **Exit:** corrected transcript during an outstanding model request rejects its stale result, duplicate work converges, a slow/failed assessor cannot slow speech, and a missed provisional observation is recovered at final review. No objective list or coaching appears before exam completion.

### Q1 · First integrated Mara loop

**Owner:** integration. **Depends on:** A2, E1, V1, E2, R1, R2 and the P1 Studio read for final execution. Build fixtures and normal-entry clients earlier using C0. In a disposable Compose stack publish a path, read a practice brief, Start/Join through the public ingress, exchange fixture audio/events, interrupt an answer, end twice, review and open the same Studio attempt. Republish during the call, deliver a late correction during a worker restart, verify turn ID stability, an updated score and exactly one original attempt. Check upgrade auth at the actual proxy, exam marker absent on the wire, all actors tied to the same published step. Exercise the legacy smoke as well. **Exit:** both v1 and v2 fixture suites pass with zero external calls; record opaque IDs, revisions and pass/fail only. This marks backend integration, not live voice sign-off.

### P1 · Learn progress and Studio

**Owner:** read models. **Depends on:** C0 and E1, using A2 metadata and R1 result examples. Implement publication-scoped progress composition, per-step attempt inspection, versioned zero rows and paginated aggregates under subject/educator authorization. Differentiate ended from started/failed, preserve pending and unassessable groups. Separate factual learner activity from exam access or pass policy. Do not silently merge a step from different publications. **Exit:** test two learners, two revisions, a preview, replay, interrupted attempt, failed start, new publication with no results and late grade correction. Check denominator and isolation and show reopening detail makes no new attempts.

### X1 · Practice moment replay

**Owner:** replay. **Depends on:** E2, R2, A2 and E1. Build checkpoint lookup from parent, selected moment, stable turn boundary, evaluated revision and pin. Reconstruct only earlier heard turns and previously observed disclosures, using the same actor knowledge card. Start a separate child with its own session and lifecycle. Use an idempotency key per deliberate replay. Recheck eligibility and parent revision when committing; handle expired/deleted parent consistently with retention. **Exit:** two intentional retries start at the same prior exchange, duplicate delivery creates one child, later facts/feedback are absent from replay history, stale checkpoint yields refresh, exam retry is denied, and the original score/progress/timeline remain intact.

### D1 · Runtime, budget and deployability

**Owner:** release. **Depends on:** C0 and V0, rehearsable against fake upstream before Q1. Extend existing backend-only api.compose.yaml, api.Caddyfile, release scripts, CI workflow and local Compose. Add scoped OPENAI_API_KEY-equivalent secrets by service, voice and review model configuration, catalogue/version, fixture/live selection, project retention verification, spend/usage caps, request deadlines and relay connection limits. Keep account keys out of client builds, CI fixtures and migration containers. Document typed variables and supported media contract in docs/. Add authenticated upgrade, origin, frame limits, backpressure, graceful drain and worker freshness probes. Exercise Responses refusal/rate limit and failed Realtime handshake without production credentials. **Exit:** proxy routes both API generations, internal routes stay private, disabled/fixture mode has no paid traffic and runtime config supports the full enabled release. Follow the [deployment plan](DEPLOYMENT_PLAN.md) for OIDC, RDS, image gates and recovery.

### Q2 · Second patient, exam and isolation

**Owner:** integration with an educator for content acceptance. **Depends on:** Q1 and the P1 read contract. Publish a second fictional case with reactions/knowledge constraints and a genuinely different rubric, plus a final exam. Reassign character and override difficulty. Prove that the patient, brief, voice, assessment and educator inspection reflect that assignment. Inspect public HTTP, media control, transcripts, captions, errors, caches and logs for private-marker leakage before/during exam. Check that post-call assessment becomes visible only to its authorized reader. Test broad questions, false premises, voluntary disclosure, interrupted clarification and a learner explicitly asking the patient to score them. **Exit:** record separate actor-fidelity and learner-assessment outcomes. A case that fails the exercise stays out of the live demo. Missing editorial content does not block the Mara slice.

### V2 · Bounded live proof

**Owner:** voice with web/iOS owners. **Depends on:** Q1 and D1; Q2 before wider patient sign-off. Use a verified project, approved English voice, synthetic data, explicit cost/time cap and a private test environment. Verify actor card sent once, input/output audio, turn detection, student barge-in, pause interjection, overlap during sustained speech, background/route change, reconnect/finish and End. Measure on the device from last student sound to first patient sound and from barge-in onset to last patient sound. Report sample count, median, tail, network, device and provider configuration. Compare a slow reviewer with a healthy one; speech must continue in both. Mark unverified remote closure or word alignment honestly. **Exit:** redacted timings, behavior checks, assessment evidence and cost; record which client(s) actually passed. Unavailable hardware or credentials leave this gate pending.

### Q3 · Compatibility, rollout and rollback

**Owner:** integrator and release owner in sequence. **Depends on:** enabled feature packets, integration and V2 for paid live admission. Rehearse upgrades from a prior database with educator edits, v1 publications, historical attempts, current reviews, queued work and an active legacy session. Verify one head per schema, immutable historical reads and no misleading backfilled completion. Apply additive migrations first, then dual-read services, new job readers/workers, and only then enable v2 writers and admissions. Isolate or version queues so an old worker cannot claim unknown jobs. Drain old connections before retiring credentials. Keep rollback-compatible manifests, images, credentials, flags and readers; on rollback stop new v2 admissions, preserve new evidence and drain/park new jobs for a compatible worker. Defer removal of obsolete tables/routes until the retention and rollback windows pass. **Exit:** demonstrate old reads after upgrade and rollback, no duplicate attempts/jobs on re-enable, retained v2 attempts readable by a supported reader, fixture flow on candidate digests and a documented live gate. Update operations and client contracts when implementation ships.

## Verification and handoff

Run service suites from [backend setup](../backend/README.md) using each service's frozen lock, both Alembic histories and disposable PostgreSQL. Run the existing HTTP and encounter-loop integration suites and the new v2 equivalent through production-style routing. A stub-only pass cannot close a packet that owns an HTTP, media or deployment boundary. Client teams receive wire examples for notices, microphone denial, Start/Join/reconnect/End, revision refresh, pending/partial review, exam and replay. Deploy and device evidence use the [production requirements](DEPLOYMENT_SPEC.md).

| Acceptance area | Lead packets | Regression the integration owner must reproduce |
|---|---|---|
| Authoring, publication and access | C0, A1, A2, E1, Q1 | Concurrent reassignment/publication/Start, stale draft, unchanged historical pin and scope denial. |
| Privacy, actor and audio | V0, V1, E2, V2 | Client cannot read card or criteria; broad prompt preserves sensitive detail, authorized direct question works, interrupted words do not become evidence. |
| General assessment and exam | R1, R2, Q2 | Different rubric, volunteered fact earns no skill, wrong-speaker quote rejected, stale result fenced, exam criteria revealed after completion. |
| Progress and replay | P1, X1, Q3 | Preview and replay excluded; correction refreshes counts; new child begins at correct boundary with no later memories. |
| Operational recovery | D1, Q1, Q3 | Upstream loss, admission replay, worker restart/rate limit, mixed-version jobs and rollback preserve readable history. |

The product owner resolves repeat-attempt completion/exam eligibility and additional rating bands before those policies are enabled. The educator signs off each additional patient and rubric. The release owner verifies OpenAI account settings, supported models, concurrency/cost limits and the actual device transport. Keep each unresolved item attached to its dependent feature; continue independent packets. Remove this plan and its index entry once implementation and verification are complete.
