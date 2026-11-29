# Account authentication and course enrollment

An educator creates an account in Case Studio, opens an empty workspace, creates a course and shares one enrollment link with the class. A student opens the link on an iPhone, creates an account or signs in, and explicitly joins the course. The publication and attempt remain the source of truth for what the student practices and what the educator can review.

## Product journeys

| Journey | First screen and next action | Expected result |
|---|---|---|
| New educator | Case Studio opens **Sign in** with **Create account**. Sign-up asks for name, email and password. | Sign-up signs the educator in immediately. **Create your first course** opens the existing course creation form. Saving opens the builder. |
| Returning educator | Opening Studio again restores a valid session and loads the authorized workspace. | A new tab, reload or browser restart needs no password within the session lifetime. Studio resumes the last authorized location when available. |
| Sharing a course | The builder exposes **Invite students** once the draft exists. | The educator can copy the current link, check whether students will be waiting for publication, and replace a circulated link with a confirmation. |
| New student with a link | The iPhone shows a course invitation and offers **Create account** and **Sign in**. | The app keeps the invitation through authentication. **Enroll** confirms membership and opens Learn for that course. |
| Signed-in student with a link | The iPhone presents the invitation in the current account. | **Enroll** adds a new course. An existing membership offers **Open course**. Publication, progress and attempt eligibility are loaded from the server. |
| Student without a link | The app offers account creation or sign-in and an explicit **Try sample** entry. A signed-in empty Learn offers **Join a course**. | The student can paste a shared link or enter its code. The fictional sample and its local progress stay clearly identified. |
| Draft course | The educator shares the link before publishing. | Enrollment succeeds. Learn shows **Waiting for publication** with the course title and opens the first available lesson after publication. |
| Invalid or replaced link | iPhone and the web landing page offer a recovery path. | The learner can use a fresh link or return to Learn. Existing enrollments survive replacement. |

Use one account per normalized email with one product role in this release. A person testing both roles uses two email addresses. Assign the role on the server according to the registration endpoint. Educator registration is open to any syntactically valid email and display name, including addresses outside an institution. Email is a login identifier whose ownership is unverified. The UI represents the educator role as permission to use Studio. Registration sends no email and the release has no email-based recovery. [Application specification](APP_SPEC.md)

Use the English product language, visual tokens and navigation patterns already used by Studio and iPhone. Studio gets a responsive sign-in card with a password visibility control, inline errors, autofocus where appropriate and password-manager autocomplete. Match the Studio shell in both themes and make the first-course action the empty workspace's primary action. On iOS, use native secure input, AutoFill, Dynamic Type and VoiceOver. Keep **Appearance** available in the signed-out experience and in the account sheet. Treat loading, recoverable network failure, expired session, a valid empty account and pending publication as distinct states. [Case Studio frontend specification](CASE_STUDIO_FRONTEND_SPEC.md) · [iPhone guide](../ios/README.md)

## Architecture and session lifetimes

Today's Ed25519 team token contains the caller's role, subject and resource grants. Studio saves it in tab storage and draws new course IDs from preallocated grants. iPhone keeps a token in Keychain, derives the course picker from its claims and requires at least one course to accept the credential. Cases and Encounters both use the claims for authorization, and Encounters uses the subject for progress and attempt ownership. This makes session replacement, course creation and enrollment one coordinated change. [Current access contract](../docs/access.md) · [Studio API](../docs/studio-contracts.md) · [iPhone guide](../ios/README.md)

Cases owns account credentials, sessions, course ownership, invitations, enrollments and its existing character and publication data. Add these records to its existing PostgreSQL schema and Alembic history. Each account gets an immutable internal ID and stable product subject. Use the product subject in the existing author and attempt fields. Use name and email for account UI, with email shown only to its owner. Encounters continues to own attempts, media and reviews. Its API checks current session and course permissions through a small service-authenticated Cases API. Keep the lookup off the media frame, transcript job and provider event paths. [Backend specification](BACKEND_SPEC.md)

| Client or boundary | Credential | Proposed lifetime and behavior |
|---|---|---|
| Case Studio | Persistent opaque `__Host-avelius_session` cookie. Store a digest server-side. Set `Secure`, `HttpOnly`, `SameSite=Lax`, `Path=/` and omit `Domain`. | 30 days of inactivity, 90 days absolute. Renew inactivity on real use, with a coalesced server touch and updated cookie expiry when due. Keep the browser session server-revocable and mint a fresh session at authentication. |
| iPhone | Ed25519-signed learner access token in memory and a random rotating refresh token in device-only Keychain. | Access token expires after 10 minutes. Refresh session has the same 30-day idle and 90-day absolute defaults. Refresh on restoration and when needed through one serialized client task. |
| Legacy team access | Existing signatures and explicit legacy grants. | Bounded compatibility for existing installs, supported history and controlled fixtures. Give new account tokens a distinct issuer, audience, token purpose and key set. |
| Service and call admission | Private service credential and one-use media ticket. | Preserve their independent lifetimes and scope. A restored account session still needs the existing attempt-scoped Join admission to connect media. |

