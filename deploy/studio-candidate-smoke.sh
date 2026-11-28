#!/usr/bin/env bash
# The browser joins the fixture ingress network namespace. All writes stay in a dedicated fixture database and TLS volumes.
set -euo pipefail
cd "$(dirname "$0")/.."
project=${1:?Pass a disposable studio- project}
: "${CASES_IMAGE:?}" "${ENCOUNTERS_IMAGE:?}" "${FRONTEND_IMAGE:?}" "${STUDIO_SMOKE_IMAGE:?}"
export STUDIO_PORT=${STUDIO_PORT:-58443}
work=$(mktemp -d)
export STUDIO_CA_FILE="$work/root.crt"
cleanup() {
  status=$?
  trap - EXIT
  deploy/studio-stack.sh "$project" down || status=1
  rm -rf "$work"
  exit "$status"
}
trap cleanup EXIT
# Exercise the backend's isolated, service-level release proof on the same images.
printf 'CASES_IMAGE=%s\nENCOUNTERS_IMAGE=%s\n' "$CASES_IMAGE" "$ENCOUNTERS_IMAGE" > "$work/backend-images.env"
deploy/prove-api.sh "$work/backend-images.env"
deploy/studio-stack.sh "$project"
deploy/studio-routing.sh "$project"
frontend=$(docker compose -p "$project" -f backend/compose.yaml -f deploy/studio.dev.compose.yaml ps -q frontend)
[[ -n $frontend ]]
docker run --rm --network "container:$frontend" --shm-size=256m \
  -e "STUDIO_TEST_URL=https://studio.localhost" \
  -e NODE_EXTRA_CA_CERTS=/fixture-ca.crt \
  -v "$STUDIO_CA_FILE:/fixture-ca.crt:ro" "$STUDIO_SMOKE_IMAGE"
