# Release and recovery

The release workflow ships Case Studio, Cases, Encounters and the assessment worker together. Caddy serves the Studio export and the API at `https://doubleu.team`. Studio uses a same-origin cookie. The learner app uses a short-lived bearer renewed by its device credential. Existing scoped team bearers continue to work during migration. Private service traffic uses a Compose-only TLS listener for the Encounters-to-Cases exchange. Public requests to private routes, service docs and health endpoints return 404. [Session and enrollment contract](account-api.md)

## Connect a frontend

Mint a scoped token on the issuing machine using the backend environment with PyJWT and cryptography installed. Load `DEMO_PRIVATE_KEY` from the owner's protected issuer file. Choose `learner` for practice or `educator` for Studio. Hand the short-lived token to the intended developer through a private channel. Keep the issuer key on the issuing machine.

```sh
set -a
. "$HOME/.config/avelius/issuer.env"
set +a
token=$(uv run --frozen --project backend/encounters python backend/tools/demo_token.py \
  --subject frontend-dev --role learner --path 00000000-0000-0000-0000-0000000003e8 --minutes 30)
unset DEMO_PRIVATE_KEY
curl -fsS -H "Authorization: Bearer $token" \
  https://doubleu.team/v2/paths/00000000-0000-0000-0000-0000000003e8
```

The example uses the fictional starter path grant. Its learner read returns 404 until an educator publishes it. For a published path, use its returned publication ID in `GET /v2/paths/{path}/progress?publication_id=P`. The same grant works on iPhone. [Frontend integration and credentials](frontend-backend-handoff.md)

## Deployment operations

The production environment allows the main branch. Set `AWS_BACKEND_RELEASE_ROLE_ARN`, `AWS_REGION`, `EC2_INSTANCE_ID`, `RELEASE_BUCKET`, and the protected `PRODUCTION_ENV_FILE`. The file contains the service-specific runtime and migration URLs, token verifier, service credentials, `JOIN_ENCRYPTION_KEY` and optional provider credentials. Encounters uses the join secret to sign one-use media tickets and requires at least 32 characters. The Compose manifest supplies the private Cases URL. The separate issuer signing key stays off GitHub and EC2.

When provisioning the release workflow, apply [backend-release-access.yaml](../deploy/backend-release-access.yaml) with the production instance ID, release bucket and exact GitHub production-environment subject. Use `CreateProvider=false` for the existing account OIDC provider. The release role needs push access to exactly `avelius/cases`, `avelius/encounters` and `avelius/frontend`. The instance role's existing `repository/avelius/*` pull grant covers the three tested images. A CloudFormation change set and review belong to the account owner.

A production-input change on main runs the fast Python package tests with one disposable PostgreSQL. Studio or shared-contract changes also run TypeScript and component tests. Changes confined to Markdown skip CI. Release tooling changes run fast checks and apply with the next application rollout. For a deliberate deployment of the selected main revision, choose **Avelius CI → Run workflow → deploy**.

The release job derives an immutable ECR tag from each service’s Git inputs, builds missing images, and writes their digests to `images.env`. A retry reuses previously pushed images. S3 carries the manifest, proxy, image references, checksums and activation scripts. EC2 verifies the bundle, checks the predecessor, migrates both schemas, seeds idempotently and drains the serving process. After replacement the host checks container health, worker freshness, the Studio builder and a referenced JavaScript asset, HTTP 401 without credentials on the Studio catalogue and learner path and progress routes, and HTTP 404 for the private resolver on the public origin. HTTP checks use the normal TLS origin. The serving pointer advances after readiness succeeds. No learner token is required for release.

A migration or pre-start failure preserves the previous serving project. A failed replacement restores the predecessor’s manifest and runtime file, restarts the existing Compose project and checks readiness again. The first Studio upgrade can restore a previous `api.compose.yaml`; subsequent releases restore `compose.yaml`. On first install the maintenance responder recovers the HTTPS endpoint. A recovered service still produces a failed candidate run. Keep backward-compatible schema readers and the preceding release until the rollback window closes.

The canonical host serves Studio and the legacy /agt recovery route. The `www` host redirects to the canonical host. Existing predecessor manifests own their TLS and routing behavior during rollback.

Encounters migration `encounters_0007` adds a private review flag for recaps that passed verification. It defaults to false for existing reviews and stays compatible with the previous image during rollback.

## Account rollout

Set the three account keys as separate secrets in the protected GitHub production environment. Set `AVELIUS_ACCOUNTS_ROLLOUT` to `prepare` for the first account-enabled release with signup and enrollment closed. Change it to `open` and deploy the same revision after the prepared release passes verification. Leave `AVELIUS_ACCOUNTS_ROLLOUT` unset to use the account settings in `PRODUCTION_ENV_FILE` for a separately managed rollout.

