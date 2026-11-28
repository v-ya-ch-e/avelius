# Called only after CI qualifies the candidate. Bind one tested set to each SHA.
# A retry can rebuild Next with another build ID. Always publish the images from
# the first accepted receipt, including after a partially completed ECR upload.
select_verified_images() {
  local accepted="releases/backend/verified/$GITHUB_SHA"
  local bucket="s3://$RELEASE_BUCKET" source checksum origin item
  local -a files=(candidate-images.tar.gz smoke-images.tar.gz)
  if ! aws s3 cp "$bucket/$accepted" "$work/receipt" --only-show-errors 2>/dev/null; then
    origin="$release/verified-input-$(python3 -c 'import uuid; print(uuid.uuid4().hex)')"
    docker load -i "$RUNNER_TEMP/api-images/images.tar"
    docker load -i "$RUNNER_TEMP/frontend-image/frontend.tar"
    docker save "tested-cases:$GITHUB_SHA" "tested-encounters:$GITHUB_SHA" "tested-frontend:$GITHUB_SHA" | gzip -1 > "$work/candidate-images.tar.gz"
    cp "$RUNNER_TEMP/smoke-images/smoke-images.tar.gz" "$work/smoke-images.tar.gz"
    (cd "$work" && sha256sum "${files[@]}" > INPUT-SHA256)
    for item in "${files[@]}" INPUT-SHA256; do
      aws s3 cp "$work/$item" "$bucket/releases/backend/$origin/$item" --only-show-errors
    done
    checksum=$(sha256sum "$work/INPUT-SHA256" | cut -d' ' -f1)
    printf '%s %s\n' "$origin" "$checksum" > "$work/proposal"
    # Conditional creation makes the winning record immutable across concurrent retries.
    if aws s3api put-object --bucket "$RELEASE_BUCKET" --key "$accepted" --if-none-match '*' --body "$work/proposal" >/dev/null; then
      cp "$work/proposal" "$work/receipt"
    else
      aws s3 cp "$bucket/$accepted" "$work/receipt" --only-show-errors
    fi
  fi
  read -r source checksum < "$work/receipt"
  [[ $source == "$GITHUB_SHA/"* && $source =~ ^[a-f0-9]{40}/[0-9]+-[0-9]+/verified-input-[a-f0-9]{32}$ && $checksum =~ ^[a-f0-9]{64}$ ]]
  if [[ $source != "${origin:-}" ]]; then
    for item in INPUT-SHA256 "${files[@]}"; do
      aws s3 cp "$bucket/releases/backend/$source/$item" "$work/$item" --only-show-errors
    done
  fi
  (cd "$work" && printf '%s  INPUT-SHA256\n' "$checksum" | sha256sum -c --quiet - && sha256sum -c --quiet INPUT-SHA256)
  docker load -i "$work/candidate-images.tar.gz"
  rm -f "$work/candidate-images.tar.gz"
}
