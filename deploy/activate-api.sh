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
verify_bearer=
prior_bearer=
smoke_import_started=false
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
  if [[ $smoke_import_started == true ]]; then
    for proof_image in "studio-smoke:${release%/*}" "studio-postgres:${release%/*}"; do
      if docker image inspect "$proof_image" >/dev/null 2>&1; then
        docker image rm "$proof_image" >/dev/null || echo "Could not remove verification tag $proof_image." >&2
      fi
    done
  fi
  rm -f "$candidate/transfer.env" "$candidate/smoke-images.tar.gz"
  rm -rf "$DOCKER_CONFIG"
  exit "$result"
}
trap finish EXIT
for file in compose.yaml Caddyfile images.env release-runtime.sh verify_serving.py fixture.tgz smoke-images.tar.gz SHA256SUMS; do
  aws s3 cp "s3://$RELEASE_BUCKET/releases/backend/$release/$file" "$file" --only-show-errors
done
sha256sum -c --quiet SHA256SUMS
source ./release-runtime.sh
aws s3 cp "s3://$RELEASE_BUCKET/transfers/backend/$release.env" transfer.env --only-show-errors
verify_bearer=$(sed -n 's/^RELEASE_SMOKE_LEARNER_BEARER=//p' transfer.env)
[[ $verify_bearer =~ ^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$ ]]
prior_bearer=$(sed -n 's/^RELEASE_ROLLBACK_LEARNER_BEARER=//p' transfer.env)
prior_bearer=${prior_bearer:-$verify_bearer}
[[ $prior_bearer =~ ^[A-Za-z0-9_.-]+$ ]]
sed -e '/^RELEASE_SMOKE_LEARNER_BEARER=/d' -e '/^RELEASE_ROLLBACK_LEARNER_BEARER=/d' transfer.env > runtime.env
rm -f transfer.env
registry=$(sed -n 's/^CASES_IMAGE=\([^/]*\)\/.*/\1/p' images.env)
[[ $registry =~ ^[0-9]{12}\.dkr\.ecr\.[a-z0-9-]+\.amazonaws\.com$ ]]
for service in cases encounters frontend; do
  image=$(sed -n "s/^${service^^}_IMAGE=//p" images.env)
  [[ $image == "$registry/avelius/$service@sha256:"* && ${image##*@} =~ ^sha256:[a-f0-9]{64}$ ]]
  export "${service^^}_IMAGE=$image"
done
# Restrict these to the isolated smoke subprocess. Rollback reads its own images.env.
fixture_cases=$CASES_IMAGE
fixture_encounters=$ENCOUNTERS_IMAGE
fixture_frontend=$FRONTEND_IMAGE
unset CASES_IMAGE ENCOUNTERS_IMAGE FRONTEND_IMAGE
aws ecr get-login-password --region "$AWS_REGION" | docker login --username AWS --password-stdin "$registry" >/dev/null
mkdir -p fixture
tar -xzf fixture.tgz -C fixture
# Docker can restore the first verification tag before an interrupted import exits.
smoke_import_started=true
docker load -i smoke-images.tar.gz
verify_isolated() (
  export CASES_IMAGE=$fixture_cases ENCOUNTERS_IMAGE=$fixture_encounters FRONTEND_IMAGE=$fixture_frontend
  export STUDIO_SMOKE_IMAGE="studio-smoke:${release%/*}" STUDIO_POSTGRES_IMAGE="studio-postgres:${release%/*}"
  cd fixture
  deploy/studio-candidate-smoke.sh "studio-release-${release##*/}"
)
# Verify the predecessor's credential while it still serves, before any migration
# or drain. Its scoped token may belong to a different issuer during rotation.
if [[ -n $previous && ( -f $previous/api.compose.yaml || -f $previous/compose.yaml ) ]]; then
  (cd "$previous" && verify_bearer=$prior_bearer && verify_serving)
fi
activate_candidate
find "$base" -mindepth 3 -maxdepth 3 -type f -name runtime.env ! -path "$candidate/runtime.env" ! -path "$previous/runtime.env" -delete
