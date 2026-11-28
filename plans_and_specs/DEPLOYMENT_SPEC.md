# Avelius deployment specification

Deploy Case Studio, the Cases and Encounters APIs, and the Encounters worker as one Docker Compose release on one AWS EC2 instance. Store application data in one private Amazon RDS for PostgreSQL database. A release starts only on a push to `main` and can reach EC2 only after every automated test passes. The native iOS app consumes the deployed API.

## Independent backend availability

Cases, Encounters and the worker may go live from a verified main revision before the web client ships. During this phase the public HTTPS origin serves the authenticated product API, published catalogue assets and an API landing page. The /internal namespace stays private. Development browser clients may use approved loopback origins with scoped bearer tokens. The former /agt entry point must recover to the apex even when a browser remembers its old redirect. Provider callbacks require separate signed-webhook integration before live voice is enabled.

The backend-only release gates cover the two API images, both migrations, the worker, authorization, private routing and the fixture encounter. Web and native client gates apply when those clients join the release. Production release jobs use short-lived AWS credentials obtained from GitHub OIDC and the protected production environment.

## Release contents

| Compose service | Image and entry point | Deployment responsibility |
|---|---|---|
| `frontend` | Case Studio web build with an HTTPS reverse proxy | Serve the web UI and its versioned assets. Route API traffic on the same origin. This is the only service that publishes host ports. |
| `cases` | Built from `backend/cases/`, runs `uvicorn app.main:app --host 0.0.0.0` | Own the seeded case, drafts, immutable publications, assets catalogue and learner-safe brief. Own the `cases` schema. |
| `encounters` | Built from `backend/encounters/`, same Uvicorn entry point | Own attempts, voice sessions, transcripts, reviews and Studio counts. Own the `encounters` schema. |
| `worker` | Same image **digest** as `encounters`, runs `python -m app.worker` | Claim durable jobs in PostgreSQL to finalize transcripts, close provider sessions and generate feedback. Resume eligible work after restart or lease expiry. |

Keep the developer stack at `backend/compose.yaml` with its local PostgreSQL container. The production Compose file at `deploy/compose.yaml` references release images by digest and connects to RDS. Each API installs from its own `pyproject.toml` and `uv.lock` using its pinned Python runtime and `uv sync --frozen`. Build the frontend from its checked-in manifest and lockfile. Containers can be replaced without losing drafts, publications, attempts or jobs. [Backend service and data contracts](BACKEND_SPEC.md)

## Network and data boundaries

