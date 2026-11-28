#!/usr/bin/env bash
set -euo pipefail
umask 077
release=$1
[[ $release =~ ^[a-f0-9]{40}/[0-9]+-[0-9]+$ ]]
base=/opt/avelius/api
maintenance=/opt/avelius/maintenance
mkdir -p "$base"
exec 9>"$base/deploy.lock"
flock -w 300 9
candidate="$base/$release"
previous=$(readlink -f "$base/current" || true)
# A repeated SSM invocation must never overwrite or clean up the serving directory.
if [[ $candidate == "$previous" ]]; then exit 0; fi
if [[ ${previous##*/} =~ ^([0-9]+)-([0-9]+)$ ]]; then
  serving_run=${BASH_REMATCH[1]}
  serving_attempt=${BASH_REMATCH[2]}
  sequence=${release##*/}
  if (( ${sequence%-*} < serving_run || (${sequence%-*} == serving_run && ${sequence#*-} < serving_attempt) )); then
    echo 'A newer run is already serving.'
    exit 0
  fi
fi
mkdir -p "$candidate"
cd "$candidate"
export DOCKER_CONFIG
DOCKER_CONFIG=$(mktemp -d)
activated=false
touched=false
drained=false
finish() {
  result=$?
  trap - EXIT
  if [[ $activated == false ]]; then
    if [[ $touched == true ]]; then
      restore_predecessor || { echo 'Predecessor readiness failed.' >&2; result=1; }
    elif [[ $drained == true && -d $previous ]]; then
      (cd "$previous" && open_admissions) || result=1
    fi
    rm -f "$candidate/runtime.env"
  fi
  rm -f "$candidate/transfer.env"
  rm -rf "$DOCKER_CONFIG"
  exit "$result"
}
trap finish EXIT
for file in compose.yaml Caddyfile images.env release-runtime.sh SHA256SUMS; do
  aws s3 cp "s3://$RELEASE_BUCKET/releases/backend/$release/$file" "$file" --only-show-errors
done
sha256sum -c --quiet SHA256SUMS
source ./release-runtime.sh
aws s3 cp "s3://$RELEASE_BUCKET/transfers/backend/$release.env" transfer.env --only-show-errors
sed -e '/^RELEASE_SMOKE_LEARNER_BEARER=/d' -e '/^RELEASE_ROLLBACK_LEARNER_BEARER=/d' transfer.env > runtime.env
rm -f transfer.env
registry=$(sed -n 's/^CASES_IMAGE=\([^/]*\)\/.*/\1/p' images.env)
[[ $registry =~ ^[0-9]{12}\.dkr\.ecr\.[a-z0-9-]+\.amazonaws\.com$ ]]
for service in cases encounters frontend; do
  image=$(sed -n "s/^${service^^}_IMAGE=//p" images.env)
  [[ $image == "$registry/avelius/$service@sha256:"* && ${image##*@} =~ ^sha256:[a-f0-9]{64}$ ]]
done
aws ecr get-login-password --region "$AWS_REGION" | docker login --username AWS --password-stdin "$registry" >/dev/null
# Check the serving release before migrations or draining.
if [[ -n $previous && ( -f $previous/api.compose.yaml || -f $previous/compose.yaml ) ]]; then
  (cd "$previous" && verify_serving)
fi
activate_candidate
find "$base" -mindepth 3 -maxdepth 3 -type f -name runtime.env ! -path "$candidate/runtime.env" ! -path "$previous/runtime.env" -delete
