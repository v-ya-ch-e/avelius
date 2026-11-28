# Avelius deployment specification

Deploy Case Studio, the Cases and Encounters APIs, and the Encounters worker as one Docker Compose release on one AWS EC2 instance. Store application data in one private Amazon RDS for PostgreSQL database. Automatic releases start on pushes that change production inputs on `main`. Operators can also release a main revision manually. Every check required for the candidate must pass before activation on EC2. The native iOS app consumes the deployed API.

## Public entry point

Serve Studio and the authenticated product API on the same HTTPS origin. Keep the private namespace on service-authenticated routes. Recover old /agt links at the apex. Already-installed releases may supply their own predecessor manifests during rollback.

Routine releases require static checks and fast in-process tests. Production release jobs use short-lived AWS credentials obtained from GitHub OIDC and the protected production environment.

## Release contents

| Compose service | Image and entry point | Deployment responsibility |
|---|---|---|
| `frontend` | Case Studio web build with an HTTPS reverse proxy | Serve the web UI and its versioned assets. Route API traffic on the same origin. This is the only service that publishes host ports. |
| `cases` | Built from `backend/cases/`, runs `uvicorn app.main:app --host 0.0.0.0` | Own cases, characters, path drafts, immutable publications, assets and learner-safe step briefs. Own the `cases` schema. |
| `encounters` | Built from `backend/encounters/`, same Uvicorn entry point | Own attempt pins, the private OpenAI GPT-Live connection, authenticated media relay, transcripts, replay, progress, reviews and Studio counts. Own the `encounters` schema. |
| `worker` | Same image **digest** as `encounters`, runs `python -m app.worker` | Claim durable jobs in PostgreSQL to finalize transcripts, close provider sessions and run provisional observations and generate revision-bound feedback using OpenAI Responses. Resume eligible work after restart or lease expiry. |

Keep the developer stack at `backend/compose.yaml` with its local PostgreSQL container. The production Compose file at `deploy/compose.yaml` references release images by digest and connects to RDS. Each API installs from its own `pyproject.toml` and `uv.lock` using its pinned Python runtime and `uv sync --frozen`. Build the frontend from its checked-in manifest and lockfile. The final Caddy image contains the static Next.js export. Fixed page URLs must resolve identities created after the build. Revalidate page and navigation files, and use immutable caching only for existing content-hashed assets. Containers can be replaced without losing drafts, publications, attempts or jobs. [Backend service and data contracts](BACKEND_SPEC.md)

## Network and data boundaries

