#!/usr/bin/env bash
set -euo pipefail
umask 077
release=$1
[[ $release =~ ^[a-f0-9]{40}/[0-9]+-[0-9]+$ ]]
base=/opt/avelius/api
mkdir -p "$base"
exec 9>"$base/deploy.lock"
flock -w 300 9
candidate="$base/$release"
previous=$(readlink -f "$base/current" || true)
mkdir -p "$candidate"
cd "$candidate"
for file in api.compose.yaml api.Caddyfile images.env prove-api.sh fixture.compose.yaml release_smoke.py fixture-init.sql verify_serving.py; do
  aws s3 cp "s3://$RELEASE_BUCKET/releases/backend/$release/$file" "$file" --only-show-errors
done
transfer=$(mktemp)
trap 'rm -f "$transfer"' EXIT
aws s3 cp "s3://$RELEASE_BUCKET/transfers/backend/$release.env" "$transfer" --only-show-errors
verify_bearer=$(sed -n 's/^RELEASE_SMOKE_LEARNER_BEARER=//p' "$transfer")
if [[ ! $verify_bearer =~ ^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$ ]]; then
  echo "A short-lived release learner credential is required." >&2
  exit 1
fi
sed '/^RELEASE_SMOKE_LEARNER_BEARER=/d' "$transfer" > runtime.env
rm -f "$transfer"

compose() {
  docker compose --env-file runtime.env --env-file images.env -f api.compose.yaml "$@"
}
# Login on the host with its instance role. No permanent registry credentials are needed.
registry=$(sed -n 's/^CASES_IMAGE=\([^/]*\)\/.*/\1/p' images.env)
[[ $registry =~ ^[0-9]{12}\.dkr\.ecr\.[a-z0-9-]+\.amazonaws\.com$ ]]
export DOCKER_CONFIG
DOCKER_CONFIG=$(mktemp -d)
activated=false
touched=false
drained=false
drain_serving() {
  # The v1 image predates relay admission and has no drain helper.
  if compose ps --status running --services | grep -qx encounters; then
    compose exec -T encounters python -c 'from importlib.util import find_spec; from runpy import run_module; find_spec("app.drain") and run_module("app.drain", run_name="__main__")'
  fi
}
verify_serving() {
  local host
  host=$(sed -n 's/^PUBLIC_HOST=//p' runtime.env)
  [[ $host =~ ^[a-z0-9.-]+$ ]] || return 1
  printf '%s' "$verify_bearer" | compose exec -T encounters python -c "$(< "$candidate/verify_serving.py")" "https://$host" "$1"
}
finish() {
  result=$?
  trap - EXIT
  if [[ $activated == false ]]; then
    if [[ $touched == true ]]; then
      if [[ -f "$previous/api.compose.yaml" ]]; then
        (cd "$candidate" && drain_serving) || result=1
        (cd "$previous" && compose up -d --wait --wait-timeout 90 --remove-orphans && verify_serving v1) || result=1
      else
        (cd /opt/avelius/maintenance && PUBLIC_HOST=$(sed -n 's/^PUBLIC_HOST=//p' "$candidate/runtime.env") docker compose -f maintenance.compose.yaml up -d --remove-orphans) || result=1
      fi
    fi
    if [[ $drained == true && -f "$previous/api.compose.yaml" ]]; then
      (cd "$previous" && compose exec -T encounters python -c 'from pathlib import Path; Path("/tmp/avelius-draining").unlink(missing_ok=True)') || result=1
    fi
    if [[ "$candidate" != "$previous" ]]; then
      rm -f "$candidate/runtime.env"
    fi
  fi
  rm -f "$transfer" "$DOCKER_CONFIG/config.json"
  rmdir "$DOCKER_CONFIG" || true
  exit "$result"
}
trap finish EXIT
aws ecr get-login-password --region "$AWS_REGION" | docker login --username AWS --password-stdin "$registry" >/dev/null
compose config --quiet
compose pull --quiet cases encounters frontend
if [[ -f "$previous/api.compose.yaml" ]]; then
  (cd "$previous" && verify_serving v1)
fi
compose run --rm --no-deps migrate-cases
compose run --rm --no-deps migrate-encounters
compose run --rm --no-deps cases python -m app.seed
drained=true
drain_serving
touched=true
compose up -d --wait --wait-timeout 120 --remove-orphans cases encounters worker frontend
compose exec -T encounters python -c 'from pathlib import Path; Path("/tmp/avelius-draining").unlink(missing_ok=True)'
host=$(sed -n 's/^PUBLIC_HOST=//p' runtime.env)
for route in /v1/practice /v1/attempts/latest /v2/studio/paths/00000000-0000-0000-0000-000000000001/draft /v2/paths/00000000-0000-0000-0000-000000000001/progress?publication_id=00000000-0000-0000-0000-000000000002; do
  code=$(curl --silent --show-error --max-time 10 --resolve "$host:443:127.0.0.1" -o /dev/null -w '%{http_code}' "https://$host$route")
  [[ $code == 401 ]]
done
[[ $(curl --silent --show-error --max-time 10 --resolve "$host:443:127.0.0.1" -o /dev/null -w '%{http_code}' "https://$host/internal/v1/voice/turn") == 404 ]]
verify_serving v2
# Exercise the exact image digests with isolated fixture credentials and storage before marking live.
bash ./prove-api.sh ./images.env
ln -sfn "$candidate" "$base/next"
mv -Tf "$base/next" "$base/current"
activated=true
# Retain protected config only for the serving and predecessor releases.
find "$base" -mindepth 3 -maxdepth 3 -type f -name runtime.env ! -path "$candidate/runtime.env" ! -path "$previous/runtime.env" -delete
