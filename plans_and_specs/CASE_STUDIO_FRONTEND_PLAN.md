# Case Studio frontend implementation plan

Build the professor’s web client in `frontend-case-studio/` with **Next.js App Router, TypeScript and shadcn/ui**. Deliver the first vertical slice when an educator can publish Mara’s lesson through the browser and inspect the same attempt and transcript revision as the learner. Then qualify the full path, second case, exam and recovery flows. The [frontend specification](CASE_STUDIO_FRONTEND_SPEC.md) defines the eight desktop screens and their acceptance checks. The [application specification](APP_SPEC.md) governs learner behavior.

The feature branch has passed local W00–W12 qualification for authoring, synthetic calls, evidence and rollback. The release workflow owns the remaining production cutover. The acceptance record identifies the outstanding learner-safe topic field and the images and checks used for qualification. [Studio verification](../docs/studio-verification.md)

## Architecture and release boundary

| Decision | Implementation consequence |
|---|---|
| One self-contained frontend package | Keep application source, generated shadcn component source, local fonts, tests, npm manifest/lockfile, Next config, Dockerfile and package README in `frontend-case-studio/`. Shared API models stay with their backend owner. Production Compose, Caddy, release scripts and Actions stay in their existing repository locations. Consult the [previous React demo](https://github.com/v-ya-ch-e/avelius/tree/41b67f9375711c5503bd47261466f19c31dec600/frontend) for useful UI and test cases. Its token-free single-path adapter and local preview cannot satisfy the production contracts. |
| Static Next.js export behind the existing Caddy ingress | Configure `output: 'export'` and `trailingSlash: true`. Build the generic shell using Node and serve `out/` from the final Caddy image. All private reads and writes occur after authentication, against same-origin relative API paths. The build needs no educator data, API host, provider key or running backend. Use locally packaged fonts and catalogue portraits with an initials fallback. |
| Fixed page routes, runtime object identities | Export `/` (resolve current path), `/paths/` (catalogue), `/builder/?path=P&step=S`, `/characters/` and `/attempts/?path=P&step=S&publication=V` (optional `attempt=A` for detail). IDs are opaque. Keep lesson text, criteria, credentials and transcript content out of URLs. Handle save, edit, preview and confirmation as in-page actions. A direct visit or reload works for an ID created after the build. |
| API owns authorization and revisions | Client-side guards control what the shell displays. Cases and Encounters authorize every object read or write. Use separate shapes for educator draft, learner-safe preview, published metadata and attempt evidence. Server-returned revisions, decisions and scores govern the UI. Keep private data in memory, scoped to the current identity. |
| One production release | Keep `frontend` as the only Compose service publishing 80/443. Its image contains Caddy plus the export. Preserve the Cases, Encounters and worker identities, private resolver, HTTPS certificates and RDS configuration. Promote the exact tested frontend image by digest alongside the two backend images. |

Static export supports client-side fetching and a static file host. The proposed query-based pages avoid pre-enumerating paths at build time. Wrap client components using `useSearchParams` in a Suspense boundary and test the production export. Use the shadcn Next.js integration with checked-in components and Tailwind theme tokens. [Next.js static export](https://nextjs.org/docs/app/guides/static-exports) · [Next.js search parameters](https://nextjs.org/docs/app/api-reference/functions/use-search-params) · [shadcn/ui for Next.js](https://ui.shadcn.com/docs/installation/next)

## Dispatch and merge order

Use one integrator and up to three other active agents. Each packet below is a unit of assignment with exclusive write ownership, a starting interface and a passing observation. The integrator supplies the base SHA and relevant spec sections. Use separate worktrees and focused commits. Hand back commit SHA, touched paths, commands and results, fixture or service mode, and remaining dependencies. A feature packet may land on the integration branch with verified fixtures. Production enablement requires service-backed checks.

| Packet | Merge after | Owner and deliverable |
|---|---|---|
| W00 | — | Platform agent · locked Next/shadcn foundation and browser test harness |
| W01 | — | Integrator with backend contract owner · Studio wire examples, auth and integration decisions |
| W02 | W00, W01 | Data agent · scoped API client, revision-aware mutations and recovery |
| W03 | W00, W01 | Workspace agent · shell, catalogue, builder, inspector and reorder |
| W04 | W00, W01 | Character agent · catalogue, settings and reusable assignment picker |
| W05 | W02, W03, W04 | Lesson agent · practice and exam sheets and user-visible save flow |
| W06 | W01, W00 | Content agent · private case, rubric and assignment review controls mounted by W05 |
| W07 | W02, W03 | Publication agent · saved-revision preview, confirmation and idempotent publish |
| W08 | W02 | Evidence agent · publication-scoped attempts, stats and corrected transcript drill-down |
| W09 | W00, W01 | Release agent · Caddy image, local integration overlay and tested production routing |
| W10 | W05, W07, W08, W09 | Integrator · first service-backed Mara loop through the production routing |
| W11 | W06, W10 | Integrator and QA · second case, exam privacy, contention and eight-screen accessibility |
| W12 | W09, W11 | Release agent · unified CI gate, immutable deploy, verified rollback and handoff |

**Scheduling example.** Start W00 and W01 together. As soon as W00 exports a working shell, the release agent can package it while W01 finishes. After W01, prioritize W02 and W03. Start W04 in the third lane as soon as W09 frees it. W03 and W04 can use W01 examples and injected callbacks until the integrator attaches W02. Next dispatch W05, W07 and W08 as their prerequisites land. The integrator can build W06 against the agreed form interface or give it to the first free agent. W06 can merge on either side of W05. W10 needs a provisioned, valid Mara assignment and can proceed before the full content editor is wired. Start W12 pipeline preparation after W09. Activate the unified release after W11 passes.

**Shared-file ownership.** W00 owns `package*.json`, framework and test config, `components.json`, `src/components/ui/` and base theme. Later dependency or primitive additions go through that owner. W01 owns wire decisions and test vectors in coordination with backend packet C0. W02 alone owns production `src/lib/api/` and session/mutation state. W03 owns `src/features/workspace/`. W04–W08 each own their named feature directory and colocated tests. The integrator owns thin page entries in `src/app/` after W00, cross-feature composition, shared Playwright setup and cross-service smoke. W09/W12 have one release owner for Docker, Compose, Caddy and CI, coordinated with backend D1. Each agent updates its folder READMEs. Ask the owner for an interface change with one failing example and the affected consumers.

| Frontend handoff | Backend dependency for verifying the operation against real services |
|---|---|
| W02–W06 access, catalogue and writes | C0 for agreed models and v2 grants, A1 for stored drafts and reusable characters, plus the W01 path-discovery and asset agreements. |
| W07 preview and publication | A2 for the saved-revision public projection, atomic snapshot and lookup after a lost publish response. |
| W08 evidence | P1 for scoped rows and counts, E2 for revision-bound turns and R2 for current review and correction handling. |
| W09–W12 integration and release | D1 for v2 ingress. Reuse Q1 for the Mara fixture and Q2 for the second case and exam. Use V2 for an enabled live voice claim. Tie acceptance to the tested backend SHA and fixture version. [Backend packet definitions](BACKEND_PLAN.md#merge-dependencies) |

If v2 is late, W09 can verify route selection with distinguishable test upstreams and release its agent slot to W04. Repeat the routing tests against real services at W10. Keep merging UI code and running the fixture suite on the integration branch. Keep the API-only production stack serving until the corresponding real-service gates pass. When new package or container inputs land, the release owner wires their validation into CI in the same change. W12 makes those checks mandatory for unified promotion.

## Implementation packets

### W00 · Create the package and design primitives

1. At the repository root create `frontend-case-studio/`. Select a supported Node LTS and compatible released Next, React, Tailwind and shadcn CLI versions. Pin the exact Node/npm versions for contributors and CI, pin the build image by digest and commit `package-lock.json`. Configure strict TypeScript and the `@/*` alias to `src/*`. Declare `dev`, `lint`, `typecheck`, `test:unit`, `test:e2e` and `build` scripts. Use ESLint, a component test runner with Testing Library, and Playwright Chromium.
2. Initialize shadcn/ui with the Radix-based primitives used by this design. Check in Button, Badge, Card, Avatar, Breadcrumb, Sheet, Dialog, AlertDialog, Label, Input, Textarea, RadioGroup and the required sidebar controls. Keep presentation tokens in the base stylesheet. Map surface, border, text, focus, primary and mint state colors and Google Sans to [Figma page 06](https://www.figma.com/design/zoIt026PZw6BPAA2iw7O7y/Avelius-Design-System?node-id=113-4). Share an accessible right-hand sheet with scrollable content and a reachable footer.
3. Export the fixed page shells and provide loading and unknown-page states. Configure the test harness to run against the built site as well as development. Reserve test-only fixtures outside the production import tree. Add English READMEs and root setup commands alongside the package.

**Exit.** A fresh checkout passes `npm ci`, lint, typecheck, a component test, `npm run build` and a browser test that opens an exported deep link, opens and dismisses a sheet by keyboard and regains focus. Inspect `out/` for the fixed pages and hashed assets. The build succeeds with the APIs stopped.

### W01 · Freeze the handoff with Cases and Encounters

1. Start with [backend HTTP contracts](BACKEND_SPEC.md#3-http-contract), [current access conventions](../docs/access.md) and [backend work packets](BACKEND_PLAN.md#merge-dependencies). Record the HTTP method, path, access scope, input/output schema, revision and retry rules per operation. Adopt backend C0 fixtures when available. Keep provisional examples visibly test-only and reconcile them against the approved examples before service integration.
2. Settle the missing contract decisions below with the service owner. Record agreed additions in the API docs and shared fictional fixtures when the backend implements them. A missing decision blocks service acceptance for that operation. Other agents can proceed with a typed view and fixture.

   | Decision to settle | Minimum handoff to the client |
   |---|---|
   | Workspace entry and assets | Authorized path summaries, optional current path, educator display identity, case choices and assignable portrait/voice keys. Confirm delivery of protected images. |
   | Browser identity | Define acquisition, expiry, re-entry and educator grants for paths and reusable characters. For the existing team-issued bearer flow, accept the short-lived credential into memory through a masked input over HTTPS, then make a scoped read. Reload can request re-entry and resume the same URL. An existing case-only grant needs explicit v2 scope support. Keep signing keys on the issuer. |
   | Authoring and readiness | Stable IDs for steps, case revisions, characters, objectives, facts and reactions. Distinguish character default from explicit difficulty override. Return saved head, field errors, publish blockers and the reference revisions used to evaluate readiness. Identify public brief fields and the separately authorized patient-content review. |
   | Retrying writes | Agree a client operation identity or stable creation ID for added steps/characters, revision comparison for saves and publication lookup by submitted revision. Specify the outcome for a lost response, conflicting reference update and duplicate submission. |
   | Preview and evidence | Agree saved revision selection, public practice/exam preview shapes, publication list, step attempt/stat scopes, cursors, stable turn IDs and transcript/review revisions. Record a safe remedy for expired, denied or unavailable data. |

3. Supply shared fictional examples for two paths, an empty catalogue, Mara practice, Leyla teach-back, a final exam, a newly created character, a stale edit, an incomplete draft, a completed attempt and a corrected partial transcript. Give private fields distinctive fixture strings for preview isolation checks. Freeze feature interfaces for opening a selected step, changing an assignment, saving against a revision and selecting a published attempt. W03 owns builder triggers. W04 supplies the character picker. W05 owns the pending form and accepts the W06 content editor as a child. W07 and W08 receive stable selection IDs.

**Exit.** Each operation has a named service owner, typed example or explicit unresolved transport, and a corresponding failure example. The UI agents can render each page and write behavior tests without hardcoding case names or an unshipped endpoint into production.

### W02 · Implement the authenticated data boundary

1. Implement the agreed Cases and Encounters clients using relative URLs, the signed-in educator bearer, abortable requests, response validation and safe structured errors. Reject malformed or mismatched responses. Load protected portrait media with the same authorization when required and release temporary object URLs on replacement or sign-out.
2. Keep the saved snapshot, pending sheet values and published revision distinct. Key requests by educator, path and object/revision. Cancel or ignore stale completions on navigation. Clear private state on sign-out or scope loss. Prevent stale results from one editor being applied after another editor opens. Avoid browser storage or caching of private payloads.
3. Implement base-revision saves, stable operation identity across retries and confirmed-result reconciliation. For a 409, keep local edits and compare the opened revision, current head and pending values. Allow deliberate reapply or discard. Map 422 field paths to controls. On 401 recover the session and recheck scope before restoring pending edits to the same educator. Handle 403/404, offline, 429 with retry interval, 503 and ambiguous writes independently.

**Exit.** Use controlled responses to test a path switch with late data, expiry, two-tab conflict, invalid fields, failed save and a committed save/create whose response is lost. The UI preserves authorized edits and retries produce one object. Handoff includes the API facade and the mutation results consumed by each feature.

### W03 · Build the shell, catalogue and selected-step workspace

1. In `src/features/workspace/`, implement the sponsor mark, signed-in educator identity, collapsible sidebar, active destination and breadcrumbs. Resolve current path at entry or show the authorized catalogue. Use Next links/history for catalogue, builder and characters. On Back or reload recover selection by ID. Show an accessible return to the catalogue for an inaccessible path.
2. Implement the **Learning paths** table and its loading, empty and retry states. In the builder, render the ordered practice rows, final exam, selected inspector and independent collapse controls. Use stable row keys, expose selection to assistive technology and show actual effective difficulty and mode-specific criteria.
3. Move the selected practice step one position per action. Disable both invalid boundaries and keep the exam last. Submit the new order through W02, restore confirmed order on failure and retain focus by step ID. Expose add, edit, preview, publish and historical-attempt triggers to the integrator.

**Exit.** Browser tests switch between two paths, navigate Back, reload a selected step, collapse/reopen both panels and exercise first/last moves and a failed reorder. A valid empty-practice draft still offers its final-exam slot and **Add practice step**.

### W04 · Implement reusable characters

1. In `src/features/characters/`, build the responsive card grid, portrait/initials, labelled edit buttons, three metadata chips and **Add character**. Build the assignment picker used in both lesson sheets from the same scoped catalogue.
2. Bind name, voice, attitude and default difficulty to the character form. Support new and existing IDs, dirty cancellation, unavailable voice and concurrent updates. Save through W02. Refresh the catalogue, picker and affected inheriting draft assignments after confirmation.
3. Verify that an explicit override survives a later default change, including when the values were initially equal. Confirm that a published character snapshot remains readable after renaming.

**Exit.** Add a fictional character, recover from a failed save, assign it, edit it, then cancel a second edit. Check the grid, picker and inspector agree. A retried create produces one ID. The browser announces missing fields and exposes a named fallback for a missing image.

### W05 · Implement practice and exam editing

1. In `src/features/steps/`, open the appropriate shadcn Sheet with a copy of the selected assignment and its base revision. Support case title, topic, character, difficulty and mode-specific objectives or criteria in Figma order. Preserve educator-entered titles when offering topic suggestions. Confirm before replacing authored wording.
2. Selecting a new character starts at its default. Provide a distinct explicit override and a return to inheritance. Save a new practice step immediately before the exam using stable identity. Save an existing step in place, preserve selection and send every unchanged field back intact when the contract requires whole-draft replacement.
3. Keep exam criteria educator-only and explain disclosure timing. Route validation to its step and field. Wire dirty Escape, Cancel, navigation away and save failure. Provide the W06 extension point and mount it when available. Saving the combined lesson and rubric uses one consistent draft operation.

**Exit.** Add, cancel, rename, reassign and reorder practice through normal controls. Edit the final exam. Reload to verify inheritance versus override, saved order, stable IDs and persisted criteria. A stale save preserves pending input and permits a reviewed retry.

### W06 · Implement private case and rubric authoring

1. In `src/features/assignment/`, deliver a secondary detail panel reached from W05. The frontend spec leaves this layout open. Use the existing sheet hierarchy with sections for public brief, patient knowledge and assessment. Edit the parent’s pending form, so cancelling W05 also cancels these edits.
2. Select or revise the authored case. Edit learner-safe situation, task and positive duration. Capture knowledge, uncertainty, allowed disclosures and reactions separately from clinician-only facts. Display the authorized assembled assignment for review and identify conflicts against the selected character.
3. Edit any supported number of objectives by stable ID. Capture observable action, full and partial evidence, opportunity, reference targets and public practice focus. Preserve IDs across edits. Link broken references and incomplete fields to their controls. Keep exam criteria outside the learner projection.

**Exit.** Create a distinct Leyla teach-back case and rubric. Repair an identity conflict and a dangling reference. Compare results after reassignment to establish that case facts and rubric persist. Verify incomplete drafts can save when structurally valid and that publication remains blocked until ready.

### W07 · Preview the saved draft and publish it

1. In `src/features/publication/`, render the two-phone preview from the service’s public projection for the saved revision. Open on the selected step and change the brief on milestone selection. Use practice focus or the neutral exam task. Label example progress. Keep **Start conversation** visually illustrative in the baseline. Preview and **Done** preserve builder selection and create zero attempts or microphone requests.
2. Derive **Draft**/**Published** from the server’s revision relationship, including referenced content. Identify any previous live version. Resolve dirty forms before confirmation. Recheck the reviewed revision after a concurrent change. Confirm or cancel in the compact shadcn dialog.
3. Submit one publication intent. Reconcile a missing response against publication metadata. Map blocking issues to the editor, preserve the last good version and refresh status only after acknowledgement.

**Exit.** Compare practice and exam response bodies and rendered briefs with the agreed public fixtures. Cancel, double-submit, lose a response and race a character edit. Verify a single immutable publication for the accepted revision, no added preview activity and an actionable stale-revision result.

### W08 · Inspect the learner’s attempt and evidence

1. In `src/features/evidence/`, link from a published step to publication selection, paginated attempts and objective counts. Keep the two primary sidebar destinations. Respect cursor and publication scope. Distinguish true zero, loading, unavailable, previews and replay children.
2. Open the chosen attempt, read the transcript for the review’s revision, and resolve quoted evidence by stable turn ID. Present pinned patient/rubric, call outcome, transcript completeness and review status independently. Render points, full count and assessable denominator from the service.
3. On correction, invalidate the superseded highlight and reload detail plus transcript. Retry eligible failed assessment on the same attempt. With insufficient evidence, show the limitation and withhold the unsupported rating.

**Exit.** Switch publications with distinct totals, navigate two result pages, inspect neighboring turns, then receive a correction. An old quote disappears, a partial result stays labelled and review retry preserves the original attempt ID.

### W09 · Package the export and prove Caddy routing

1. Build `frontend-case-studio/Dockerfile` in two stages using the pinned Node builder and the pinned Caddy runtime from the current manifest. Run `npm ci` and the production build, copy only `out/` into the runtime web root. Exclude local credentials, environments, tests' artifacts and `node_modules` from the build context. Mount the release’s Caddyfile read-only, as today.
2. Derive the unified `deploy/compose.yaml` and `deploy/Caddyfile` from [api.compose.yaml](../deploy/api.compose.yaml) and [api.Caddyfile](../deploy/api.Caddyfile). Set the `frontend` image from `FRONTEND_IMAGE` pinned to its digest. Preserve project name `avelius-production`, apex/www, `PUBLIC_HOST` network alias, certificate volumes, private TLS listener on 8443, API health, migration profiles, worker heartbeat and service-specific env. Retain the API-only and maintenance manifests as predecessors. Coordinate route additions with backend D1.
3. Add a developer/test override, e.g. `deploy/studio.dev.compose.yaml`, for use with `backend/compose.yaml`. Resolve build and mount paths relative to the first Compose file. Serve the actual exported image plus local fixture APIs through loopback ingress. Keep disposable PostgreSQL and fixture credentials in this stack. Test multiple projects with distinct names, ports and volumes.
4. Exercise the routing matrix with the production rules and test TLS. Include a root/deep-link reload, a client-side Next navigation and a missing chunk. Explicitly serve known static page files and Next export assets. Return a real 404 for missing assets and unknown API paths. Retain the existing cache-clearing behavior of `/agt` and `/agt/` so a cached apex redirect cannot loop.

| Route class at public ingress | Expected owner or response |
|---|---|
| Existing v1 Cases, Encounters and approved catalogue assets | Current owner and existing status/headers. Preserve loopback development preflights where configured. |
| v2 Studio draft, catalogue, characters, public preview, publications and learner briefs | Cases. Forward Authorization, revision parameters, idempotency headers and error responses. Include only catalogue endpoints settled in W01. |
| v2 progress, Studio step attempts/stats, preview starts, attempt detail/transcript/retry and authenticated media upgrade | Encounters. Match these specific routes before overlapping Cases prefixes. Verify WebSocket forwarding for the backend-enabled scope. |
| Public `/internal/*`, service health/docs, unknown API/provider paths | Reject on public ingress. Test the authenticated resolver through its separate Compose-only listener. |
| `/`, fixed Studio routes, export navigation files, fonts and `/_next/static/*` | Caddy serves the export. Revalidate shell files on deployment. Permit long immutable caching only for content-hashed assets. Private API responses retain `no-store`. |

**Exit.** Validate both Compose configurations and Caddy, build the image and run the above probes through the proxy. Confirm frontend is the only public listener, TLS state survives replacement and no UI fallback turns an API denial into HTML success. Give W10 the image ID, routing revision and reproducible local commands.

### W10 · Run the first service-backed vertical slice

1. Combine the merged screens at their normal routes. Seed a fictional educator, learner and valid draft including Mara practice and an authored final-exam slot. Use the local integration stack with real Cases, Encounters, worker, migrations and fixture provider. Require the actual authoring/publication interfaces from backend A1/A2 and attempt/review/Studio reads from backend Q1/P1. A missing dependency yields a named integration gap.
2. In Playwright use Studio to save Mara, preview practice and exam, cancel once and publish. Read the learner brief through public ingress and start a fixture learner call. Republish during that call from the educator browser. Deliver fixture turns, End, wait for the debrief, then reopen the original publication, step and attempt in Studio.
3. Compare path/publication, step, case and character revisions, rubric, attempt ID, transcript revision and cited turn across the two views. Confirm a fresh start uses the newer publication. Check preview exclusion, duplicate End and an unauthorized learner’s draft request. Keep CI output to opaque IDs and pass/fail.

**Exit.** The first end-to-end report identifies one original attempt and its actual evidence across both clients. Use a learner HTTP fixture driver where the native client is unavailable. Identify that driver and synthetic audio in the report. Run the existing v1 encounter smoke as a compatibility check.

### W11 · Qualify the wider path and desktop experience

1. Through the editor, author the second case and rubric, add a character, override difficulty, reorder two practice steps and publish the final exam. Check the published learner order, effective assignments, neutral exam brief and post-completion criteria. Cross-check backend Q2 and the evidence fixtures. Inspect the learner/preview responses for private fixture markers separately from educator-only reads.
2. Use two isolated browser contexts to edit a shared revision, publish with a stale reference, drop a committed save/publish response and retry. Exercise 401, 403, 404, 409, 422, 429 and 503, offline, delayed reads, worker restart, partial transcript and correction. Verify populated, empty and unavailable states and unchanged previous publications.
3. Compare all eight named frames at 1440 px with page 06. Check narrow viewport, 200% zoom, long labels, keyboard-only operation, visible focus, modal focus return, dirty dismissal, accessible names, selection announcements and reduced motion. Keep screenshot fixtures fictional and label visual-only evidence.

**Exit.** Map each row of the [frontend acceptance table](CASE_STUDIO_FRONTEND_SPEC.md#acceptance-through-the-educator-workflow) to a passing test or an explicitly named failing gate. Baseline acceptance covers visual preview. If live educator rehearsal is enabled, add the dedicated preview-start, permission, reconnect, End and preview-exclusion tests and a bounded real-audio proof with backend V2 before enabling it.

### W12 · Extend the existing release and exercise rollback

1. Extend [the integrated CI workflow](../.github/workflows/ci.yml) under the release owner. Keep existing service, database, fixture and infrastructure gates. Add locked frontend lint/types/unit/browser/build, candidate stack smoke, proxy routing and any checked-in native suite. Build the frontend candidate once and carry that image, together with the tested backend images, through integration and publication. Preserve PR feedback. Gate production on a **push to main**, all required jobs succeeding, the protected production environment and the existing serialized deployment group. Cover docs-only main pushes as required by the [deployment specification](DEPLOYMENT_SPEC.md#github-actions-release-gates).
2. Extend [publish-api.sh](../deploy/publish-api.sh) to upload the tested frontend image and resolve `FRONTEND_IMAGE` with the Cases and Encounters digests. The `avelius/frontend` ECR repository is defined in [production.yaml](../deploy/production.yaml). The current [release role](../deploy/backend-release-access.yaml) names the other two repositories. Add the exact frontend ARN, verify the EC2 pull permission and apply the reviewed access change before cutover. Keep current OIDC, S3 release/transfer prefixes and SSM document. Upload the unified manifest and proxy config with the same SHA’s activation entry point.
3. Upgrade [activate-api.sh](../deploy/activate-api.sh) under the existing host lock. Stage and verify the candidate files and digests, run `compose config --quiet`, pull, check release freshness, run both migrations and the idempotent seed, then start the four services with bounded readiness. Verify public Studio and its assets, authenticated API reads, private-route rejection and fresh worker heartbeat. Run the write-producing W10 flow on EC2 in an isolated project with disposable DB, fixture credentials, separate TLS volumes and the same candidate digests. Advance the serving pointer only after success.
4. Explicitly handle both predecessor formats when restoring from the release directory. A new release uses `compose.yaml`; the first integrated cutover can have `api.compose.yaml` and its matching Caddyfile/images.env as predecessor. On failure restore that predecessor under the same project name and certificate volumes, or the maintenance stack on first install. Rerun readiness checks and report the candidate release as failed. Rehearse one failed upgrade and one failed post-start smoke. Guard existing tabs against missing old chunks with a recoverable reload that protects pending edits.
5. Update the root and package READMEs, affected folder READMEs, API handoff, release runbook and deployment specification in the implementation changes that introduce their inputs. Record SHA, digests, migrations, probe results and remaining live-device evidence. Remove this plan and its index entry when the full scope has shipped and durable operations are documented.

**Exit.** A PR cannot deploy. A failed or missing gate on main cannot publish a release. A passing main candidate uses the tested digests and passes EC2 verification. A failed candidate recovers the predecessor and leaves the failed run visible. [Deployment verification and recovery](DEPLOYMENT_PLAN.md#6-apply-one-release-on-ec2)

## Commands for the implementing agents

These commands are acceptance targets for the files introduced by the packets. From `frontend-case-studio/`, run `npm ci`, `npm run lint`, `npm run typecheck`, `npm run test:unit`, `npm run build` and `npm run test:e2e`. Install the locked Playwright Chromium binary in CI. W09 documents the test hostname, TLS trust and fixture environment once its overlay lands.

From the repository root, use the following checks with disposable inputs. The release agent supplies a nonsecret fixture env file defining every required Compose interpolation, including image references. Keep the two service suites and the existing v1 integration command in the [root README](../README.md).

```sh
docker build -t avelius-studio:test frontend-case-studio
docker compose -f backend/compose.yaml -f deploy/studio.dev.compose.yaml config --quiet
docker compose --env-file "$STUDIO_FIXTURE_ENV" -f deploy/compose.yaml config --quiet
docker compose --env-file "$STUDIO_FIXTURE_ENV" -f deploy/compose.yaml run --rm --no-deps frontend caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
bash -n deploy/publish-api.sh
bash -n deploy/activate-api.sh
```

W10 and W11 add their executable service-backed fixtures to the same verification workflow and document their commands beside the tests. Keep reports for component fixtures, real HTTP with synthetic voice, and measured live voice distinguishable so a handoff states exactly what the next agent can rely on.
