# Deployment

Use [bootstrap-role.yaml](bootstrap-role.yaml) to establish the operator profile. See the [account setup guide](../docs/aws-operator-access.md) for browser login and verification.

[production-access.yaml](production-access.yaml) supplies the CloudFormation execution role and SSM-managed EC2 instance profile. An owner applies it once per account in the deployment region. [production.yaml](production.yaml) provisions the Avelius VPC, private PostgreSQL 17 database, managed host, Elastic IP, immutable ECR repositories, and encrypted release bucket. [budget.yaml](budget.yaml) monitors monthly costs carrying the active billing tag `Project=Avelius`.

Follow the [first provisioning runbook](../docs/first-provisioning.md) for change sets and verification. The application release depends on the Studio build, release pipeline, per-service configuration, migrations and remote smoke described in the [release runbook](../docs/backend-release.md).

[maintenance.compose.yaml](maintenance.compose.yaml) starts the first-install HTTPS responder from a pinned Caddy image. [maintenance.Caddyfile](maintenance.Caddyfile) serves a 503 with a retry interval on the apex and www names. Set `PUBLIC_HOST` at startup. The certificate volumes persist across releases.

[initialize_database.py](initialize_database.py) sets up and checks the separate runtime and migration logins over a TLS-verified tunnel. The first provisioning runbook includes the invocation.

For the Studio and API release, see the instructions for qualifying the three candidate images, configuring GitHub OIDC, activating through SSM and restoring the previous release. [Release and recovery runbook](../docs/backend-release.md)

## Studio candidate

Build the pinned Node export and final Caddy image with `docker build -t avelius-studio:test frontend-case-studio` from the repository root. Supply that image under `FRONTEND_IMAGE` to [the unified manifest](compose.yaml). The release must set all three image references by digest. Its public ports, database roles, private resolver, certificate volumes and Compose project match the API-only predecessor. The [candidate proxy](Caddyfile) serves fixed pages, export navigation files and hashed assets with their respective cache rules.

For disposable development with Docker Compose 2.24.4 or newer, start a separate project. The script builds any missing candidate images, migrates both schemas, seeds the fictional path, and starts both APIs and the worker. Specify prebuilt `CASES_IMAGE`, `ENCOUNTERS_IMAGE` and `FRONTEND_IMAGE` to reuse exact candidates. Direct service ports stay inside the project. Each project has separate TLS and database volumes. Use another `STUDIO_PORT` for simultaneous stacks.

```sh
export STUDIO_PORT=58443
deploy/studio-stack.sh studio-local
```

Open `https://studio.localhost:58443` with the disposable CA at `/tmp/studio-local-studio-ca.crt` trusted by your browser. The stack enables fictional account signup and enrollment and accepts scoped short-lived credentials from the fixture issuer. Set `STUDIO_ACCOUNT_ACCESS_SECONDS` before starting the stack to exercise native credential expiry. The same CA verifies private Cases resolution through port 8443. To discard this project's fixture data, run `deploy/studio-stack.sh studio-local down`. [Fixture issuer](../backend/tools/README.md) · [Account smoke checks](../docs/smoke.md#accounts-and-enrollment)

From `frontend-case-studio`, `npm run dev:accounts` starts the same `studio-local` project. Use its HTTPS address for account sign-in and registration.

Set `STUDIO_SIGNUP_ENABLED=0` or `STUDIO_ENROLLMENT_OPEN=0` and start the same project to rehearse each pause with its existing data. Set `AVELIUS_IOS_APP_ID` and `AVELIUS_IOS_INSTALL_URL` to verify the association JSON and the optional distribution link on the isolated stack.

[studio.fixture.env](studio.fixture.env) supplies disposable interpolation values for `docker compose --env-file deploy/studio.fixture.env -f deploy/compose.yaml config --quiet`. An earlier serving release can be restored from its own packaged manifest.

[production-live.env](production-live.env) contains the nonsecret voice, review and admission settings applied when the protected production live flag is enabled.
