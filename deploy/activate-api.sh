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
for file in api.compose.yaml api.Caddyfile images.env; do
  aws s3 cp "s3://$RELEASE_BUCKET/releases/backend/$release/$file" "$file" --only-show-errors
done
aws s3 cp "s3://$RELEASE_BUCKET/transfers/backend/$release.env" runtime.env --only-show-errors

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
finish() {
  result=$?
  trap - EXIT
  if [[ $activated == false ]]; then
    if [[ $touched == true ]]; then
      if [[ -f "$previous/api.compose.yaml" ]]; then
        (cd "$previous" && compose up -d --wait --wait-timeout 90 --remove-orphans) || result=1
      else
        (cd /opt/avelius/maintenance && PUBLIC_HOST=$(sed -n 's/^PUBLIC_HOST=//p' "$candidate/runtime.env") docker compose -f maintenance.compose.yaml up -d --remove-orphans) || result=1
      fi
    fi
    rm -f "$candidate/runtime.env"
  fi
  rm -f "$DOCKER_CONFIG/config.json"
  rmdir "$DOCKER_CONFIG" || true
  exit "$result"
}
trap finish EXIT
aws ecr get-login-password --region "$AWS_REGION" | docker login --username AWS --password-stdin "$registry" >/dev/null
compose config --quiet
compose pull --quiet cases encounters frontend
compose run --rm --no-deps migrate-cases
compose run --rm --no-deps migrate-encounters
compose run --rm --no-deps cases python -m app.seed
touched=true
compose up -d --wait --wait-timeout 120 --remove-orphans cases encounters worker frontend
host=$(sed -n 's/^PUBLIC_HOST=//p' runtime.env)
for route in /v1/practice /v1/attempts/latest; do
  code=$(curl --silent --show-error --max-time 10 --resolve "$host:443:127.0.0.1" -o /dev/null -w '%{http_code}' "https://$host$route")
  [[ $code == 401 ]]
done
[[ $(curl --silent --show-error --max-time 10 --resolve "$host:443:127.0.0.1" -o /dev/null -w '%{http_code}' "https://$host/internal/v1/voice/turn") == 404 ]]
ln -sfn "$candidate" "$base/next"
mv -Tf "$base/next" "$base/current"
activated=true
# Retain protected config only for the serving and predecessor releases.
find "$base" -mindepth 3 -maxdepth 3 -type f -name runtime.env ! -path "$candidate/runtime.env" ! -path "$previous/runtime.env" -delete
