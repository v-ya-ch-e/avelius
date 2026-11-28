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

The production verifier needs a read-only learner token from the issuer with the seeded Mara case grant. Supply it using the production environment secret `RELEASE_SMOKE_LEARNER_BEARER` or the matching protected release dotenv entry, with sufficient remaining lifetime to reach the HTTPS smoke. When rotating issuer or verification keys, also supply a fresh `RELEASE_ROLLBACK_LEARNER_BEARER` with the same read grants under the previous issuer. Activation verifies the predecessor's credential while it still serves and strips both bearer values from its stored runtime file. CI and the isolated EC2 acceptance stack use their own disposable issuer.

A push to main that changes production inputs qualifies all available client, service and infrastructure suites. PRs and manual checks can exercise the same candidate. The deployment job accepts a successful main push. A Markdown-only main change runs change detection. Re-run a failed main push's jobs in Actions to retry that candidate. The publisher compares newer main revisions for superseding release inputs and the host checks the serving run sequence under its activation lock.

GitHub uploads the tested Cases, Encounters and Studio images to immutable ECR SHA tags and writes the resolved digests into `images.env`. Before its first ECR upload the job conditionally creates a private verified-input receipt for the SHA, containing the location and checksum of all three tested image archives and the browser/PostgreSQL runner. Retain that receipt and its archives while this SHA is eligible for retry. Subsequent runs restore the original verified artifacts even if the rebuilt Next export acquired a different build ID. An existing ECR SHA tag must resolve to the recorded image configuration. The publisher stages those references, the corresponding manifest and proxy, SHA checksums and a verification-only browser/PostgreSQL bundle under the release’s private S3 prefix. SSM verifies these files and digests, pulls the candidate, migrates both schemas, seeds the fictional data idempotently and drains active admissions before replacement.

After replacement the host checks the exported builder and a referenced chunk, protected Practice and latest-attempt reads, private route rejection, missing and repeated invalid media admission via WSS, and worker heartbeat. It starts the exact three candidate digests with separate local TLS volumes, fixture credentials and an ephemeral PostgreSQL on the host, runs the backend release-host proof and repeats the browser/learner acceptance check with a consumed fixture ticket and synthetic media. Production activation and rollback allow up to 220 seconds for container readiness on the burstable EC2 host. The worker checks its database and heartbeat every 15 seconds. The isolated backend proof allows up to 200 seconds for cold service startup. Readiness still requires healthy APIs, database access and a recent worker heartbeat. The release directory becomes current only after both checks pass. Sensitive response bodies stay out of the logs. The temporary runtime transfer is removed by version after SSM returns.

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
| `OPENAI_REVIEW_API_KEY`, `AVELIUS_REVIEW_MODEL`, `AVELIUS_REVIEW_MODELS` | Worker only. The selected Responses model must be in the comma-separated approved list. |
| `AVELIUS_OPENAI_PROJECT_VERIFIED`, `AVELIUS_OPENAI_RETENTION_VERIFIED` | Set to 1 after verifying project restrictions, retention and spend approval. Verify current settings for each endpoint before using fictional live calls. |
| `AVELIUS_VOICE_DAILY_CALLS`, `AVELIUS_VOICE_MAX_SECONDS` | Daily admission budget and maximum connected seconds. Set a positive daily quota or the explicit value `unlimited`. Zero disables issuance. Each session supports up to 3,600 seconds. |
| `MAX_SIMULTANEOUS_CALLS`, `MAX_GLOBAL_CALLS` | Bound concurrent admissions per subject and across the project. |
| `AVELIUS_REVIEW_DAILY_REQUESTS`, `AVELIUS_OBSERVATIONS_PER_CALL` | Worker daily Responses request budget and maximum provisional evaluations per call. An evaluation reserves two requests for scoring and evidence adjudication. The explicit daily setting `unlimited` keeps counting requests without a daily ceiling. |
| `AVELIUS_MEDIA_ORIGINS` | API. Comma-separated exact browser origins permitted to open the media socket. Native clients can present a ticket without Origin. |

Uvicorn bounds media frames to 8192 bytes and its receive queue to eight frames. A client sends a fresh one-use ticket as its first frame. Keep access logging of media URLs and bodies off. The release helper closes admission and allows connected sessions up to 30 seconds to finish before replacement. A lost session settles through the interruption path. Disable new admissions before rollback and keep a compatible reader available for retained v2 records. Provider charging depends on project pricing, audio and output length. Apply project spend controls in addition to the application request limits.

Set `AVELIUS_PROVIDER_CONFIG_VERSION` and `AVELIUS_REVIEWER_POLICY_VERSION` at publication. Fixture defaults are `realtime-en-v1` and `communication-v2`. For GPT-Live use `live-en-v1/gpt-live-1.1` and `communication-v2/gpt-6.2-astra` respectively. Historical Realtime pins retain their `realtime-en-v1/<model>` format. Pin a dated model where available, and publish a new version for a model change. Preserve matching readers and workers for historical pins. The worker health command checks database reachability and that its poll loop updated its heartbeat within 90 seconds.

The release bundle includes the fixture manifest, schema initialization SQL, proof script and synthetic client. Activation runs this separate Compose project against the candidate digests after HTTPS readiness and before switching the serving-release pointer. Failure enters the existing binary rollback flow. Production credentials, learner data and database connections are confined to the serving stack. [Release rehearsal](v2-upgrade.md)

The protected production environment variable `AVELIUS_PRODUCTION_LIVE=1` applies [the production voice and review settings](../deploy/production-live.env) on release. Use it after the bounded paid check and project data-control verification. Both scoped environment secrets are required. The profile enables admissions and replay, selects GPT-Live 1.1 and GPT-6.2 Astra, and leaves daily call and assessment quotas open. The standard connection settings allow one active call per learner, ten globally, and six new connections per learner per minute. Existing immutable publications retain their model pins. Removing the variable and deploying restores the values from the protected runtime file.

## Paid acceptance run

From Avelius CI on main, select the `live_smoke` dispatch option. It builds the revision and starts a temporary PostgreSQL, TLS proxy, Cases, Encounters and worker on the runner. It publishes a fictional case and streams locally synthesized English audio with timed software playback receipts. The voice key is scoped to Encounters and the review key to the worker. The project must allow GPT-Live 1.1 and GPT-6.2 Astra. The project owner confirms sharing and retention settings before dispatch. One run permits one 55-second session and four worker Responses requests. If the call fails, a separate two-request review check uses a short fictional text. Each request caps output at 4,096 tokens. The workflow reports closure and checked citations and removes disposable data. Physical iPhone audio measurements require a separate device session.
