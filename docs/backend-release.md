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
