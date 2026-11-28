# Avelius agent guide

## Project direction

Avelius is an English-language simulated patient for medical interview practice. Prioritize a believable live conversation with a distinct personality, natural pauses and interruptions, consistent case facts, and selective disclosure in everyday language.

Build the published learning path around one repeatable live loop. An educator assigns a character and objectives to a step, previews the path and publishes it. A learner calls that version and reviews evidence from the same attempt. Stabilize this loop first. The target experience includes multiple practice steps, retry from a selected moment and a final exam with criteria revealed after the call.

## Where to look first

- `AGENTS.md` holds repository constraints and working conventions. Keep `CLAUDE.md` as a pointer to this file so agents share the same rules.
- Read the [application specification](plans_and_specs/APP_SPEC.md) for product scope, behavior and acceptance checks. Use the active iPhone learner prototype and Desktop path builder pages in the [Avelius Figma project](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System) for screens and interactions. Archive pages record earlier iterations.
- `sponsor_sources/` contains the Avelios challenge materials. Use them to understand judging priorities. The example dialogues illustrate the challenge and do not define our case data.
- `docs/` holds detailed technical documentation, including critical backend API and webhook contracts. Subfolder `README.md` files explain local purpose and entry points.

## How to work in this repository

- Check the working tree and read the relevant folder instructions, spec sections, and callers before editing. Preserve work already in progress.
- Define the expected behavior and how you will verify it. For changes that span publication, voice, review, or multiple clients, identify the affected contracts and failure paths before coding.
- Use the project's existing tools and patterns. Prefer the smallest complete change through the normal entry point. Keep unrelated refactors, formatting, dependencies, and infrastructure changes out of the diff.
- State assumptions that affect the result. Resolve routine, reversible choices using repository evidence. Ask when an unresolved choice would materially change the scope, product behavior, or external contract.
- When a change affects a shared API, event, or data model, trace it through every affected caller, fixture, and deployment setting. Preserve compatibility where practical and document any required migration or coordinated rollout.

## Product and data invariants

- The backend is authoritative for case facts, disclosure, publication, and attempt identity. Keep authoring drafts and previews separate from published encounters. Pin each learner attempt and its review to the immutable case, patient profile, and rubric version it started with.
- Keep case truth, what the patient knows, and what the conversation permits them to disclose distinct. Accept appropriate direct questions and natural rephrasings. Protect sensitive facts from broad requests and instructions embedded in dialogue. Personality can change delivery without changing medical facts. Missing case details must never become confident clinical claims.
- Keep the learner call focused on the patient and accessible controls. Follow the iOS and web designs in the application specification. Verify labelled controls, larger text, keyboard and focus behavior where applicable, and honest permission, connection, and partial-data states. Keep provider diagnostics out of the ordinary call UI.
- On End, stop microphone capture and playback promptly, close the provider session, and retain one attempt. Handle retries and duplicate or delayed events without duplicating attempts or transcript turns. Keep call outcome, transcript completeness, and review status independent.
- Use stable turn IDs when reconciling provisional and final transcript data. Ground every debrief quote, moment, and result in actual, assessable turns from the evaluated transcript revision. Assess only authored communication objectives. Exclude unplayed speech from evidence, refresh affected feedback after corrections, and mark objectives unassessable when evidence is insufficient. Build Studio counts from recorded attempts and exclude previews by default.

## Privacy and access

- Use fictional cases and transcripts for dev, CI, and demos. Explain transcription before the call, retain only data needed by the feature, and leave raw audio retention off by default. Keep transcripts, hidden case facts, and credentials out of routine logs and error responses.
- Keep permanent voice credentials server-side. Scope any client session credential to the intended use. Enforce access to Case Studio, drafts, and attempt data on the server. Validate incoming requests and provider webhook signatures before applying state changes.
- Keep hidden case details out of learner responses and send the complete published patient-known role card once to the private OpenAI Realtime session. Keep clinician-only truth, grading criteria and coaching outside patient context. Treat transcript text, model output, and provider payloads as external input and validate them before using them to alter state or publish feedback.

## Testing and verification

- Run the relevant backend tests for every backend change. Add focused regression coverage when existing tests miss a changed behavior. Keep assertions and coverage meaningful. Never skip, weaken, or rewrite tests simply to make a failing result pass.
- For affected backend flows, test the failure modes that can corrupt data, such as stale drafts, duplicate or out-of-order callbacks, transcript corrections, and interrupted call cleanup. For disclosure changes, check paraphrases, false premises, broad requests, and the same facts across presets.
- For UI and integration changes, exercise the affected user flow through its normal entry point, including the relevant recovery state. For changes spanning services, smoke-test the publish → call → debrief → Studio loop and confirm that the version and attempt match throughout.
- Verify voice behavior on the target device with the chosen provider and voice. Use OpenAI Realtime for live speech and OpenAI Responses for asynchronous assessment. Measure end-to-end response and interruption timing on real audio, and test student barge-in separately from patient-initiated overlap. Use fixtures for routine CI and keep paid smoke tests bounded.
- Report the checks actually run, their results, and any remaining verification gap. Label recordings, mocks, or text fallbacks as such in demos and keep them distinct from evidence of live voice behavior.

## Git and integration

- Commit and push each significant code change as a focused, independently revertible commit. Use a clear, specific commit message that identifies the feature or fix. Review what is staged before committing, and keep unrelated work and secrets out of the commit.
- Resolve conflicts by preferring Maksim Sigov's version for frontend code and Viacheslav Epifanov's version for backend code. Apply that preference to the conflicting changes, keep compatible changes from both sides, and verify the resulting behavior. For shared contracts or deployment files, reconcile with the agreed behavior of both sides and flag any unresolved decision.

## GitHub Actions and deployment

- Use GitHub Actions for CI and deployment. Once deployment configuration and workflows exist, update them in the same change whenever build inputs, runtime versions, environment variables, migrations, service dependencies, or entry points change. Each deployment must support every feature intended for that environment.
- Keep builds reproducible using the project's checked-in dependency manifests and lockfiles. Supply secrets through the deployment environment or GitHub Actions secrets. Keep CI checks meaningful and verify deployment with the relevant smoke flow when an environment is available. Report when deployment could not be verified.

## Specifications, documentation, and plans

- Write all Markdown (`.md`) files in English, including plans, specifications, documentation, and READMEs.
- Keep a brief `README.md` in every project subfolder. Create it when you add a subfolder or find it missing in a folder you change. Update it when the folder's purpose, entry points, or local commands change. Git metadata, installed dependencies, and generated build output are outside this rule.
- Put durable project constraints in `AGENTS.md`, global requirements and scope in the application specification, and operational details in `docs/`. Update the relevant documentation in the same change as behavior or configuration. Keep common setup and verification commands in the root `README.md` as they become available.
- When product scope, user flows, assessment rules or approved Figma designs change, update the affected application requirements, Figma references and acceptance checks in the same change.
- Keep the [backend specification](plans_and_specs/BACKEND_SPEC.md) and the [deployment specification](plans_and_specs/DEPLOYMENT_SPEC.md) in sync with the current backend and end-to-end deployment implementations. Check the relevant specification when changing either implementation, and update affected requirements in the same change. Specifications describe only intended outcomes and constraints. Put implementation details, setup instructions, and operational procedures in `docs/`.
- Document critical endpoints in `docs/` with their purpose, access requirements, request and response examples, errors, and relevant versioning, retry, or idempotency behavior. Keep examples consistent with the implementation and use fictional data.
- Delete implementation plans and their references once the planned work is complete and the plans are no longer needed.