1. Deploy the additive `cases_0007` and `cases_0008` migrations with the account flags off. Inventory existing path and character grants, archive grants, learner subjects, memberships, attempts and supported builds. Apply only operator-reviewed legacy mappings. Verify a dry run against the proposed course, owner, legacy subject and new account IDs before an explicit cutover. Existing attempts keep their IDs, subject and publication pins.
2. In the protected runtime file supply a base64 32-byte Ed25519 private seed as `AVELIUS_ACCOUNT_SIGNING_KEY` and separate Fernet keys for `AVELIUS_ACCOUNT_PROTECTION_KEY` and `AVELIUS_INVITE_ENCRYPTION_KEY`. Keep these values stable across all account-compatible releases. Enable `AVELIUS_ACCOUNTS_ENABLED=1` with `AVELIUS_SIGNUP_ENABLED=0` and `AVELIUS_ENROLLMENT_OPEN=0`. Use the same flag in Cases and Encounters. `AVELIUS_ACCOUNT_IDLE_DAYS`, `AVELIUS_ACCOUNT_ABSOLUTE_DAYS`, `AVELIUS_ACCOUNT_ACCESS_SECONDS` and `AVELIUS_ACCOUNT_REFRESH_REPLAY_SECONDS` default to 30, 90, 600 and 30. Caddy routes the resolver only through the private listener.
3. For production, set the optional `AVELIUS_IOS_APP_ID` variable in the protected GitHub `production` environment to the exact `application-identifier` in the distributed build's signed entitlements. The workflow overrides that entry alone and uses the `PRODUCTION_ENV_FILE` value when the variable is empty or unset. The release check verifies the configured identifier in the `/join` association and in Password AutoFill. You can also set `AVELIUS_IOS_INSTALL_URL` in `PRODUCTION_ENV_FILE` to an HTTPS distribution URL. For staging, set `AVELIUS_IOS_APP_ID` in the stack and build the isolated app with `AVELIUS_SERVICE_HOST` set to the same hostname. Verify `/.well-known/apple-app-site-association` and `/join` from a browser. Check the doubleU branding in both appearances and open a Universal Link from another app with the signed build closed and already running. With no configured ID, Caddy serves empty association lists. [Rehearsal checklist](smoke.md#accounts-and-enrollment)
4. Rehearse opening signup and enrollment on an isolated HTTPS stack, including browser and native session recovery and the same published attempt in both roles. Check daily voice issuance and review budgets globally and by stable subject. After rollout approval, open `AVELIUS_SIGNUP_ENABLED` and `AVELIUS_ENROLLMENT_OPEN` independently. Once sessions and memberships exist, keep `AVELIUS_ACCOUNTS_ENABLED=1` and keep the same protection keys. Pause new signup and enrollment or restore a compatible predecessor while retaining new account and membership records. An older binary without account support cannot serve as that predecessor.

## Voice and assessment settings

Set `OPENAI_REALTIME_API_KEY` and `OPENAI_REVIEW_API_KEY` as separate secrets in the GitHub production environment to rotate them independently. During deployment each supplied secret overrides its matching runtime entry. An omitted secret preserves the corresponding entry in `PRODUCTION_ENV_FILE`. Voice, review and admission flags still control activation.

