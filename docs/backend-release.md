# Release and recovery

The release workflow ships Case Studio, Cases, Encounters and the assessment worker together. Caddy serves the Studio export and routes API requests on the same origin at `https://doubleu.team`. Use a team-issued bearer token for protected routes. A browser on localhost or 127.0.0.1 can call the API with an explicit Authorization header. Local preflight supports GET, POST and PUT plus Content-Type and Idempotency-Key. Private service traffic uses a Compose-only TLS listener for the Encounters-to-Cases exchange. Public requests to private routes, service docs and health endpoints return 404.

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

The API-only predecessor serves its landing page at the apex and www. The unified release serves the Studio export. Both endpoints recover old /agt links and clear a cached redirect. The server provides the same TLS certificate volumes and private resolver listener in both formats.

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
| `AVELIUS_REVIEW_DAILY_REQUESTS`, `AVELIUS_OBSERVATIONS_PER_CALL` | Worker daily Responses request budget and maximum provisional evaluations per call. An evaluation reserves two requests for scoring and evidence adjudication. The explicit daily setting `unlimited` keeps counting requests without a daily ceiling. |
| `AVELIUS_RETENTION_DAYS` | Worker. Retain attempts for 7 days by default. Accepted values are 1 through 90. |
| `AVELIUS_MEDIA_ORIGINS` | API. Comma-separated exact browser origins permitted to open the media socket. Native clients can present a ticket without Origin. |

Uvicorn bounds media frames to 8192 bytes and its receive queue to eight frames. A client sends a fresh one-use ticket as its first frame. Keep access logging of media URLs and bodies off. The release helper closes admission and allows connected sessions up to 30 seconds to finish before replacement. A lost session settles through the interruption path. Disable new admissions before rollback and keep a compatible reader available for retained v2 records. Provider charging depends on project pricing, audio and output length. Apply project spend controls in addition to the application request limits.

Set `AVELIUS_PROVIDER_CONFIG_VERSION` and `AVELIUS_REVIEWER_POLICY_VERSION` at publication. Fixture defaults are `realtime-en-v1` and `communication-v2`. The live profile uses `live-en-v1/gpt-live-1.1` for voice and `communication-v2/gpt-6-luna` as the default assessment policy. A step can select another approved Responses model, which Cases pins in the assignment. Save and publish a new draft revision to apply the changed default to an existing path. Historical Realtime pins retain their original identifiers and evidence. Publish a new draft revision under the Live profile to start new calls on such a path. The worker health command checks database reachability and that its poll loop updated its heartbeat within 90 seconds. [Review model API](review.md#select-the-assessment-model)

The protected production environment variable `AVELIUS_PRODUCTION_LIVE=1` applies [the production voice and review settings](../deploy/production-live.env) on release. Use it after project data-control verification. Both scoped environment secrets are required. The profile enables admissions and replay, selects GPT-Live 1.1 for voice and GPT-6 Luna with medium reasoning effort for new publications by default, and leaves daily call and assessment quotas open. The standard connection settings allow one active call per learner, ten globally, and six new connections per learner per minute. Astra remains approved for existing publications and explicit selections. Removing the variable and deploying restores the values from the protected runtime file.
