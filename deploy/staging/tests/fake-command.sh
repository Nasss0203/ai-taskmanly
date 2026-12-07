#!/usr/bin/env bash
set -euo pipefail

name="$(basename "$0")"
args="$*"

fails() {
  [[ -e "$FAKE/fail-$1" ]]
}

record() {
  printf '%s\n' "$*" >> "$FAKE/calls"
}

run_compose() {
  local release
  release="$(sed -n 's/.*--project-directory \([^ ]*\) .*/\1/p' <<< "$args")"
  [[ -f "$release/compose.yml" ]] || exit 98
  case "$args" in
    *" config --quiet")
      printf '%s' "$AI_IMAGE_URI" > "$FAKE/seen-image"
      ! fails config
      ;;
    *" up --detach"*)
      record "start"
      ! fails start
      ;;
    *" logs "*)
      record "logs"
      echo "ai log line"
      ;;
    *" exec -T ollama ollama pull "*)
      record "pull-model ${args##* }"
      echo "pulling progress bar"
      if fails pull-model; then
        echo "pull error detail" >&2
        exit 1
      fi
      ;;
    *" exec -T ai python -c "*)
      record "load-model ${args##* }"
      ! fails load-model
      ;;
    *" exec -T ollama ollama ps")
      record "ollama-ps"
      ;;
    *" ps")
      record "ps"
      ;;
    *)
      echo "Unexpected compose call: $args" >&2
      exit 99
      ;;
  esac
}

run_docker() {
  case "$args" in
    "compose "*) run_compose ;;
    *" login "*) cat > /dev/null ;;
    *" pull "*)
      record "pull ${args##* }"
      ! fails pull
      ;;
    "create "*) echo "container" ;;
    "cp container:/app/deploy/staging/. "*)
      cp "$FAKE_REPO/deploy/staging/compose.yml" "$FAKE_REPO/deploy/staging/required-env.txt" \
        "$FAKE_REPO/deploy/staging/ai-staging.sh" "$3"
      ;;
    "cp container:/app/deploy/staging/ai-staging.sh "*)
      record "take-script"
      cp "$FAKE_REPO/deploy/staging/ai-staging.sh" "$3"
      ;;
    "rm "*) ;;
    *)
      echo "Unexpected docker call: $args" >&2
      exit 99
      ;;
  esac
}

run_aws() {
  case "$args" in
    "ecr get-login-password "*) echo "token" ;;
    "ssm get-parameters-by-path "*"--path /taskmanly-ai/staging "*)
      ! fails parameters || exit 254
      cat "$FAKE/parameters.json"
      ;;
    "ecr describe-images "*)
      case "$(cat "$FAKE/ecr-image")" in
        found) echo "sha256:abc" ;;
        missing)
          echo "An error occurred (ImageNotFoundException) when calling DescribeImages" >&2
          exit 254
          ;;
        *)
          echo "An error occurred (AccessDeniedException) when calling DescribeImages" >&2
          exit 254
          ;;
      esac
      ;;
    "ssm send-command "*)
      record "send $args"
      echo "command-id"
      ;;
    "ssm get-command-invocation "*"--query Status "*)
      status="$(head -n 1 "$FAKE/statuses")"
      sed -i '1d' "$FAKE/statuses"
      if [[ "$status" == "error" ]]; then exit 254; fi
      echo "$status"
      ;;
    "ssm get-command-invocation "*) echo "output" ;;
    *)
      echo "Unexpected aws call: $args" >&2
      exit 99
      ;;
  esac
}

run_curl() {
  local header=""
  if [[ "$args" == *" -H @"* ]]; then
    header="$(sed -n 's/.* -H @\([^ ]*\) .*/\1/p' <<< "$args")"
    cp "$header" "$FAKE/seen-header"
  fi
  record "curl ${args##* }"
  ! fails curl
}

case "$name" in
  docker) run_docker "$@" ;;
  aws) run_aws "$@" ;;
  curl) run_curl ;;
  git) if [[ -e "$FAKE/head" ]]; then cat "$FAKE/head"; fi ;;
  *) exit 99 ;;
esac