The release applies migrations before starting the API and worker. Keep additive schema changes in place when reverting an image. Restore the predecessor’s runtime file and use a compatible worker to process queued course reviews. Cases revision `cases_0005` adds lesson layouts alongside the existing draft document. Revision `cases_0006` stores lesson descriptions per draft revision without changing the layout format used by preceding releases. Deploy Studio and Cases together. The predecessor can read the stored step order and lesson titles through the legacy fields. A preceding Cases release can omit new lesson metadata when saving a revision. Pause authoring during such a rollback to preserve the lesson structure and descriptions. The current release serves retained single-case records through the [read-only archive](attempts.md#historical-single-case-attempts).

| Runtime setting | Consumer and meaning |
|---|---|
| `JOIN_ENCRYPTION_KEY` | API. Required secret of at least 32 characters for signing one-use media tickets. |
| `AVELIUS_V2_REPLAY` | API. Set to 1 to enable new practice replay attempts after verification. |
| `AVELIUS_V2_ADMISSIONS` | API. Use 1 to enable new v2 attempts and tickets. Historical reads and End remain available during a drain. |
| `AVELIUS_VOICE_MODE`, `AVELIUS_REVIEW_MODE` | Independent API and worker settings. Supported values are disabled, fixture and openai. Production defaults to disabled. |
| `OPENAI_REALTIME_API_KEY`, `OPENAI_REALTIME_MODEL` | API only. Use a scoped project key and the configured `gpt-live-1.1` model. |
| `OPENAI_REVIEW_API_KEY` | Worker only. Use a key scoped to the approved Responses project. |
| `AVELIUS_REVIEW_MODELS` | Cases and worker. Comma-separated models approved for authoring and processing. Retain models referenced by historical publications. |
| `AVELIUS_REVIEWER_POLICY_VERSION` | Cases only. Default assessment policy for steps without an explicit model choice. |
| `AVELIUS_OPENAI_PROJECT_VERIFIED`, `AVELIUS_OPENAI_RETENTION_VERIFIED` | Set to 1 after verifying project restrictions, retention and spend approval. Verify current settings for each endpoint before using fictional live calls. |
| `AVELIUS_VOICE_DAILY_CALLS`, `AVELIUS_VOICE_MAX_SECONDS` | Daily admission budget and maximum connected seconds. Set a positive daily quota or the explicit value `unlimited`. Zero disables issuance. Each session supports up to 3,600 seconds. |
| `MAX_SIMULTANEOUS_CALLS`, `MAX_GLOBAL_CALLS` | Bound concurrent admissions per subject and across the project. |
| `AVELIUS_REVIEW_DAILY_REQUESTS`, `AVELIUS_REVIEW_DAILY_REQUESTS_PER_SUBJECT` | Worker final review budget per UTC day. A provider-backed evaluation reserves two requests for grading. A two-sided transcript can use two more requests from the remaining allowance for an independently verified recap. If the extra reservation fails, the worker uses the local recap. The explicit global setting `unlimited` keeps counting requests without a global daily ceiling. |
| `AVELIUS_LIVE_REVIEW_DAILY_REQUESTS`, `AVELIUS_LIVE_REVIEW_DAILY_REQUESTS_PER_SUBJECT`, `AVELIUS_OBSERVATIONS_PER_CALL` | Separate live budget per day, per subject and per attempt. Each provisional check reserves one request. The global live budget defaults to zero and the per-attempt limit defaults to 16 with an allowed range of 0–32. |
| `AVELIUS_RETENTION_DAYS` | Worker. Retain attempts for 7 days by default. Accepted values are 1 through 90. At expiry, preserve a completion marker for each qualifying published step and delete the attempt and its evidence. |
| `AVELIUS_MEDIA_ORIGINS` | API. Comma-separated exact browser origins permitted to open the media socket. Native clients can present a ticket without Origin. |

Uvicorn bounds media frames to 8192 bytes and its receive queue to eight frames. A client sends a fresh one-use ticket as its first frame. Keep access logging of media URLs and bodies off. The release helper closes admission and allows connected sessions up to 30 seconds to finish before replacement. A lost session settles through the interruption path. Disable new admissions before rollback and keep a compatible reader available for retained v2 records. Provider charging depends on project pricing, audio and output length. Apply project spend controls in addition to the application request limits.

Set `AVELIUS_PROVIDER_CONFIG_VERSION` and `AVELIUS_REVIEWER_POLICY_VERSION` at publication. Fixture defaults are `realtime-en-v1` and `communication-v2`. The live profile uses `live-en-v1/gpt-live-1.1` for voice and `communication-v2/gpt-6-luna` as the default assessment policy. A step can select another approved Responses model, which Cases pins in the assignment. Save and publish a new draft revision to apply the changed default to an existing path. Historical Realtime pins retain their original identifiers and evidence. Publish a new draft revision under the Live profile to start new calls on such a path. The worker health command checks database reachability and that its poll loop updated its heartbeat within 90 seconds. [Review model API](review.md#select-the-assessment-model)

The protected production environment variable `AVELIUS_PRODUCTION_LIVE=1` applies the production voice and review settings on release. Use it after project data-control verification. The profile enables admissions and replay, selects GPT-Live 1.1 for voice and GPT-6 Luna with low reasoning effort for final reviews by default, and caps voice at 200 admissions per UTC day globally with 20 per subject. Final review reserves up to 1,200 provider requests daily with 120 per subject. The provisional GPT-6 Luna observer uses reasoning effort `none` and can check up to 32 times per attempt, with up to 800 requests daily and 64 per subject. Session renewal, additional courses and invitation changes preserve the subject and its limits. The standard connection settings allow one active call per learner, ten globally and six new connections per learner per minute. Removing the variable restores the protected runtime settings on the next deployment. [Production live profile](../deploy/production-live.env)

Encounters migration `encounters_0005` adds fields for client opt-in and automatic completion. The current reader displays a distinct outcome, and a predecessor can still read the underlying successful attempt and its course progress. A release with the live progress route verifies that it returns 401 without a learner credential.
