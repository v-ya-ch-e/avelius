# Tested release and recovery

The release workflow ships Case Studio, Cases, Encounters and the assessment worker together. Caddy serves the Studio export and routes API requests on the same origin at `https://doubleu.team`. Use a team-issued bearer token for protected routes. A browser on localhost or 127.0.0.1 can call the API with an explicit Authorization header. Local preflight supports GET, POST and PUT plus Content-Type and Idempotency-Key. The production proxy publishes the two fictional catalogue assets. Private service traffic uses a Compose-only TLS listener for the Encounters-to-Cases exchange. Public requests to private routes, service docs and health endpoints return 404.

## Connect a frontend

Mint a scoped token on the issuing machine using the backend environment with PyJWT and cryptography installed. Load `DEMO_PRIVATE_KEY` from the owner's protected issuer file. Choose `learner` for practice or `educator` for Studio. Hand the short-lived token to the intended developer through a private channel. Keep the issuer key on the issuing machine.

```sh
set -a
. "$HOME/.config/avelius/issuer.env"
set +a
token=$(uv run --frozen --project backend/encounters python backend/tools/demo_token.py \
  --subject frontend-dev --role learner --case 00000000-0000-0000-0000-000000000001 --minutes 30)
unset DEMO_PRIVATE_KEY
curl -H "Authorization: Bearer $token" https://doubleu.team/v1/practice
```

On first install the seed creates the Mara draft. Practice may return an empty brief until an educator publishes it. Auth and ownership checks apply to each request. Voice joins additionally depend on the private provider binding and secrets in [voice.md](voice.md).

## Deployment operations

The production environment allows the main branch. Set `AWS_BACKEND_RELEASE_ROLE_ARN`, `AWS_REGION`, `EC2_INSTANCE_ID`, `RELEASE_BUCKET`, and the protected `PRODUCTION_ENV_FILE`. The file contains the service-specific runtime and migration URLs, token verifier, service credentials and optional provider credentials. The Compose manifest supplies the private Cases URL. The separate issuer signing key stays off GitHub and EC2.

Before the integrated cutover, apply [backend-release-access.yaml](../deploy/backend-release-access.yaml) with the production instance ID, release bucket and exact GitHub production-environment subject. Use `CreateProvider=false` for the existing account OIDC provider. The release role needs push access to exactly `avelius/cases`, `avelius/encounters` and `avelius/frontend`. The instance role's existing `repository/avelius/*` pull grant covers the three tested images. A CloudFormation change set and review belong to the account owner.

A production-input change on main runs the fast Python package tests with one disposable PostgreSQL. Studio or shared-contract changes also run TypeScript and component tests. Changes confined to Markdown skip CI. Release tooling changes run fast checks and apply with the next application rollout. For a deliberate deployment of the selected main revision, choose **Avelius CI → Run workflow → deploy**.

The release job derives an immutable ECR tag from each service’s Git inputs, builds missing images, and writes their digests to `images.env`. A retry reuses previously pushed images. S3 carries the manifest, proxy, image references, checksums and activation scripts. EC2 verifies the bundle, checks the predecessor, migrates both schemas, seeds idempotently and drains the serving process. After replacement the host checks container health, worker freshness, the Studio entry page and its JavaScript, unauthenticated API rejection and private route isolation. HTTP checks use the normal TLS origin. The serving pointer advances after readiness succeeds. No learner token is required for release.

A migration or pre-start failure preserves the previous serving project. A failed replacement restores the predecessor’s manifest and runtime file, restarts the existing Compose project and checks readiness again. The first Studio upgrade can restore a previous `api.compose.yaml`; subsequent releases restore `compose.yaml`. On first install the maintenance responder recovers the HTTPS endpoint. A recovered service still produces a failed candidate run. Keep backward-compatible schema readers and the preceding release until the rollback window closes. See the [local deployment and rollback fixtures](../deploy/README.md).

The API-only predecessor serves its landing page at the apex and www. The unified release serves the Studio export. Both endpoints recover old /agt links and clear a cached redirect. The server provides the same TLS certificate volumes and private resolver listener in both formats.

## Version two runtime

Set `OPENAI_REALTIME_API_KEY` and `OPENAI_REVIEW_API_KEY` as separate secrets in the GitHub production environment to rotate them independently. During deployment each supplied secret overrides its matching runtime entry. An omitted secret preserves the corresponding entry in `PRODUCTION_ENV_FILE`. Voice, review and admission flags still control activation.

Deploy the additive schema revisions first. The API and worker use separate v2 tables and a dedicated v2 assessment queue. Start the compatible worker before enabling admissions. Keep the v1 images, runtime file and reader available during rollback. Leave the upgraded schemas in place when reverting an image. Re-enable the compatible worker to process parked v2 jobs. The API-only Caddy ingress routes step progress and Studio attempt lists to Encounters before matching the general path routes. The resolver and publication metadata are available on the private upstream listener.

