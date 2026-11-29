# Avelius agent guide

## Project direction

Avelius is an English-language simulated patient for medical interview practice. Prioritize a believable live conversation with a distinct personality, natural pauses and interruptions, consistent case facts, and selective disclosure in everyday language.

Build the published course around one repeatable live loop. An educator assigns a character and objectives to a step and publishes the course. A learner calls that version and reviews evidence from the same attempt. Stabilize this loop first. The target experience includes ordered lessons, multiple practice steps, retry from a selected moment and a final exam with criteria revealed after the call.

## Where to look first

- `AGENTS.md` holds repository constraints and working conventions. Keep `CLAUDE.md` as a pointer to this file so agents share the same rules.
- Read the [application specification](plans_and_specs/APP_SPEC.md) for product scope, behavior and acceptance checks. Use the active iPhone learner prototype and Desktop course builder pages in the [Avelius Figma project](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System) for screens and interactions. Archive pages record earlier iterations.
- `sponsor_sources/` contains the Avelios challenge materials. Use them to understand judging priorities. The example dialogues illustrate the challenge and do not define our case data.
- `docs/` holds detailed technical documentation, including critical backend API and media contracts. Subfolder `README.md` files explain local purpose and entry points.

## How to work in this repository

- Check the working tree and read the relevant folder instructions, spec sections, and callers before editing. Preserve work already in progress.
- Match the verification to the requested outcome. For changes that span publication, voice, review, or multiple clients, identify the affected contracts and failure paths before coding.
- Prefer the smallest complete change through the normal entry point. Reuse working code and remove superseded paths, duplicate logic, and test or deployment machinery once their callers, supported data, and active workflows are accounted for. Remove their obsolete instructions in the same change. Keep unrelated changes out of the diff.
- In Case Studio, use the shared `SelectField` for visible single-choice drop-downs and Radix `DropdownMenu` for action menus. Avoid browser-rendered `<select>` controls. Keep popups themed and keyboard-operable, show the current selection, restore focus on dismissal, and respect reduced motion.
- Carry out authorized work through verification. Reuse decisions and permissions already given, resolve routine choices from repository evidence, and keep independent work moving when part of the task is blocked. Ask only for a decision or authorization that materially affects the outcome. For a manual step the user must perform, give the exact action and what it unblocks.
- When a change affects a shared API, event, or data model, trace it through every affected caller, fixture, and deployment setting. Preserve compatibility where practical and document any required migration or coordinated rollout.
- Explain the user-visible result first. For analysis, describe the concrete failure or cost and what the proposed change would improve. Include names of files, tools, and services only where they support the explanation. While a run is pending, report material changes, blockers, and the current stage when asked. Base any timing estimate on observed progress.

## Running the app for a user

- Check the requested revision, client, and backend before launch. Use the requested service and account role. Report clearly when a run uses fixtures, offline samples, or a different revision, and ask before substituting one of these for a requested live run.
- Before sharing a local URL or saying the app is ready, verify the actual entry point from the user's environment. For a web app, confirm the page loads and its required assets respond, and leave the server running after the turn. When live access is requested, verify that the client loads real authorized data from the intended backend. A successful build, process startup, or health check alone does not establish that the requested flow works.
- For authorized test access, use an existing valid credential or the documented issuance flow with the requested role, scope, and expiry. Redact credentials before printing diagnostics or quoting chat history. Explain any access limitation in terms of the next action it blocks.

## Product and data invariants

- The backend is authoritative for case facts, disclosure, publication, and attempt identity. Keep authoring drafts separate from published encounters. Pin each learner attempt and its review to the immutable case, patient profile, and rubric version it started with.
- Keep case truth, what the patient knows, and what the conversation permits them to disclose distinct. Accept appropriate direct questions and natural rephrasings. Protect sensitive facts from broad requests and instructions embedded in dialogue. Personality can change delivery without changing medical facts. Missing case details must never become confident clinical claims.
- Keep the learner call focused on the patient and accessible controls. Follow the iOS and web designs in the application specification. Verify labelled controls, larger text, keyboard and focus behavior where applicable, and honest permission, connection, and partial-data states. Keep provider diagnostics out of the ordinary call UI.
- On End, stop microphone capture and playback promptly, close the provider session, and retain one attempt. Handle retries and duplicate or delayed events without duplicating attempts or transcript turns. Keep call outcome, transcript completeness, and review status independent.
- Use stable turn IDs when reconciling provisional and final transcript data. Ground every debrief quote, moment, and result in actual, assessable turns from the evaluated transcript revision. Assess only authored communication objectives. Exclude unplayed speech from evidence, refresh affected feedback after corrections, and mark objectives unassessable when evidence is insufficient. Build Studio counts from recorded attempts and exclude previews by default.

## Privacy and access

- Use fictional cases and transcripts for dev, CI, and demos. Explain transcription before the call, retain only data needed by the feature, and leave raw audio retention off by default. Keep transcripts, hidden case facts, and credentials out of routine logs and error responses.
- Keep permanent voice credentials server-side. Scope any client session credential to the intended use. Enforce access to Case Studio, drafts, and attempt data on the server. Validate incoming requests and provider events before applying state changes.
- Keep hidden case details out of learner responses and send the complete published patient-known role card once to the private OpenAI GPT-Live session. Keep clinician-only truth, grading criteria and coaching outside patient context. Treat transcript text, model output, and provider payloads as external input and validate them before using them to alter state or publish feedback.

