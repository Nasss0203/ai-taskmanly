#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

STAGING_HOME="${STAGING_HOME:-/opt/taskmanly-ai-staging}"
PARAMETER_PATH="/taskmanly-ai/staging"
START_TIMEOUT_SECONDS="${START_TIMEOUT_SECONDS:-300}"

work=""

log() {
  printf '%s %s\n' "$(date -u +%FT%TZ)" "$*"
}

die() {
  printf '%s ERROR: %s\n' "$(date -u +%FT%TZ)" "$*" >&2
  exit 1
}

cleanup() {
  local status=$?
  [[ -z "$work" ]] || rm -rf -- "$work"
  exit "$status"
}

require_sha() {
  [[ "$1" =~ ^[0-9a-f]{40}$ ]] || die "The commit must be a full 40-character SHA"
}

read_setting() {
  local line
  while IFS= read -r line || [[ -n "$line" ]]; do
    if [[ "${line%%=*}" == "$2" ]]; then
      printf '%s' "${line#*=}"
      return 0
    fi
  done < "$1"
  return 1
}

compose() {
  local release="$1"
  shift
  AI_IMAGE_URI="$(cat "$release/image")" \
    AWS_REGION="$AWS_REGION" \
    LOG_GROUP="$LOG_GROUP" \
    docker compose \
    --env-file /dev/null \
    --project-directory "$release" \
    -f "$release/compose.yml" \
    "$@"
}

fetch_parameters() {
  aws ssm get-parameters-by-path \
    --region "$AWS_REGION" \
    --path "$PARAMETER_PATH" \
    --with-decryption \
    --output json > "$work/parameters.json" || die "Could not read $PARAMETER_PATH from Parameter Store"
  python3 -I - "$work/parameters.json" "$PARAMETER_PATH" "$1" "$2" << 'PYTHON'
import json
import re
import sys

source, prefix, required_file, output = sys.argv[1:]
with open(source, encoding="utf-8") as file:
    response = json.load(file)
if response.get("NextToken"):
    sys.exit("ERROR: the list of parameters is incomplete")

reserved = {"AI_IMAGE_URI", "APP_ENV", "OLLAMA_BASE_URL", "PATH"}
settings = {}
for parameter in response["Parameters"]:
    name = parameter["Name"][len(prefix) + 1 :]
    value = parameter["Value"]
    if not re.fullmatch(r"[A-Z][A-Z0-9_]*", name) or name in reserved:
        sys.exit(f"ERROR: parameter name {name!r} is not allowed")
    if any(character in value for character in "\r\n\0"):
        sys.exit(f"ERROR: {name} must be a single line")
    settings[name] = value

with open(required_file, encoding="utf-8") as file:
    required = file.read().split()
missing = [name for name in required if not settings.get(name, "").strip()]
if missing:
    sys.exit("ERROR: missing parameters: " + ", ".join(missing))

with open(output, "w", encoding="utf-8", newline="\n") as file:
    for name, value in sorted(settings.items()):
        file.write(f"{name}={value}\n")
PYTHON
  rm -f -- "$work/parameters.json"
}

check_health() {
  printf 'X-Internal-Service-Token: %s\n' "$(read_setting "$1/ai.env" AI_INTERNAL_TOKEN)" > "$work/header"
  curl --fail --silent --show-error --output /dev/null --max-time 10 \
    http://127.0.0.1:8000/api/v1/health &&
    curl --fail --silent --show-error --output /dev/null --max-time 10 \
      -H "@$work/header" http://127.0.0.1:8000/internal/v1/health
}

show_logs() {
  compose "$1" logs --no-color --tail 50 ai ollama >&2 || true
}

