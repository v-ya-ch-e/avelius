#!/usr/bin/env bash
# Linux CI/EC2. All writes stay in a dedicated fixture database and TLS volumes.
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
deploy/studio-stack.sh "$project"
deploy/studio-routing.sh "$project"
docker run --rm --network host --shm-size=256m \
  -e "STUDIO_TEST_URL=https://studio.localhost:$STUDIO_PORT" \
  -e NODE_EXTRA_CA_CERTS=/fixture-ca.crt \
  -v "$STUDIO_CA_FILE:/fixture-ca.crt:ro" "$STUDIO_SMOKE_IMAGE"