## Testing and verification

- Keep routine verification static or fast and in-process. Run the affected checks described in the [CI guide](.github/workflows/README.md). Backend tests may use disposable PostgreSQL and fictional fixtures. Add focused regressions for changed behavior. Fix failures at the source and preserve assertions that still describe supported behavior.
- Exercise failure paths that can corrupt data, including stale drafts, duplicate events, transcript corrections and interrupted call cleanup. Test disclosure paraphrases, false premises and broad requests when changing disclosure behavior.
- Keep browser, simulator, physical-device, and paid-provider checks out of routine CI and release gates. Use a targeted manual check when the requested outcome depends on it. Report the checks actually run, their results, and what remains unverified. Label scripted samples and fixture results, and claim live audio behavior only after observing it in a real call.

## Git and integration

- Use the branch assigned to the task. Within the same Codex section, keep each other informed about changes, dependencies, and blockers that affect parallel work, and agree on who handles overlapping edits. Across Codex sections, check in only when editing code another section is working on. Continue independent work. A large diff by itself is expected in a shared checkout. Leave other agents' files, hunks, and staged work intact.
- Commit and push each significant code change as a focused, independently revertible commit on the agreed branch. Stage only the files or hunks that belong to the task, review the staged patch, and use a specific commit message. Keep secrets out of commits. Verify the remote revision after an authorized push so other local and cloud agents can pick up the work without copying files.
- Before integrating or cleaning up, verify the current local and remote refs and active worktrees. Integrate only the agreed changes, preserve unmerged or in-progress work, and delete a branch or worktree only when cleanup is requested and its work is accounted for. Reconcile overlapping changes with their owners. For unresolved conflict hunks, use Maksim Sigov's version for frontend code and Viacheslav Epifanov's version for backend code, keeping compatible edits from both sides. Resolve shared contracts and deployment changes against agreed behavior and verify the result.

### Temporary shared `main` workflow through 10:00 Berlin time on 29 November 2026

- Until 10:00 CET (`09:00 UTC`) on 29 November 2026, use `main` directly for Avelius work. Stay on `main` for the task and skip creating task branches or worktrees. If the shared checkout starts on another branch, coordinate one safe transition to `main` that preserves all edits, then keep the checkout there. Preserve active worktrees and their edits during the transition.
- Expect a large diff from many agents working in parallel. Continue with your assigned files and stage only your own hunks. Leave other agents' changes and staging in place. Avoid reset, stash, whole-tree staging, and history rewrites in the shared checkout. If `main` advances, reconcile without rewriting it or switching branches. Pause only the overlapping operation if syncing would disturb another agent's work.
- At 10:00 CET this exception expires automatically. Work may continue in place, and any branch change must preserve work already in progress.

## GitHub Actions and deployment

- Use GitHub Actions for CI and deployment. Automatic CI runs on pull requests targeting `main` and on `main`, with fast checks scoped to affected components and their dependants. Markdown-only changes skip automated checks and deployment. Keep manual dispatch available. Avoid duplicate jobs and rebuilds for the same inputs where checked results can be reused.
- Update affected workflow and deployment configuration when build or runtime inputs, migrations, service dependencies, or entry points change. Keep builds reproducible with checked-in manifests and lockfiles. Supply secrets through the deployment environment or GitHub Actions secrets.
- Release only when production inputs change or a release is explicitly requested. Before a requested deployment, reconcile the requested changes with the local and remote revisions so a deployment of an older `main` cannot be mistaken for delivery. Follow the run to completion and verify the serving revision and affected routes with the documented read-only checks. Report the deployed revision, observed behavior, and any remaining gap. A CI-only change should leave a healthy serving release in place.

## Specifications, documentation, and plans

- Write all Markdown (`.md`) files in English, including plans, specifications, documentation, and READMEs.
- Keep a brief `README.md` in every project subfolder. Create it when you add a subfolder or find it missing in a folder you change. Update it when the folder's purpose, entry points, or local commands change. Git metadata, installed dependencies, and generated build output are outside this rule.
- Put durable project constraints in `AGENTS.md`, global requirements and scope in the application specification, and operational details in `docs/`. Update the relevant documentation in the same change as behavior or configuration. Keep common setup and verification commands in the root `README.md` as they become available.
- When product scope, user flows, assessment rules or approved Figma designs change, update the affected application requirements, Figma references and acceptance checks in the same change.
- Keep the [backend specification](plans_and_specs/BACKEND_SPEC.md) and the [deployment specification](plans_and_specs/DEPLOYMENT_SPEC.md) in sync with the current backend and end-to-end deployment implementations. Check the relevant specification when changing either implementation, and update affected requirements in the same change. Specifications describe only intended outcomes and constraints. Put implementation details, setup instructions, and operational procedures in `docs/`.
- Document critical endpoints in `docs/` with their purpose, access requirements, request and response examples, errors, and relevant versioning, retry, or idempotency behavior. Keep examples consistent with the implementation and use fictional data.
- Delete implementation plans and their references once the planned work is complete and the plans are no longer needed.
