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
set_runtime_value() {
  sed -i "/^$1=/d" "$work/runtime.env"
  printf '%s=%s\n' "$1" "$2" >> "$work/runtime.env"
}

# Optional environment settings override only the named entries in the protected transfer.
printf '%s\n' "$PRODUCTION_ENV_FILE" > "$work/runtime.env"
if [[ -n ${AVELIUS_IOS_APP_ID:-} ]]; then
  if [[ ! $AVELIUS_IOS_APP_ID =~ ^[A-Z0-9]{10}\.app\.avelius\.learner$ ]]; then
    echo 'Invalid AVELIUS_IOS_APP_ID. Use the signed learner application identifier.' >&2
    exit 1
  fi
  set_runtime_value AVELIUS_IOS_APP_ID "$AVELIUS_IOS_APP_ID"
fi
if [[ ${AVELIUS_PRODUCTION_LIVE:-0} == 1 ]]; then
  : "${OPENAI_REALTIME_API_KEY:?Production live requires the voice environment secret}"
  : "${OPENAI_REVIEW_API_KEY:?Production live requires the review environment secret}"
  while IFS='=' read -r name value; do
    [[ $name =~ ^[A-Z][A-Z0-9_]+$ && -n $value ]]
    set_runtime_value "$name" "$value"
  done < deploy/production-live.env
fi
for name in OPENAI_REALTIME_API_KEY OPENAI_REVIEW_API_KEY; do
  value=${!name:-}
  if [[ -n $value ]]; then
    if [[ ! $value =~ ^[A-Za-z0-9._-]+$ ]]; then
      echo "Invalid credential format for $name." >&2
      exit 1
    fi
    set_runtime_value "$name" "$value"
  fi
done
case ${AVELIUS_ACCOUNTS_ROLLOUT:-} in
  '') ;;
  prepare|open)
    for name in AVELIUS_ACCOUNT_SIGNING_KEY AVELIUS_ACCOUNT_PROTECTION_KEY AVELIUS_INVITE_ENCRYPTION_KEY; do
      value=${!name:-}
      pattern='^[A-Za-z0-9_-]{43}=$'
      if [[ $name == AVELIUS_ACCOUNT_SIGNING_KEY ]]; then pattern='^[A-Za-z0-9+/]{43}=$'; fi
      if [[ ! $value =~ $pattern ]]; then
        echo "Missing or invalid account release secret $name." >&2
        exit 1
      fi
      set_runtime_value "$name" "$value"
    done
    open=0
    if [[ $AVELIUS_ACCOUNTS_ROLLOUT == open ]]; then open=1; fi
    set_runtime_value AVELIUS_ACCOUNTS_ENABLED 1
    set_runtime_value AVELIUS_SIGNUP_ENABLED "$open"
    set_runtime_value AVELIUS_ENROLLMENT_OPEN "$open"
    ;;
  *) echo 'Invalid AVELIUS_ACCOUNTS_ROLLOUT. Use prepare or open.' >&2; exit 1 ;;
esac
unset PRODUCTION_ENV_FILE OPENAI_REALTIME_API_KEY OPENAI_REVIEW_API_KEY value
unset AVELIUS_ACCOUNT_SIGNING_KEY AVELIUS_ACCOUNT_PROTECTION_KEY AVELIUS_INVITE_ENCRYPTION_KEY
registry="$(aws sts get-caller-identity --query Account --output text).dkr.ecr.$AWS_REGION.amazonaws.com"
aws ecr get-login-password | docker login --username AWS --password-stdin "$registry" >/dev/null
source deploy/verified-images.sh
for service in cases encounters frontend; do
  publish_service_image "$service"
done
cp deploy/{compose.yaml,Caddyfile,activate-api.sh,release-runtime.sh} "$work/"
(cd "$work" && sha256sum compose.yaml Caddyfile images.env release-runtime.sh > SHA256SUMS)
for file in compose.yaml Caddyfile activate-api.sh images.env release-runtime.sh SHA256SUMS; do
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
