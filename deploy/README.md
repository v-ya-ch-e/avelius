# Deployment

Use [bootstrap-role.yaml](bootstrap-role.yaml) to establish the operator profile. See the [account setup guide](../docs/HUMAN_DEPLOYMENT.md) for browser login and verification.

[production-access.yaml](production-access.yaml) supplies the CloudFormation execution role and SSM-managed EC2 instance profile. An owner applies it once per account in the deployment region. [production.yaml](production.yaml) provisions the Avelius VPC, private PostgreSQL 17 database, managed host, Elastic IP, immutable ECR repositories, and encrypted release bucket. [budget.yaml](budget.yaml) monitors monthly costs carrying the active billing tag `Project=Avelius`.

Follow the [first provisioning runbook](../docs/first-provisioning.md) for change sets and verification. The application release depends on the Studio build, release pipeline, per-service configuration, migrations and remote smoke described in the [release plan](../plans_and_specs/DEPLOYMENT_PLAN.md).

[maintenance.compose.yaml](maintenance.compose.yaml) starts the first-install HTTPS responder from a pinned Caddy image. [maintenance.Caddyfile](maintenance.Caddyfile) serves a 503 with a retry interval on the apex and www names. Set `PUBLIC_HOST` at startup. The certificate volumes persist across releases.

[initialize_database.py](initialize_database.py) sets up and checks the separate runtime and migration logins over a TLS-verified tunnel. The first provisioning runbook includes the invocation.

[Backend-only release](../docs/backend-release.md) covers the API proxy, Compose runtime, GitHub OIDC role and SSM activation.

[prove-api.sh](prove-api.sh) verifies the candidate image pair against isolated fictional data before activation finishes. It takes the release images.env path. The release bundle includes [fixture.compose.yaml](fixture.compose.yaml), [release_smoke.py](release_smoke.py) and the PostgreSQL fixture initialization SQL.
