# Case Studio acceptance record

On 28 November 2026 the exported Studio published Mara's lesson and reopened the original learner attempt after a second publication changed its patient during the call. Chromium drove the educator UI. A learner HTTP and WebSocket driver exercised the same HTTPS origin. Cases, Encounters, PostgreSQL and the assessment worker ran in Docker. Media used synthetic PCM, deterministic patient replies and fixture assessment.

## Publication and evidence

| Identity | Observed value in the first service milestone |
|---|---|
| Path | `79b601fc-7b70-4dc7-bffc-0581dbeb6b18` |
| Original publication | `de5dce88-99b4-48a4-99d2-d7c1c45faf39`, version 1 |
| Step and published rubric | `00000000-0000-0000-0000-0000000003e9` at publication version 1 |
| Case | `00000000-0000-0000-0000-000000000001`, revision 1 |
| Character | `00000000-0000-0000-0000-0000000003f3`, revision 1 |
| Original attempt | `7418c924-bb45-4c78-a909-89959651c6d6` |
| Evaluated transcript | Revision 18, cited turn `56797236-7d3a-5988-bc56-81f505aab5ed` |

The learner debrief and Studio agreed on the objective IDs, quote and transcript revision. A new attempt received the replacement assignment. The original cohort counted one attempt after preview, a cancelled publication and repeated End. The Leyla teach-back attempt `786e2fd5-cb60-4e6c-83db-f027bb0adea2` demonstrated both authored objectives at transcript revision 13. Exam attempt `11e7c984-3bef-4919-a170-a830a6006f66` received 83% on three assessable criteria at revision 18. The completed exam review was the first learner response to expose the criteria. [Service browser journeys](../frontend-case-studio/tests/service/studio-loop.spec.ts)

A second educator session created a distinct patient identity and case, public focus, reaction and rubric through the editor. Cases rejected a dangling reference and blocked publication on an identity conflict. After the repairs, path `fd0ae2a0-7656-4f99-8958-ba9f73469e8f` published case `523e5a3e-7157-4a87-ad66-d61d8c9a0763` in publication `61e84699-abd2-4466-a53a-9af4212155ee`. Changing the reusable character preserved the historical publication and required the author to acknowledge the new defaults. [Service authoring and recovery journeys](../frontend-case-studio/tests/service/authoring.spec.ts)

## Educator workflow checks

