#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

STAGING_HOME="${STAGING_HOME:-/opt/taskmanly-ai-staging}"

command="${1:-}"
sha="${2:-}"
if [[ "$command" != "deploy" ]]; then
  echo "Usage: taskmanly-ai-staging deploy <commit-sha>" >&2
  exit 2
fi
if [[ ! "$sha" =~ ^[0-9a-f]{40}$ ]]; then
  echo "The commit must be a full 40-character SHA" >&2
  exit 2
fi

source "$STAGING_HOME/host.env"
work="$(mktemp -d)"
container=""
cleanup() {
  if [[ -n "$container" ]]; then
    docker rm "$container" > /dev/null || true
  fi
  rm -rf -- "$work"
}
trap cleanup EXIT

mkdir "$work/docker"
aws ecr get-login-password --region "$AWS_REGION" |
  docker --config "$work/docker" login --username AWS --password-stdin "${ECR_REPOSITORY_URI%%/*}" > /dev/null
image="$ECR_REPOSITORY_URI:$sha"
docker --config "$work/docker" pull --quiet "$image" > /dev/null
container="$(docker create "$image")"
docker cp "$container:/app/deploy/staging/ai-staging.sh" "$work/ai-staging.sh" > /dev/null

bash "$work/ai-staging.sh" deploy "$sha"
