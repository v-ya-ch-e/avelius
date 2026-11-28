#!/usr/bin/env bash
set -euo pipefail
umask 077
release="$GITHUB_SHA/$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
work=$(mktemp -d)
version=
cleanup() {
  result=$?
  if [[ -n $version ]]; then
    aws s3api delete-object --bucket "$RELEASE_BUCKET" --key "transfers/backend/$release.env" --version-id "$version" >/dev/null || result=1
  fi
  rm -rf "$work"
  exit "$result"
}
trap cleanup EXIT
# Optional environment secrets override only the named entries in the protected transfer.
printf '%s\n' "$PRODUCTION_ENV_FILE" > "$work/runtime.env"
if [[ ${AVELIUS_PRODUCTION_LIVE:-0} == 1 ]]; then
  : "${OPENAI_REALTIME_API_KEY:?Production live requires the voice environment secret}"
  : "${OPENAI_REVIEW_API_KEY:?Production live requires the review environment secret}"
  while IFS='=' read -r name value; do
    [[ $name =~ ^[A-Z][A-Z0-9_]+$ && -n $value ]]
    sed -i "/^${name}=/d" "$work/runtime.env"
    printf '%s=%s\n' "$name" "$value" >> "$work/runtime.env"
  done < deploy/production-live.env
fi
for name in OPENAI_REALTIME_API_KEY OPENAI_REVIEW_API_KEY RELEASE_SMOKE_LEARNER_BEARER; do
  value=${!name:-}
  if [[ -n $value ]]; then
    if [[ ! $value =~ ^[A-Za-z0-9._-]+$ ]]; then
      echo "Invalid credential format for $name." >&2
      exit 1
    fi
    sed -i "/^${name}=/d" "$work/runtime.env"
    printf '%s=%s\n' "$name" "$value" >> "$work/runtime.env"
  fi
done
unset PRODUCTION_ENV_FILE OPENAI_REALTIME_API_KEY OPENAI_REVIEW_API_KEY RELEASE_SMOKE_LEARNER_BEARER value
registry="$(aws sts get-caller-identity --query Account --output text).dkr.ecr.$AWS_REGION.amazonaws.com"
aws ecr get-login-password | docker login --username AWS --password-stdin "$registry" >/dev/null
source deploy/verified-images.sh
select_verified_images
for service in cases encounters frontend; do
  repo="avelius/$service"
  target="$registry/$repo"
  # Immutable SHA tags make a partially published release safe to retry.
  if ! aws ecr describe-images --repository-name "$repo" --image-ids imageTag="$GITHUB_SHA" >/dev/null 2>&1; then
    docker tag "tested-$service:$GITHUB_SHA" "$target:$GITHUB_SHA"
    docker push "$target:$GITHUB_SHA"
  fi
  digest=$(aws ecr describe-images --repository-name "$repo" --image-ids imageTag="$GITHUB_SHA" --query 'imageDetails[0].imageDigest' --output text)
  [[ $digest =~ ^sha256:[a-f0-9]{64}$ ]]
  docker pull --quiet "$target@$digest" >/dev/null
  if [[ $(docker image inspect --format '{{.Id}}' "$target@$digest") != $(docker image inspect --format '{{.Id}}' "tested-$service:$GITHUB_SHA") ]]; then
    echo "The immutable $service tag has a different image configuration than the tested candidate." >&2
    exit 1
  fi
  echo "${service^^}_IMAGE=$target@$digest" >> "$work/images.env"
done
cp deploy/{compose.yaml,Caddyfile,activate-api.sh,release-runtime.sh,verify_serving.py} "$work/"
tar -czf "$work/fixture.tgz" backend/compose.yaml backend/tools/demo_token.py deploy/Caddyfile deploy/studio.dev.compose.yaml deploy/studio-stack.sh deploy/studio-routing.sh deploy/studio-candidate-smoke.sh deploy/verify_serving.py deploy/prove-api.sh deploy/fixture.compose.yaml deploy/release_smoke.py backend/postgres/init.sql
(cd "$work" && sha256sum compose.yaml Caddyfile images.env release-runtime.sh verify_serving.py fixture.tgz smoke-images.tar.gz > SHA256SUMS)
for file in compose.yaml Caddyfile activate-api.sh images.env release-runtime.sh verify_serving.py fixture.tgz smoke-images.tar.gz SHA256SUMS; do
  aws s3 cp "$work/$file" "s3://$RELEASE_BUCKET/releases/backend/$release/$file" --only-show-errors
done
version=$(aws s3api put-object --bucket "$RELEASE_BUCKET" --key "transfers/backend/$release.env" --body "$work/runtime.env" --query VersionId --output text)
[[ -n $version && $version != None ]]
git fetch --quiet --no-tags origin refs/heads/main
release_changed=$(python3 .github/ci_scope.py --release-only "$GITHUB_SHA..FETCH_HEAD")
if [[ $release_changed == true ]]; then
  echo 'Newer production release inputs on main supersede this release.'
  exit 0
fi
command_id=$(aws ssm send-command --instance-ids "$EC2_INSTANCE_ID" --document-name AveliusActivateBackend --parameters "release=$release" --query Command.CommandId --output text)
echo "Deployment command $command_id"
for _ in {1..360}; do
  if status=$(aws ssm get-command-invocation --instance-id "$EC2_INSTANCE_ID" --command-id "$command_id" --query Status --output text); then
    case $status in
      Success) exit 0 ;;
      Pending|InProgress|Delayed) ;;
      *) echo "Deployment command finished with $status" >&2; exit 1 ;;
    esac
  fi
  sleep 5
done
exit 1