Before the first release, provision the EC2 host with Docker Engine, the Compose v2 plugin, a running Systems Manager agent and an instance role. Create the private RDS database and schema roles, the ECR repositories, the release bucket and DNS record. Use Unlimited CPU credits on the burstable production host so release checks can run above baseline capacity. Give the host network access to the required AWS endpoints and build images for its CPU architecture. [Systems Manager prerequisites](https://docs.aws.amazon.com/systems-manager/latest/userguide/run-command-setting-up.html)

- Point the public DNS name at the EC2 ingress. Serve HTTPS on 443 and use 80 only for redirection or certificate issuance. Persist certificate state across container replacements and renew certificates automatically. Keep API and worker ports private. Permit RDS port 5432 only from the application host's security group. Require TLS and verify the RDS hostname against the AWS CA. Enable storage encryption and automated backups with point-in-time recovery. [RDS PostgreSQL TLS](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/PostgreSQL.Concepts.General.SSL.html)
- Preserve the shipped v1 route split. Cases owns v2 path/brief, draft, character, asset and publication routes. Encounters owns progress, attempts, preview starts, replays and Studio attempt/stat queries. Match specific routes before a shared prefix or frontend fallback. Forward the authenticated media upgrade to Encounters with bounded connection, frame and idle limits. Disable body recording, buffering of live audio and URL logging of admission tickets. Web and iOS authenticate against the same product service. Restrict origins, including WebSocket handshakes,. Restrict internal resolution and published metadata to service-authenticated private routing. [Backend HTTP contract](BACKEND_SPEC.md#3-http-contract)
- Enforce scoped identity, no-store responses, per-user/global call caps, maximum session duration and the approved project usage policy. Production may explicitly permit ongoing use without daily call or assessment quotas. A release drain stops admissions before replacing a process that owns live sessions; let active calls finish within a bound or settle them with partial evidence. A restarted process must not claim to have resumed a lost upstream session.
- Allow Encounters outbound TLS WebSocket access to the configured OpenAI GPT-Live endpoint and the worker outbound HTTPS access to OpenAI Responses. Keep the full role card and raw provider control stream on that private connection. Keep grading credentials and rubrics isolated from the media client. v2 receives provider events on the authenticated stream and needs no public provider webhook. Record applicable provider data controls, disable content tracing and recording, and expire application records independently. [Backend voice contract](BACKEND_SPEC.md#4-live-conversation-and-transcript)
- Give each schema its own credentials and Alembic history. Only its owning migration job gets DDL privileges. Give the worker access to Encounters data. Set connection pool limits across APIs, worker and migrations within the RDS connection budget. Seed the fictional case idempotently on first installation. A later rollout must preserve educator edits, published versions and attempt pins.

## Release credentials and configuration

Use GitHub OIDC for short-lived release credentials and GitHub Actions Secrets for the complete multiline production `.env` file. Scope production secrets to the release jobs. [GitHub Actions secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets)

| Actions input | Consumer and scope |
|---|---|
| `AWS_BACKEND_RELEASE_ROLE_ARN` (environment variable) and GitHub OIDC | Release steps only. Scope AWS permissions to publishing the Avelius images and release files and deploying to the designated instance. EC2 uses its own instance role to fetch them. |
| `PRODUCTION_ENV_FILE` (secret) | Runtime values for both schema connections and migrations, private Cases URL and service authentication, token issuer/audience and verification settings, encryption of temporary join secrets, server-side OpenAI project credentials scoped separately for voice and assessment, approved Live and Responses model IDs, voice catalogue, configuration versions, mode (fixture/live/disabled), admission signing, timeouts, usage limits and retention. Keep legacy configuration available to drain or roll back an existing release. Pass each service only the entries it needs. |
| `OPENAI_REALTIME_API_KEY`, `OPENAI_REVIEW_API_KEY` (optional production secrets) | Supply independently scoped credentials for Encounters voice and worker assessment. Each can be rotated separately from the runtime configuration. |
| Actions variables | Nonsecret deployment coordinates such as AWS region, ECR repositories, S3 release bucket, EC2 instance ID and public hostname. |

Use private Amazon ECR for images. Deliver the Compose manifest, image digests and protected runtime file to EC2 via a private encrypted S3 release prefix. Use Systems Manager Run Command to invoke deployment with the release reference. No inbound SSH access is required. Pass the dotenv secret as step environment data and write it verbatim to a permission-restricted file. Keep secret values out of command arguments, logs, images, build contexts, browser bundles and Actions artifacts. On EC2 keep the runtime file readable only by the deploy account, and remove temporary transfer copies on success or failure with expiry as a backstop. Validate Compose quietly so the expanded configuration stays private. [ECR image pulls](https://docs.aws.amazon.com/AmazonECR/latest/userguide/docker-pull-ecr-image.html) · [Systems Manager command handling](https://docs.aws.amazon.com/systems-manager/latest/userguide/running-commands.html)

Give Cases and the worker the same approved Responses model list. The live publication default is GPT-6 Luna with medium reasoning effort. Keep GPT-6.2 Astra approved for existing publications and explicit choices. Give only the worker the Responses credential.

## GitHub Actions release gates

Markdown-only changes skip CI and deployment. Run quick checks for affected components on pull requests and main. Use static checks and fast in-process tests. Backend tests may use disposable PostgreSQL.

1. **Check the release inputs.** Run the fast Python package tests against disposable PostgreSQL and validate the release scripts and Compose configuration. Run Studio type and unit checks for changes to its sources or shared contracts. A failing required check blocks deployment.
2. **Publish images.** Build missing application images on a release-eligible main revision. Reuse immutable images for matching service inputs and deploy by digest. Keep concurrent activations serialized and skip superseded candidates.
3. **Apply on EC2.** Validate the bundle, run the owning migrations and replace the services under the stable Compose project. Require healthy services and a fresh worker heartbeat.
4. **Verify serving.** Check the Studio entry page and a referenced asset, authentication on the Studio and published learner path and progress routes, and isolation of the private resolver. Promote the release only after the lightweight checks pass.

## Failure and recovery

A test or image publication failure leaves the serving release in place. A migration failure stops rollout before service replacement. Record which schema advanced and retry from its recorded Alembic revision. If startup or smoke verification fails after replacement, restore the previous known-good Compose manifest, image digests and compatible runtime configuration, then repeat readiness and smoke checks. Fail the Actions run even if rollback restores service. On a first deployment with no healthy predecessor, report the failure and withhold traffic. Keep destructive schema changes in a later release after the rollback window. Use RDS point-in-time recovery into a separate instance for data recovery and verify its contents before switching traffic.

Keep release evidence to the SHA, digests, migration revisions, checks and opaque identifiers. Monitor API readiness, worker heartbeat, age of pending jobs and OpenAI connection, queue and rate-limit failures. Keep transcripts, case facts, credentials and raw payloads out of proxy, container and Actions logs.