Before the first release, provision the EC2 host with Docker Engine, the Compose v2 plugin, a running Systems Manager agent and an instance role. Create the private RDS database and schema roles, the ECR repositories, the release bucket and DNS record. Give the host network access to the required AWS endpoints and build images for its CPU architecture. [Systems Manager prerequisites](https://docs.aws.amazon.com/systems-manager/latest/userguide/run-command-setting-up.html)

- Point the public DNS name at the EC2 ingress. Serve HTTPS on 443 and use 80 only for redirection or certificate issuance. Persist certificate state across container replacements and renew certificates automatically. Keep API and worker ports private. Permit RDS port 5432 only from the application host's security group. Require TLS and verify the RDS hostname against the AWS CA. Enable storage encryption and automated backups with point-in-time recovery. [RDS PostgreSQL TLS](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/PostgreSQL.Concepts.General.SSL.html)
- Route by the owning service in the backend HTTP contract. Cases handles `/v1/practice`, Studio case/assets, drafts and publications. Encounters handles `/v1/attempts` and its subroutes, Studio previews, disclosures, attempt lists and stats. Both own routes under `/v1/studio/cases/{case_id}`. Match the full route before any frontend fallback. Allow only authenticated Encounters to reach the private case-resolution and published-objectives routes over the Compose network. Keep `/internal/` off the public origin. [Backend HTTP contract](BACKEND_SPEC.md#3-http-contract)
- Both APIs verify team-issued demo tokens and enforce learner ownership, educator role and case scope. Provision token issuance as a team-only operation. Preserve `Cache-Control: no-store` on drafts, attempt data and short-lived join credentials. Set per-subject join limits and a cap on simultaneous live calls.
- Route `POST /webhooks/elevenlabs` to Encounters over public HTTPS. Forward the raw bytes and `ElevenLabs-Signature` unchanged. Preserve the handler's status so the provider can retry transient failures. Configure `post_call_transcription`, disable audio callbacks and raw audio retention, and apply the demo retention window to provider transcripts and application records. Give the server-controlled adapter authenticated access to the private turn handler and allow outbound calls to the configured voice and review providers. The web preview uses a short-lived WebRTC token. Keep permanent keys server-side. [Backend voice contract](BACKEND_SPEC.md#4-live-conversation-and-transcript)
- Give each schema its own credentials and Alembic history. Only its owning migration job gets DDL privileges. Give the worker access to Encounters data. Set connection pool limits across APIs, worker and migrations within the RDS connection budget. Seed the fictional case idempotently on first installation. A later rollout must preserve educator edits, published versions and attempt pins.

## Release credentials and configuration

Use GitHub OIDC for short-lived release credentials and GitHub Actions Secrets for the complete multiline production `.env` file. Scope production secrets to the release jobs. [GitHub Actions secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets)

| Actions input | Consumer and scope |
|---|---|
| `AWS_BACKEND_RELEASE_ROLE_ARN` (environment variable) and GitHub OIDC | Release steps only. Scope AWS permissions to publishing the Avelius images and release files and deploying to the designated instance. EC2 uses its own instance role to fetch them. |
| `PRODUCTION_ENV_FILE` (secret) | Runtime values for both schema connections and migrations, private Cases URL and service authentication, token issuer/audience and verification settings, encryption of temporary join secrets, voice/agent configuration, provider and webhook secrets, review credentials, call limits and retention settings. Pass each service only the entries it needs. |
| Actions variables | Nonsecret deployment coordinates such as AWS region, ECR repositories, S3 release bucket, EC2 instance ID and public hostname. |

Use private Amazon ECR for images. Deliver the Compose manifest, image digests and protected runtime file to EC2 via a private encrypted S3 release prefix. Use Systems Manager Run Command to invoke deployment with the release reference. No inbound SSH access is required. Pass the dotenv secret as step environment data and write it verbatim to a permission-restricted file. Keep secret values out of command arguments, logs, images, build contexts, browser bundles and Actions artifacts. On EC2 keep the runtime file readable only by the deploy account, and remove temporary transfer copies on success or failure with expiry as a backstop. Validate Compose quietly so the expanded configuration stays private. [ECR image pulls](https://docs.aws.amazon.com/AmazonECR/latest/userguide/docker-pull-ecr-image.html) · [Systems Manager command handling](https://docs.aws.amazon.com/systems-manager/latest/userguide/running-commands.html)

## GitHub Actions release gates

Use one entry workflow in `.github/workflows/`, with this complete trigger and no path filter. A merged PR enters the pipeline through its resulting push to `main`. [GitHub workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)

```yaml
on:
  push:
    branches: [main]
```

1. **Test the pushed SHA.** Build the candidate images once. Run both services' full `pytest` suites from their respective directories, the full frontend suite and production build, and every other checked-in test suite, including iOS tests on a compatible runner when present. Exercise both Alembic histories from empty schemas and from the previous release against disposable PostgreSQL of the production major version. Tests use fictional data and fixture providers with separate credentials.
2. **Exercise the candidate stack.** Start the candidate images, worker and production routing with disposable test configuration. As an educator, publish Mara Weber. As a learner, start that version, end the fixture call and open Debrief. Open the same attempt in Studio and compare attempt ID, publication and transcript revision. Verify preview exclusion, denied access, duplicate End and signed callback delivery, late transcript correction and worker restart. Failure of any required suite, build, migration or smoke check blocks release. A missing, skipped or cancelled required job cannot satisfy the gate.
3. **Publish the tested images.** Only after every test job succeeds, push those exact images to private ECR, record their digests with the Git SHA and package that revision's release files. Deploy by digest. Serialize production changes, including migrations and rollback. Skip a superseded release before applying it and let an in-progress migration finish. A retry of the same SHA reuses its recorded images.
4. **Apply on EC2.** Pull and validate all candidate images and configuration first. Run `alembic upgrade head` once per owning schema as one-shot jobs using the corresponding release images. Use backwards-compatible migrations while the previous release still serves. On success, apply Compose under a stable project name, with restart policies and bounded health checks. Require frontend HTTPS, each API's database/schema readiness and a fresh worker heartbeat. Wait for the remote command's exit status.
5. **Verify and record.** Check the Studio entry page, authenticated Practice and latest-attempt reads through the deployed proxy, private-route rejection and webhook signature rejection. On EC2 repeat the publish → call → Debrief → Studio check using the same digests in a temporary Compose project with isolated data, credentials and fixture providers. Require the worker to finish the review. This keeps smoke writes out of educator drafts and analytics. Mark the SHA live only after the checks pass.

## Failure and recovery

A test or image publication failure leaves the serving release in place. A migration failure stops rollout before service replacement. Record which schema advanced and retry from its recorded Alembic revision. If startup or smoke verification fails after replacement, restore the previous known-good Compose manifest, image digests and compatible runtime configuration, then repeat readiness and smoke checks. Fail the Actions run even if rollback restores service. On a first deployment with no healthy predecessor, report the failure and withhold traffic. Keep destructive schema changes in a later release after the rollback window. Use RDS point-in-time recovery into a separate instance for data recovery and verify its contents before switching traffic.

Keep release evidence to the SHA, digests, migration revisions, checks and opaque identifiers. Monitor API readiness, worker heartbeat, age of pending jobs and webhook failures. Keep transcripts, case facts, credentials and raw payloads out of proxy, container and Actions logs. Before a live demo, run a bounded real-provider call on target iOS hardware and in web preview. Record response and interruption timing, patient interjection and remote closure separately from CI fixture results. [Foundation acceptance checks](APP_SPEC.md#acceptance-checks)