Configure session limits server-side and document the defaults. On native refresh, persist the new refresh credential before releasing queued requests. Give a retry with the same refresh operation ID a short, documented window to recover a lost response, with the successor encrypted at rest for that window and returned only for that operation while it remains current. Keep the pending operation ID with the refresh credential until that update succeeds. Reuse outside that exception revokes the token family. Separate a connection failure from an invalid session, and retry an interrupted business request only when it is safe or carries its original idempotency key. Keep account sessions independent of any open media socket. [OWASP session management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) · [RFC 9700 refresh-token protection pattern](https://www.rfc-editor.org/rfc/rfc9700.html#section-4.14)

Normalize emails consistently at signup and login, including a documented case-insensitive uniqueness rule and trimming surrounding whitespace. Preserve the entered address for display. Accept ordinary Unicode names with sensible length bounds, validate only email syntax and use a database uniqueness constraint. Use Argon2id with a maintained implementation and cost settings validated on the serving host. Start with a 15-character password minimum, a supported maximum of at least 64 characters, a common-password blocklist, paste and AutoFill. Keep client limits consistent with server validation, preserve whitespace in passwords, and apply documented Unicode normalization consistently. Rate-limit before expensive hashing with shared per-source and per-identifier limits, use a comparable verifier path for missing accounts, and apply a generic login error. Signup can report that an address is unavailable. [NIST password guidance](https://pages.nist.gov/800-63-4/sp800-63b.html) · [OWASP password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)

Use same-origin cookie requests from Studio. Require the exact allowed `Origin` and a Studio request header on every cookie-authenticated write and browser signup, login and logout. Accept JSON for auth bodies and keep credentialed cross-origin requests disabled. Disable shared caching of account, course and invitation responses. Treat logout as a server operation. Studio clears account state across tabs and iPhone invalidates its device session and clears private local data. On a network failure during logout, distinguish immediate local exit from confirmed revocation. Abort or ignore responses from a previous account generation in both clients. [OWASP session management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html) · [OWASP CSRF prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)

## Course and invite authorization

- Create courses with a server-generated ID. A single transaction records the course, its owner and the first valid draft, using the existing draft validator and defaults. Reserve owner and idempotency key together so a retry after losing the create response returns the same course. An account with zero courses can create its first course and its first character. Reuse the existing builder and character ownership rules with an account-aware creation policy.
- The educator can read and edit owned courses, manage their invitations, and inspect authorized course evidence. Course ownership, character assignment rights and historical archive grants are evaluated independently. A student needs an active enrollment for published course access and their own subject for attempt-specific results. Queries by attempt ID still enforce both rules even when no course ID appears in the client request. Keep preview attempts private to their educator and excluded from learner counts.
- Store one current, cryptographically random invite code per course, usable by multiple students. Keep a digest for lookup and, if the code is re-copyable, an authenticated encrypted copy accessible only to the owner endpoint. Generate on first use of **Invite students**. Replace the active code atomically and show the new link only after the change succeeds. Replacing a code closes that entry point and preserves roster membership. Republish the course under the same course identity and keep both memberships and pinned attempts.
- Resolve an invite to a small preview with the course title and publication readiness. Require learner authentication and an explicit enrollment write. Serialize redemption with replacement and use a unique constraint on course and learner so parallel retries create one membership. After an ambiguous response, refresh the account catalogue to discover a successful enrollment even if the link was replaced meanwhile. Rate-limit invite checks and redemption and keep private authoring and contact details out of the preview.
- Use a canonical HTTPS Universal Link under `/join`. Prefer a fragment such as `/join#code=…` so normal HTTP requests omit the code. Verify delivery of the full URL with a signed iPhone build before freezing the format. Serve the associated-domain file directly and scope it to the invite route. The web fallback offers an App Store or team-distribution destination when configured and a clear way to copy the code, install, then paste it in the app. A learner can reopen the original link after installing. Scrub the code from the landing page's visible URL once captured. Keep it out of logs, analytics, crash reports and third-party requests. [Apple guidance on associated domains](https://developer.apple.com/documentation/xcode/supporting-associated-domains)
- Apply access changes on future protected operations, with separate, explicit handling for the same owner's pending End. If account expiry or service interruption happens during a call, preserve local microphone and playback cleanup and the existing durable End retry or server settlement. After reauthenticating as the same account, resolve the original attempt and pending Ends without repeating Start. Keep enrollment and session queries outside the streaming loop and preserve attempt pins, evidence and review behavior. [Attempt contract](../docs/attempts.md) · [Media contract](../docs/v2-media.md)

## Shared API contract

The contract owner turns this route proposal into shared models and fictional examples before backend and clients start wiring behavior. Extend the existing v2 response and error conventions, with stable machine codes, retry semantics and explicit authorization. Keep existing draft, publication, attempt, replay and media schemas compatible. [Access and error conventions](../docs/access.md) · [v2 API](../docs/v2-contract.md)

| Proposed route | Caller and response |
|---|---|
| `POST /v2/auth/studio/{register,login}` | Creates an educator account or authenticates it. Returns an account projection and sets the cookie. Registration takes `display_name`, `email` and `password`. Login takes email and password. |
| `GET /v2/auth/studio/session`, `POST /v2/auth/studio/logout` | Restores account identity or revokes the browser session. Logout is idempotent and clears the cookie. |
| `POST /v2/auth/learner/{register,login,refresh,logout}`, `GET /v2/auth/learner/session` | Native JSON session operations. Register and login establish one device session, refresh rotates with a stable operation ID, and logout can revoke using a valid refresh credential after access expires. |
| `GET /v2/studio/paths`, `POST /v2/studio/paths` | List owned workspace courses and create the first revision. Use `Idempotency-Key` on create. Preserve the legacy base-revision-zero route during the compatibility window. |
| `GET /v2/studio/paths/{path}/invite`, `POST /v2/studio/paths/{path}/invite` | Read the owner's current invite state and create or replace the link through an explicit action with an idempotency key. |
| `POST /v2/enrollment/invites/resolve`, `POST /v2/enrollment/enroll` | Resolve a code supplied in the JSON body. Enroll requires a learner session and returns the course membership. Define existing membership, unavailable invite and unpublished course cases in fixtures. |
| `GET /v2/learner/courses` | Lists current enrollments with course ID, title, publication ID or pending status, and pagination if needed. iPhone discovers course membership here and checks selected entries against the server. |
| Private Cases authorization lookup | Encounters validates an account session and current role and, for path-scoped requests, a single course relationship. The private request and response carry minimal fields. Keep one bounded lookup per product request where practical, retain Encounters' local attempt-owner checks and return a retryable 503 when the authority is unavailable. |

Use 401 for invalid, expired or revoked sessions, 403 for a valid session with the wrong role, masked 404 for inaccessible resources, 409 for business conflicts, 422 for field errors and 429 with `Retry-After` for limits. Add named examples for session expiry, bad login, unavailable account, missing invite, already enrolled, pending publication and the existing stale-draft conflict. Use a shared clock test for expiry and renewal. Client transitions should distinguish the endpoint's specific error from a generic authentication failure.

## Agent ownership

The coordinator owns the contract, release sequence and cross-client acceptance. Reuse the existing five Codex chats, subject to their current edits. Create two backend agents when implementation starts. The coordinator takes deployment and release work so backend implementation can proceed in parallel.

| Agent | Assignment and code ownership | Handoff |
|---|---|---|
| Backend agent 1 | Accounts and sessions in Cases, password policy, shared principal verification and private authorization interface. Own account migrations, shared access plumbing and the safe error envelope. | Publish usable account fixtures early, then demonstrate cookie and native refresh behavior, logout and fail-closed private resolution. |
| Backend agent 2 | Course ownership, invitations, enrollments, migration mapping and Encounters authorization. Own Cases course, character and publication routes plus Encounters access at the attempt, progress, media admission, replay, transcript and evidence entry points. | Demonstrate owner isolation, parallel enroll/replace behavior and preservation of history. Agree with backend agent 1 on migration order and the private lookup in the contract phase. |
| Вася | Studio integration. Own `studio-session.tsx`, the API transport and API client, restoration, logout and account state. Integrate the two Studio feature changes. | Give Петя stable form callbacks and Андрюха typed course/invite methods. Verify authorization expiry and discarded requests when switching accounts. |
| Петя | Studio sign-in and sign-up screens in their own components and styles. Reuse the existing theme and startup treatment. Own form accessibility, password-manager behavior and error states. | Demonstrate both themes, keyboard use, validation, and successful handoff through Вася's session interface. |
| Андрюха | Empty workspace, first course creation, builder invitation control and share dialog. Own the workspace changes, copy and replace interactions and educator web copy. | Demonstrate a zero-course workspace, first draft, persistent link copy and a replaced link. Use the existing builder style and approved components. |
| Мирослав | iOS learner identity and data. Own `API.swift`, `Session.swift`, Keychain and credential refresh, course catalogue, course switching and pending Ends. | Expose stable session, invitation and course actions for Платон. Keep the access verification script and CI compiler inputs in sync. |
| Платон | iOS account and invite UI, app entry and Universal Link handling. Own new views, `AveliusApp.swift`, targeted `Learn.swift` changes, entitlements and Xcode project wiring. | Demonstrate sign-up, password AutoFill, cold and warm link handling, code paste, waiting, and both appearance settings. Verify current appearance work before editing shared files. |
| Coordinator | Shared wire models and fixtures, repository specifications, Caddy and local TLS, release wiring, web invite fallback and integration verification. | Publish the route and state contract, check real dependencies and coordinate rollout, proof and fallback. |

Name one owner for each overlapping file before edits begin. Backend agent 1 owns the next Cases migration revision and serializes the following migration with backend agent 2. Вася integrates the Studio root composition. Платон owns Xcode project entries while Мирослав owns data-layer types. Give file ownership conflicts a single integration handoff so the other agents can proceed on independent work. Agree on branch and active worktree use after checking the current instructions and refs. Each handoff lists its commit, affected contract, checks and open dependency.

## Delivery sequence

1. **Freeze the contract and the test journey.** Trace auth at every protected entry point. Agree on role/subject, ownership, API payloads, idempotency, browser and native lifecycle, data migration and Universal Link format. Commit fixtures that represent a new educator, an enrolled learner, an unrelated educator and learner, a legacy subject, a draft and a publication. Give each frontend agent the shared interface and available fictional responses.
2. **Deliver additive backend support.** Create account, session and course access tables and indexes. Implement private lookups and the two credential modes behind release configuration. Add course creation, invitations and enrollment. Keep compatibility while the clients and deployed routes catch up. Verify one disposable database upgrade from the previous schema with fictional history.
3. **Build the clients in parallel.** Enable the Studio forms, restoration and workspace journey through the existing Next.js export. iOS replaces JWT-derived course choices with authenticated enrollment reads and supports account-first and invite-first entry. Use fixtures for component and lifecycle development until staging routes are available. Owner agents integrate only the minimal seams while the builder and Learn keep their existing entry points.
4. **Join the full flow on a test stack.** Use the browser route served through TLS and a signed iPhone build for link handling. Exercise two educators and two learners, enroll before publication, then publish and complete the normal practice-to-review loop with the fixture provider. Run staged abuse-limit checks and rehearse the release switch and rollback. Verify signing, host and route prerequisites before scheduling production activation.
5. **Activate in stages.** Ship additive migrations and the private route with the old clients still operating. Release the static export, land the web fallback and associated-domain routing, and distribute the updated iOS build. First enable a controlled cohort, then open registration and sharing after the end-to-end and production usage checks pass. Retire manual credential entry and legacy verification according to supported client adoption and history migration. Remove this plan and its README entry when all delivery and retirement work is complete.

## Migration, deployment and recovery

Before activation, inventory legacy course and character access, learner subjects, archived case grants, attempt counts and supported iPhone builds. Use explicit operator-reviewed mappings from legacy subjects to new accounts. Keep the existing opaque attempt subject for mapped learner accounts so progress, reviews and replay resolve without rewriting attempt rows. Use idempotent imports with a dry-run report and transactional uniqueness checks for course ownership, memberships and archive grants. Email and name are unsuitable proof for claiming an earlier subject. For subjects with ambiguous ownership, retain legacy access under its prior scope until an operator can resolve the mapping. Require an explicit cutover for a mapped principal so an outstanding legacy credential cannot inherit new owner or membership rights.

Update the public proxy routes ahead of the static fallback and keep the authorization resolver on the private ingress. Include canonical host handling, a direct associated-domain JSON route and a local TLS equivalent. Keep signing keys, session and invite protection keys and service credentials with the owning services. Validate the migration head, Compose settings, scoped builds, health checks, and cookie and bearer authorization in release smoke. Carry keys and additive migrations through the rollback rehearsal. After account use begins, roll back to a version that can read and honor the new records, or pause new signup and enrollment while preserving existing account sessions and data.

Self-serve educators can publish their own courses and recruit accounts. The current live configuration has unlimited daily voice and review usage. Before opening the new registration routes publicly, provision finite global and per-account or per-course provider usage bounds using the existing admission and review budgets where possible. Test that session renewal, creating another course and invitation rotation cannot reset consumption and that a capped call or review shows a recoverable state. Log aggregate auth outcomes, enrollment failures and usage without credentials, raw invite values, email, transcript or case facts. Preserve a runtime way to pause new signups and enrollments independently of current access. [Deployment specification](DEPLOYMENT_SPEC.md) · [Live runtime settings](../deploy/production-live.env)

Keep the application, Studio, backend and deployment specifications in sync with the implemented behavior. Update the associated API examples, client guides and operator runbook in the owning changes. Record the Figma nodes for new account and invitation screens when approved. [Studio specification](CASE_STUDIO_FRONTEND_SPEC.md) · [Backend specification](BACKEND_SPEC.md)

## Acceptance checks

| Area | Evidence required |
|---|---|
| Account creation and persistence | Fresh educator reaches the first-course state, creates a draft and reopens the browser without another sign-in. A second tab restores the account, receives logout promptly and cannot read data after revocation. Verify cookie attributes, server renewal and both expiry boundaries with a controlled clock. |
| iPhone restoration | Fresh and existing learners get from invite to Learn. Relaunch and foreground restore a session from Keychain. Simulated expired access, simultaneous refresh, lost refresh response and revoked refresh preserve the right UI state. Account switching separates selected course, pending results and private cached state. |
| Invitation and publication | A real device opens the link cold and warm, and the browser fallback supports install then paste. Repeated enrollment keeps one membership, replaced links reject new enrollment, existing members remain enrolled, and a pending course appears after publish. Repeat after republishing and verify that a pinned attempt still points to its original version. |
| Isolation | A second educator cannot read or change the course, use its characters without a grant, rotate its invite, or inspect its evidence. An unenrolled learner cannot read the course, and an enrolled learner cannot read another learner's attempt by ID. Cover wrong role, expiry, tampered and legacy credentials, browser CSRF, private listener access and Cases authorization failure. |
| Live loop and history | Start, Join, End and inspect one attempt in both clients. Test access expiry or a temporary outage with pending End. Confirm affected review and progress point to the same subject, attempt and publication. Re-run on migrated fictional history. A production audio claim requires an authorized, observed live call. |
| Verification and release | Run the affected Python/PostgreSQL suites, Studio lint/typecheck/unit/build, iOS typecheck/project lint/course-access checks, and deployment script and Compose checks. Keep simulator, signed-device and paid-provider verification targeted and outside routine CI. Record serving revision, outcomes and any manual gap. |

[CI guide](../.github/workflows/README.md) · [Manual verification](../docs/smoke.md)

## Implementation kickoff prompt

```text
Implement the Avelius account authentication and course enrollment plan in
plans_and_specs/ACCOUNT_AUTH_AND_ENROLLMENT_PLAN.md. Own integration from the
shared contract through the educator signup, first course and invitation, and
student signup or login, enrollment and Learn. Preserve the existing real
publication, live attempt and evidence loop and historical access.

Read AGENTS.md and check the current time, refs, active worktrees and edits
before changing files. Coordinate the existing Case Studio chats Вася, Петя
and Андрюха and the iOS chats Мирослав and Платон with the file ownership
and handoffs in the plan. Explicitly delegate the two backend workstreams
to two implementation agents. Own the shared contract, fixtures, deployment
wiring and end-to-end verification in this coordinating chat. If a named
chat cannot be assigned work, preserve its edits and assign the unowned
workstream through the available agent mechanism.

First publish the route, errors and fixtures for both clients and agree on
the Cases migration order. Then carry out the plan in dependency order.
Use a persistent HttpOnly Studio cookie, automatically refreshed learner
credentials in iPhone Keychain, and live course authorization in the backend.
Use the proposed lifetime defaults. Give educators a server-owned first
course and reusable link, and support enrollment before publication with
a waiting state. Account registration takes name, email and password
without sending confirmation email.

Preserve the demo and historical compatibility window, enforce role
and object isolation, and keep the provider limits finite for the public
rollout. Verify with two accounts per role and fictional history, then
rehearse the signed iPhone and browser journey through the real entry
points. Follow the repository commit and release rules. Obtain any
required production or signing authorization at the point it is needed
and continue independent work meanwhile. Finish by recording the tested
journeys, revisions, compatibility status and remaining external blockers.
```
