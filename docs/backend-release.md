# Standalone backend release

The base URL is `https://doubleu.team`. Cases, Encounters and the worker can ship before Case Studio. Use a team-issued bearer token for product routes. The browser can use the same origin, or a localhost/127.0.0.1 development origin with an explicit Authorization header. Local preflight supports GET, POST and PUT plus Content-Type and Idempotency-Key. The production proxy publishes the two fictional catalogue assets. Private service traffic uses a Compose-only TLS listener for the Encounters-to-Cases exchange. Public requests to private routes, service docs and health endpoints return 404.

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

An owner installs [backend-release-access.yaml](../deploy/backend-release-access.yaml) with the production instance ID, release bucket and exact GitHub environment OIDC subject. Use `CreateProvider=false` when an account-wide GitHub OIDC provider already exists; its audience list must include sts.amazonaws.com. The role can publish the two ECR repositories, upload the release, and invoke the project's SSM document for this instance.

A push to main that changes production backend inputs runs the locked service, integration and infrastructure checks. Every selected client check must also pass. Markdown, client-only changes and CI maintenance do not trigger automatic deployment. The deployment job publishes the tested images under immutable SHA tags and records their digests. SSM downloads the versioned release and temporary dotenv, runs both migration images with their schema-owner logins, seeds the case, starts all runtime containers, and verifies public authentication enforcement and private-route rejection. The activation command serializes changes and restores the previous configuration on failed application replacement. The first release uses the installed maintenance proxy as its fallback. The runner removes the transferred secret version. To retry, select Actions → Avelius CI → Run workflow on main. A newer main commit supersedes a pending release only if its production backend inputs differ.

The apex and www return an API landing page. The former /agt and /agt/ links serve the same page and repair the address bar with the History API. The response asks the browser to clear the origin HTTP cache so a cached redirect can expire without a redirect loop. A bookmark or address-bar suggestion explicitly targeting the former path can be updated to the apex.

## Version two runtime

Deploy the additive schema revisions first. The API and worker use separate v2 tables and a dedicated v2 assessment queue. Start the compatible worker before enabling admissions. Keep the v1 images, runtime file and reader available during rollback. Leave the upgraded schemas in place when reverting an image. Re-enable the compatible worker to process parked v2 jobs. The API-only Caddy ingress routes step progress and Studio attempt lists to Encounters before matching the general path routes. The resolver and publication metadata are available on the private upstream listener.

| Runtime setting | Consumer and meaning |
|---|---|
| `AVELIUS_V2_REPLAY` | API. Set to 1 to enable new practice replay attempts after verification. |
| `AVELIUS_V2_ADMISSIONS` | API. Use 1 to enable new v2 attempts and tickets. Historical reads and End remain available during a drain. |
| `AVELIUS_VOICE_MODE`, `AVELIUS_REVIEW_MODE` | Independent API and worker settings. Supported values are disabled, fixture and openai. Production defaults to disabled. |
| `OPENAI_REALTIME_API_KEY`, `OPENAI_REALTIME_MODEL` | API only. Use a scoped project key and a voice-capable model approved for the English catalogue. |
| `OPENAI_REVIEW_API_KEY`, `AVELIUS_REVIEW_MODEL`, `AVELIUS_REVIEW_MODELS` | Worker only. The selected Responses model must be in the comma-separated approved list. |
| `AVELIUS_OPENAI_PROJECT_VERIFIED`, `AVELIUS_OPENAI_RETENTION_VERIFIED` | Set to 1 after verifying project restrictions, retention and spend approval. Verify current settings for each endpoint before using fictional live calls. |
| `AVELIUS_VOICE_DAILY_CALLS`, `AVELIUS_VOICE_MAX_SECONDS` | Daily admission budget and maximum connected seconds. Set a positive daily cap and choose a duration up to 3600 seconds within the authorized spend. |
| `MAX_SIMULTANEOUS_CALLS`, `MAX_GLOBAL_CALLS` | Bound concurrent admissions per subject and across the project. |
| `AVELIUS_REVIEW_DAILY_REQUESTS`, `AVELIUS_OBSERVATIONS_PER_CALL` | Worker daily Responses request budget and maximum provisional evaluations per call. One live evaluation reserves two requests for scoring and evidence adjudication. |
| `AVELIUS_MEDIA_ORIGINS` | API. Comma-separated exact browser origins permitted to open the media socket. Native clients can present a ticket without Origin. |

Uvicorn bounds media frames to 8192 bytes and its receive queue to eight frames. A client sends a fresh one-use ticket as its first frame. Keep access logging of media URLs and bodies off. The release helper closes admission and allows connected sessions up to 30 seconds to finish before replacement. A lost session settles through the interruption path. Disable new admissions before rollback and keep a compatible reader available for retained v2 records. Provider charging depends on project pricing, audio and output length. Apply project spend controls in addition to the application request limits.

Set `AVELIUS_PROVIDER_CONFIG_VERSION` and `AVELIUS_REVIEWER_POLICY_VERSION` at publication. Fixture defaults are `realtime-en-v1` and `communication-v2`. For GPT-Live use `live-en-v1/gpt-live-1.1` and `communication-v2/gpt-6.2-astra` respectively. Historical Realtime pins retain their `realtime-en-v1/<model>` format. Pin a dated model where available, and publish a new version for a model change. Preserve matching readers and workers for historical pins. The worker health command checks database reachability and that its poll loop updated its heartbeat within 90 seconds.

Set `OPENAI_REALTIME_API_KEY` and `OPENAI_REVIEW_API_KEY` as separate secrets in the GitHub production environment to rotate them independently. During deployment each supplied secret overrides its matching runtime entry. An omitted secret preserves the corresponding entry in `PRODUCTION_ENV_FILE`. Voice, review and admission flags still control activation.

The release bundle includes the fixture manifest, schema initialization SQL, proof script and synthetic client. Activation runs this separate Compose project against the candidate digests after HTTPS readiness and before switching the serving-release pointer. Failure enters the existing binary rollback flow. Production credentials, learner data and database connections are confined to the serving stack. [Release rehearsal](v2-upgrade.md)

Before a production rollout or retry, set a fresh `RELEASE_SMOKE_LEARNER_BEARER` in the production environment secrets. The publisher also accepts an unquoted entry in `PRODUCTION_ENV_FILE`. A separate secret takes precedence. When a previous API release exists, the host checks authenticated reads against it before migrations. Issue it on the team issuer for a dedicated pseudonymous learner with the seeded Mara case grant and enough lifetime for activation and recovery. The host strips it from the retained runtime file before Compose starts and passes it to the verifier on standard input. The verifier reads Practice and latest attempt through the serving TLS proxy and exercises a rejected WSS admission against a random attempt ID. The isolated fixture project performs the write operations. A missing credential stops activation before migration.

## Paid acceptance run

From Avelius CI on main, select the `live_smoke` dispatch option. It builds the revision and starts a temporary PostgreSQL, TLS proxy, Cases, Encounters and worker on the runner. It publishes a fictional case and streams locally synthesized English audio with timed software playback receipts. The voice key is scoped to Encounters and the review key to the worker. The project must allow GPT-Live 1.1 and GPT-6.2 Astra. The project owner confirms sharing and retention settings before dispatch. One run permits one 55-second session and four worker Responses requests. If the call fails, a separate two-request review check uses a short fictional text. Each request caps output at 4,096 tokens. The workflow reports closure and checked citations and removes disposable data. Physical iPhone audio measurements require a separate device session.