deploy() {
  local commit="$1" image next="$STAGING_HOME/next" current="$STAGING_HOME/current" container
  require_sha "$commit"
  image="$ECR_REPOSITORY_URI:$commit"

  rm -rf -- "$next"
  mkdir -p "$next" "$work/docker"
  aws ecr get-login-password --region "$AWS_REGION" |
    docker --config "$work/docker" login --username AWS --password-stdin "${ECR_REPOSITORY_URI%%/*}" > /dev/null
  log "Pulling $image"
  docker --config "$work/docker" pull --quiet "$image" > /dev/null

  container="$(docker create "$image")"
  docker cp "$container:/app/deploy/staging/." "$next" > /dev/null
  docker rm "$container" > /dev/null
  printf '%s\n' "$image" > "$next/image"
  fetch_parameters "$next/required-env.txt" "$next/ai.env"
  compose "$next" config --quiet

  rm -rf -- "$current"
  mv -- "$next" "$current"
  log "Starting $commit"
  if ! compose "$current" up --detach --wait --wait-timeout "$START_TIMEOUT_SECONDS" < /dev/null; then
    show_logs "$current"
    die "The AI service did not become healthy. Deploy the previous commit again to go back"
  fi
  if ! check_health "$current"; then
    show_logs "$current"
    die "The AI service does not answer on port 8000 with the token. Deploy the previous commit again to go back"
  fi
  cp -- "$current/ai-staging.sh" "$STAGING_HOME/ai-staging.sh.new"
  chmod 700 "$STAGING_HOME/ai-staging.sh.new"
  mv -f -- "$STAGING_HOME/ai-staging.sh.new" "$STAGING_HOME/ai-staging.sh"
  if ! pull_models "$current" || ! load_chat_models "$current"; then
    show_logs "$current"
    die "The AI service is running, but its models are not ready"
  fi
  log "Deployed $commit"
}

require_current() {
  [[ -f "$STAGING_HOME/current/ai.env" ]] || die "Nothing is deployed yet. Run deploy first"
}

list_models() {
  local model
  sed -n "$2" "$1/ai.env" | sort -u > "$work/models"
  [[ -s "$work/models" ]] || die "No OLLAMA_*MODEL setting found"
  while IFS= read -r model; do
    [[ "$model" =~ ^[A-Za-z0-9][A-Za-z0-9._:/-]*$ ]] || die "Model name '$model' is not allowed"
  done < "$work/models"
}

pull_models() {
  local model
  list_models "$1" 's/^OLLAMA_[A-Z_]*MODEL=//p'
  while IFS= read -r model; do
    log "Pulling model $model"
    if ! compose "$1" exec -T ollama ollama pull "$model" < /dev/null > "$work/pull.log" 2>&1; then
      tail -n 20 "$work/pull.log" >&2
      return 1
    fi
  done < "$work/models"
  log "Models are ready"
}

load_chat_models() {
  local model
  list_models "$1" '/^OLLAMA_EMBEDDING_MODEL=/d; s/^OLLAMA_[A-Z_]*MODEL=//p'
  while IFS= read -r model; do
    log "Loading model $model onto the GPU"
    compose "$1" exec -T ai python -c '
import json, sys, urllib.request
from app.core.config import get_settings
body = {"model": sys.argv[1], "options": {"num_ctx": get_settings().ollama_num_ctx}}
request = urllib.request.Request(
    "http://ollama:11434/api/generate",
    data=json.dumps(body).encode(),
    headers={"Content-Type": "application/json"},
)
urllib.request.urlopen(request, timeout=600).read()
' "$model" < /dev/null || return 1
  done < "$work/models"
  log "Chat models are loaded"
}

status() {
  local current="$STAGING_HOME/current"
  require_current
  compose "$current" ps
  compose "$current" exec -T ollama ollama ps < /dev/null || true
  if check_health "$current"; then
    log "Health: ok"
  else
    die "Health: failed"
  fi
}

main() {
  local action="${1:-}"
  shift || true
  source "$STAGING_HOME/host.env"
  : "${AWS_REGION:?}" "${ECR_REPOSITORY_URI:?}" "${LOG_GROUP:?}"
  work="$(mktemp -d)"
  trap cleanup EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM

  case "$action" in
    deploy) deploy "${1:-}" ;;
    pull-models)
      require_current
      pull_models "$STAGING_HOME/current"
      ;;
    load-models)
      require_current
      load_chat_models "$STAGING_HOME/current"
      ;;
    status) status ;;
    *) die "Usage: ai-staging.sh deploy <commit-sha> | pull-models | load-models | status" ;;
  esac
}

main "$@"