| Runtime setting | Consumer and meaning |
|---|---|
| `AVELIUS_V2_REPLAY` | API. Set to 1 to enable new practice replay attempts after verification. |
| `AVELIUS_V2_ADMISSIONS` | API. Use 1 to enable new v2 attempts and tickets. Historical reads and End remain available during a drain. |
| `AVELIUS_VOICE_MODE`, `AVELIUS_REVIEW_MODE` | Independent API and worker settings. Supported values are disabled, fixture and openai. Production defaults to disabled. |
| `OPENAI_REALTIME_API_KEY`, `OPENAI_REALTIME_MODEL` | API only. Use a scoped project key and a voice-capable model approved for the English catalogue. |
| `OPENAI_REVIEW_API_KEY` | Worker only. Use a key scoped to the approved Responses project. |
| `AVELIUS_REVIEW_MODELS` | Cases and worker. Comma-separated models approved for authoring and processing. Retain models referenced by historical publications. |
| `AVELIUS_REVIEWER_POLICY_VERSION` | Cases only. Default assessment policy for steps without an explicit model choice. |
| `AVELIUS_OPENAI_PROJECT_VERIFIED`, `AVELIUS_OPENAI_RETENTION_VERIFIED` | Set to 1 after verifying project restrictions, retention and spend approval. Verify current settings for each endpoint before using fictional live calls. |
| `AVELIUS_VOICE_DAILY_CALLS`, `AVELIUS_VOICE_MAX_SECONDS` | Daily admission budget and maximum connected seconds. Set a positive daily quota or the explicit value `unlimited`. Zero disables issuance. Each session supports up to 3,600 seconds. |
| `MAX_SIMULTANEOUS_CALLS`, `MAX_GLOBAL_CALLS` | Bound concurrent admissions per subject and across the project. |
| `AVELIUS_REVIEW_DAILY_REQUESTS`, `AVELIUS_OBSERVATIONS_PER_CALL` | Worker daily Responses request budget and maximum provisional evaluations per call. An evaluation reserves two requests for scoring and evidence adjudication. The explicit daily setting `unlimited` keeps counting requests without a daily ceiling. |
| `AVELIUS_MEDIA_ORIGINS` | API. Comma-separated exact browser origins permitted to open the media socket. Native clients can present a ticket without Origin. |

Uvicorn bounds media frames to 8192 bytes and its receive queue to eight frames. A client sends a fresh one-use ticket as its first frame. Keep access logging of media URLs and bodies off. The release helper closes admission and allows connected sessions up to 30 seconds to finish before replacement. A lost session settles through the interruption path. Disable new admissions before rollback and keep a compatible reader available for retained v2 records. Provider charging depends on project pricing, audio and output length. Apply project spend controls in addition to the application request limits.

Set `AVELIUS_PROVIDER_CONFIG_VERSION` and `AVELIUS_REVIEWER_POLICY_VERSION` at publication. Fixture defaults are `realtime-en-v1` and `communication-v2`. The live profile uses `live-en-v1/gpt-live-1.1` for voice and `communication-v2/gpt-6-luna` as the default assessment policy. A step can select another approved Responses model, which Cases pins in the assignment. Save and publish a new draft revision to apply the changed default to an existing path. Historical Realtime pins retain their `realtime-en-v1/<model>` format. The worker health command checks database reachability and that its poll loop updated its heartbeat within 90 seconds. [Review model API](review.md#select-the-assessment-model)

The optional **Full acceptance** workflow runs the fixture stack, browser interactions, a learner app build and rollback rehearsal on GitHub runners. The team owns live call acceptance. [Release rehearsal](v2-upgrade.md)

The protected production environment variable `AVELIUS_PRODUCTION_LIVE=1` applies [the production voice and review settings](../deploy/production-live.env) on release. Use it after the bounded paid check and project data-control verification. Both scoped environment secrets are required. The profile enables admissions and replay, selects GPT-Live 1.1 for voice and GPT-6 Luna with medium reasoning effort for new publications by default, and leaves daily call and assessment quotas open. The standard connection settings allow one active call per learner, ten globally, and six new connections per learner per minute. Astra remains approved for existing publications and explicit selections. Removing the variable and deploying restores the values from the protected runtime file.

Apply the additive Cases migration before starting the new images. It stores draft model choices beside the existing draft document, so the previous Cases image can still read those drafts during a rollback. Pause draft edits and publication for paths with explicit choices during that rollback because the old Cases image cannot carry them forward. The single-model worker can still serve stored reviews and process pending reviews pinned to its configured model. Restore a compatible worker to process jobs pinned to other models.

## Paid acceptance run

From Avelius CI on main, select the `live_smoke` dispatch option. It builds the revision and starts a temporary PostgreSQL, TLS proxy, Cases, Encounters and worker on the runner. It publishes a fictional case and streams locally synthesized English audio with timed software playback receipts. The voice key is scoped to Encounters and the review key to the worker. The project must allow GPT-Live 1.1 and the default review model in the production live profile. The project owner confirms sharing and retention settings before dispatch. One run permits one 55-second session and four worker Responses requests. If the call fails, a separate two-request review check uses a short fictional text. Each request caps output at 4,096 tokens. The workflow reports closure and checked citations and removes disposable data. Physical iPhone audio measurements require a separate device session.
