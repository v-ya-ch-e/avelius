# Immutable ECR tags identify the source inputs for each service. The release
# manifest pins the registry digest. Retries can reuse previously pushed images.
publish_service_image() {
  local service=$1 repo="avelius/$1" target="$registry/avelius/$1" tag digest
  local -a build
  case $service in
    cases|encounters)
      build=(-f "backend/$service/Dockerfile" backend)
      ;;
    frontend)
      build=(frontend-case-studio)
      ;;
    *) return 1 ;;
  esac
  tag="src-$(python3 .github/ci_scope.py --image-key "$service" "$GITHUB_SHA")"
  digest=$(aws ecr batch-get-image --repository-name "$repo" --image-ids "imageTag=$tag" --query 'images[0].imageId.imageDigest' --output text)
  if [[ $digest == None ]]; then
    docker build --platform linux/amd64 -t "$target:$tag" "${build[@]}"
    docker push "$target:$tag"
    digest=$(aws ecr describe-images --repository-name "$repo" --image-ids "imageTag=$tag" --query 'imageDetails[0].imageDigest' --output text)
  fi
  [[ $digest =~ ^sha256:[a-f0-9]{64}$ ]] || return 1
  printf '%s_IMAGE=%s@%s\n' "${service^^}" "$target" "$digest" >> "$work/images.env"
}