The references below map to the [workflow acceptance criteria](../plans_and_specs/CASE_STUDIO_FRONTEND_SPEC.md#acceptance-through-the-educator-workflow). Browser fixtures provide controlled failure responses and fictional design content. Service tests send real HTTP requests and compare the resulting stored records.

| Educator action | Verification |
|---|---|
| Enter and switch paths | Exported-browser tests cover authentication before the first private read, deep links, switching paths, reload, and empty and unavailable catalogues. Component tests cover collapse controls and an exam-only path. [Export tests](../frontend-case-studio/tests/e2e/export.spec.ts) · [Workspace tests](../frontend-case-studio/src/features/workspace/workspace.test.tsx) |
| Add or edit a character | Service authoring creates and assigns a character, then changes its defaults. Component checks cover cancelled input, retried creation with one stable ID and a named fallback portrait. [Character tests](../frontend-case-studio/src/features/characters/characters.test.tsx) |
| Author and reorder | Component tests cover inserting before the exam, boundaries and failed saves. Browser and service tests verify the published order, private exam criteria and an explicit override that initially equals the default. [Step tests](../frontend-case-studio/src/features/steps/steps.test.tsx) · [Desktop checks](../frontend-case-studio/tests/e2e/desktop.spec.ts) |
| Validate two lessons | The learner service driver compares the original and reassigned teach-back rubric. Service authoring creates a new case and rubric, reviews its patient-known content, saves incomplete work and repairs its references. [Authoring checks](../frontend-case-studio/tests/service/authoring.spec.ts) |
| Inspect and cancel | Service tests inspect the saved learner projection, switch to the exam, cancel publication and verify zero additional attempts. The preview uses the neutral exam task and has no wired call action. [Mara journey](../frontend-case-studio/tests/service/studio-loop.spec.ts) |
| Publish under contention | Two real educator contexts produce a stale save, a character-revision conflict and lost responses after committed saves and publication. Cases retains one publication for the accepted revision. [Concurrency checks](../frontend-case-studio/tests/service/authoring.spec.ts) |
| Follow one real attempt | The Mara journey above compares pinned case, character, rubric, revision and cited turn across both clients. It also rejects reuse of a spent ticket while the original connection continues. [Service driver](../frontend-case-studio/tests/service/driver.ts) |
| Exam boundaries and evidence recovery | The service exam checks pre-call, active and completed responses. Backend integration stops the worker, delivers a correction and verifies reassessment on restart. Component tests cover partial evidence, pagination, superseded quotes, insufficient evidence, retry, and unavailable counts. [Backend integration](../backend/encounters/tests/integration/test_path_loop.py) · [Evidence components](../frontend-case-studio/src/features/evidence/evidence.test.tsx) |
| Access and accessibility | Real APIs enforce learner and peer scope. Fixture checks cover expiry, object removal, late replies, offline, rate limits and service errors. Keyboard-only traversal at 660 × 620 and 125% text covers selection, assignment, reorder, exam, preview and publication. The 1440 px desktop checks also exercise zoom, named controls, focus return and reduced motion. [Keyboard journey](../frontend-case-studio/tests/e2e/keyboard.spec.ts) · [Browser recovery checks](../frontend-case-studio/tests/e2e/export.spec.ts) · [Session tests](../frontend-case-studio/src/lib/api/client.test.tsx) |

The eight 1440 px views were compared with the active Figma page using fictional screenshots. Row counts, authorized characters, path titles and readiness reflect the loaded data. Preview displays the title, patient, duration and projected practice focus or neutral exam task. The separate topic label requested in the educator preview specification has no field in the v2 learner brief. A learner-approved topic in the Cases projection is required before that label can be displayed. [Desktop design reference](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System?node-id=113-4) · [Public brief contract](../backend/contracts/avelius_contracts/v2.py)

## Packaging and release

The final production export was built from Studio source `ae74fde`. Locked installation, ESLint, strict TypeScript, 49 unit and component tests and 14 Chromium export checks passed. The static output scan found no educator fixture credential or private test marker. The backend candidates use the runtime source from `f38dd66`. These local manifest digests identify the images used for the candidate gate.

| Image | Local manifest digest |
|---|---|
| Studio and Caddy | `sha256:17457f2ba6567b795121204d1e51b2f836dd3db8b8070e189b51bb97a06155e2` |
| Cases | `sha256:df5a6b21b04bf4aaabf54e89f251959e42e9d4414dc412c2f275dccac8c245db` |
| Encounters and worker | `sha256:c8fd13527270efec2ee65f333e2f7765d586d88aa51754973b9a1ff44564e8e9` |

All four Chromium service journeys passed inside the release verification container with these images. In that final run Mara's attempt `f963b415-bd38-4679-9aec-cb617c500b1a` retained publication `b07903fe-f5f2-4e09-b61e-98b460729762`. Both clients agreed on transcript revision 18 and cited turn `bd817442-213d-5753-8391-2283a63e7ad2`. [Candidate smoke entry point](../deploy/studio-candidate-smoke.sh)

Both migrations reached their checked-in heads, `cases_0003` and `encounters_0004`, and the idempotent seed completed. Local checks exercised the production Caddy export, deep links, cache headers, missing chunks, scoped HTTP, private TLS, WebSocket admission and worker heartbeat. The v1 encounter compatibility suite and the v2 published-path suite passed. The local rollback drill injected a failed migration and failed post-start verification, then checked service readiness with each predecessor manifest. [Local commands](../README.md) · [Release and rollback procedure](backend-release.md)

The production workflow requires a release-eligible push to main, qualified image digests and the protected production environment. The release role must have access to the frontend repository and the host must pass lightweight HTTPS and worker readiness checks before promotion. The release workflow owns EC2 activation, verification and the production pointer. Target-device microphone, speaker, interruption timing and paid provider assessment require separate live evidence. [Release roles and inputs](backend-release.md) · [Device verification](v2-media.md)
