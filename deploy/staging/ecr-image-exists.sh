#!/usr/bin/env bash
set -euo pipefail

repository="$1"
tag="$2"

if output="$(aws ecr describe-images --repository-name "$repository" \
  --image-ids "imageTag=$tag" --query 'imageDetails[0].imageDigest' --output text 2>&1)"; then
  echo "true"
elif [[ "$output" == *"(ImageNotFoundException)"* ]]; then
  echo "false"
else
  echo "Could not check ECR for $tag: $output" >&2
  exit 1
fi
