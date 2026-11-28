# Deployment

Use [bootstrap-role.yaml](bootstrap-role.yaml) to establish the operator profile. See the [account setup guide](../docs/HUMAN_DEPLOYMENT.md) for browser login and verification.

[production-access.yaml](production-access.yaml) supplies the CloudFormation execution role and SSM-managed EC2 instance profile. An owner applies it once per account in the deployment region. [production.yaml](production.yaml) provisions the Avelius VPC, private PostgreSQL 17 database, managed host, Elastic IP, immutable ECR repositories, and encrypted release bucket. [budget.yaml](budget.yaml) monitors monthly costs carrying the active billing tag `Project=Avelius`.

Follow the [first provisioning runbook](../docs/first-provisioning.md) for change sets and verification. The application release depends on the Studio build, release pipeline, per-service configuration, migrations and remote smoke described in the [release plan](../plans_and_specs/DEPLOYMENT_PLAN.md).

[maintenance.compose.yaml](maintenance.compose.yaml) starts the first-install HTTPS responder from a pinned Caddy image. [maintenance.Caddyfile](maintenance.Caddyfile) serves a 503 with a retry interval on the apex and www names. Set `PUBLIC_HOST` at startup. The certificate volumes persist across releases.

[initialize_database.py](initialize_database.py) sets up and checks the separate runtime and migration logins over a TLS-verified tunnel. The first provisioning runbook includes the invocation.

For the Studio and API release, see the instructions for qualifying the three candidate images, configuring GitHub OIDC, activating through SSM and restoring the previous release. [Release and recovery runbook](../docs/backend-release.md)

[prove-api.sh](prove-api.sh) verifies the candidate image pair against isolated fictional data before activation finishes. It takes the release images.env path. The release bundle includes [fixture.compose.yaml](fixture.compose.yaml), [release_smoke.py](release_smoke.py) and the PostgreSQL fixture initialization SQL.

## Studio candidate

Build the pinned Node export and final Caddy image with `docker build -t avelius-studio:test frontend-case-studio` from the repository root. Supply that image under `FRONTEND_IMAGE` to [the unified manifest](compose.yaml). The release must set all three image references by digest. Its public ports, database roles, private resolver, certificate volumes and Compose project match the API-only predecessor. The [candidate proxy](Caddyfile) serves fixed pages, export navigation files and hashed assets with their respective cache rules.

For disposable development with Docker Compose 2.24.4 or newer, start a separate project. The script builds any missing candidate images, migrates both schemas, seeds the fictional path, and starts both APIs and the worker. Specify prebuilt `CASES_IMAGE`, `ENCOUNTERS_IMAGE` and `FRONTEND_IMAGE` to reuse exact candidates. Direct service ports stay inside the project. Each project has separate TLS and database volumes. Use another `STUDIO_PORT` for simultaneous stacks.

```sh
export STUDIO_PORT=58443
deploy/studio-stack.sh studio-local
deploy/studio-routing.sh studio-local
```

Open `https://studio.localhost:58443` with the disposable CA at `/tmp/studio-local-studio-ca.crt` trusted in the test browser. Use scoped short-lived credentials from the [fixture issuer](../backend/tools/README.md). The same public CA verifies private Cases resolution through port 8443. The routing check covers the exported pages, a navigation file and hashed chunk, missing resources, legacy cache clearing, v1/v2 scoped API reads, the private resolver, and worker heartbeat. To discard this project's fixture data, run `deploy/studio-stack.sh studio-local down`.

[studio.fixture.env](studio.fixture.env) supplies disposable interpolation values for `docker compose --env-file deploy/studio.fixture.env -f deploy/compose.yaml config --quiet`. [The API-only manifest](api.compose.yaml) remains available for an earlier serving release and rollback.

## Release qualification

`studio-candidate-smoke.sh` runs the production candidate at a local TLS origin using private fixture data. It expects tested `CASES_IMAGE`, `ENCOUNTERS_IMAGE` and `FRONTEND_IMAGE` plus the verification-only `STUDIO_SMOKE_IMAGE` (built with `studio-smoke.Dockerfile` against the frontend package) and `STUDIO_POSTGRES_IMAGE` (built from `backend/postgres`). The browser container joins the disposable frontend’s network namespace to verify the same Caddy TLS listener from CI and EC2. Worker, relay and assessor use deterministic local fixtures. This job's browser entry point is `playwright.service.config.ts`.

With the same image variables set, run `deploy/test-studio-rollback.sh` from the root to exercise a failed migration and a failed post-start smoke in a separate Compose project. The test checks the original release pointer, TLS service and worker readiness after restoring each predecessor format. `ROLLBACK_PORT` defaults to 58444. [Production release inputs and activation](../docs/backend-release.md)

[production-live.env](production-live.env) contains the nonsecret voice, review and admission settings applied when the protected production live flag is enabled.
