#!/usr/bin/env bash
set -uo pipefail

FAKE_REPO="$(cd "$(dirname "$0")/../../.." && pwd)"
SCRIPTS="$FAKE_REPO/deploy/staging"
root="$(mktemp -d)"
trap 'rm -rf -- "$root"' EXIT

mkdir "$root/bin"
for name in docker aws curl git; do
  cp "$SCRIPTS/tests/fake-command.sh" "$root/bin/$name"
  chmod +x "$root/bin/$name"
done
PATH="$root/bin:$PATH"
export PATH FAKE_REPO FAKE STAGING_HOME
export START_TIMEOUT_SECONDS=1

SHA="$(printf 'b%.0s' {1..40})"
IMAGE="registry.example.test/ai-taskmanly:$SHA"
SECRET="tok'en\"\$HOME #x\\=="
failures=0
passed=0
case_number=0
status=0

write_parameters() {
  python3 -I - "$FAKE/parameters.json" "$SECRET" "$@" << 'PYTHON'
import json
import sys

output, secret, *changes = sys.argv[1:]
settings = {
    "AI_INTERNAL_TOKEN": secret,
    "OLLAMA_MODEL": "qwen3:1.7b",
    "OLLAMA_CONTINUE_MODEL": "qwen3:4b-instruct",
    "OLLAMA_PAGE_COMPOSITION_MODEL": "qwen3:4b-instruct",
    "OLLAMA_EMBEDDING_MODEL": "qwen3-embedding:0.6b",
    "OLLAMA_MODEL_NUM_GPU": "{}",
}
for change in changes:
    name, value = change.split("=", 1)
    if value == "REMOVE":
        settings.pop(name)
    else:
        settings[name] = value.replace("NEWLINE", "\n")
with open(output, "w", encoding="utf-8") as file:
    json.dump(
        {
            "Parameters": [
                {"Name": f"/taskmanly-ai/staging/{name}", "Value": value}
                for name, value in settings.items()
            ]
        },
        file,
    )
PYTHON
}

new_case() {
  case_number=$((case_number + 1))
  title="$1"
  FAKE="$root/case-$case_number/fake"
  STAGING_HOME="$root/case-$case_number/home"
  mkdir -p "$FAKE" "$STAGING_HOME"
  : > "$FAKE/calls"
  printf '%s\n' \
    'AWS_REGION=ap-southeast-1' \
    'ECR_REPOSITORY_URI=registry.example.test/ai-taskmanly' \
    'LOG_GROUP=/taskmanly-ai/staging' > "$STAGING_HOME/host.env"
  write_parameters
}

run() {
  status=0
  timeout 30 bash "$SCRIPTS/ai-staging.sh" "$@" > "$FAKE/output" 2>&1 || status=$?
}

check() {
  if "${@:2}"; then
    passed=$((passed + 1))
  else
    failures=$((failures + 1))
    echo "FAILED: $title: $1"
    sed 's/^/  /' "$FAKE/output" 2> /dev/null
    echo "  calls: $(tr '\n' ';' < "$FAKE/calls")"
  fi
}

succeeded() { ((status == 0)); }
failed() { ((status != 0 && status != 99 && status != 124)); }
calls_are() { [[ "$(paste -sd, - < "$FAKE/calls")" == "$1" ]]; }
not_called() { ! grep -q "$1" "$FAKE/calls"; }
says() { grep -qF "$1" "$FAKE/output"; }
no_secret() { ! grep -qF "$SECRET" "$FAKE/output"; }
health_calls="curl http://127.0.0.1:8000/api/v1/health,curl http://127.0.0.1:8000/internal/v1/health"
pull_calls="pull-model qwen3-embedding:0.6b,pull-model qwen3:1.7b,pull-model qwen3:4b-instruct"
load_calls="load-model qwen3:1.7b,load-model qwen3:4b-instruct"

new_case "deploy"
run deploy "$SHA"
check "succeeds" succeeded
check "pulls, starts, checks health, then readies the models" calls_are   "pull $IMAGE,start,$health_calls,$pull_calls,$load_calls"
check "says it is done" says "Deployed $SHA"
check "keeps the model download progress out of the output" bash -c '! grep -q "pulling progress" "$FAKE/output"'
check "runs the image of the commit" test "$(cat "$FAKE/seen-image")" = "$IMAGE"
check "keeps the token unchanged in the settings" grep -qxF "AI_INTERNAL_TOKEN=$SECRET" "$STAGING_HOME/current/ai.env"
check "sends the token to the internal health check" grep -qxF "X-Internal-Service-Token: $SECRET" "$FAKE/seen-header"
check "lets only the owner read the settings" test "$(stat -c %a "$STAGING_HOME/current/ai.env")" = 600
check "installs the script from the image" cmp -s "$SCRIPTS/ai-staging.sh" "$STAGING_HOME/ai-staging.sh"
check "lets only the owner run the script" test "$(stat -c %a "$STAGING_HOME/ai-staging.sh")" = 700
check "removes the work folder" test ! -e "$STAGING_HOME/next"
check "does not print the token" no_secret

new_case "second deploy"
run deploy "$SHA"
: > "$FAKE/calls"
write_parameters "OLLAMA_MODEL=qwen3:4b-instruct"
run deploy "$SHA"
check "succeeds" succeeded
check "uses the new settings" grep -qxF "OLLAMA_MODEL=qwen3:4b-instruct" "$STAGING_HOME/current/ai.env"

for step in start curl; do
  new_case "$step failure"
  touch "$FAKE/fail-$step"
  run deploy "$SHA"
  check "fails" failed
  check "prints the service logs" says "ai log line"
  check "does not print the token" no_secret
done

for step in pull-model load-model; do
  new_case "$step failure during deploy"
  touch "$FAKE/fail-$step"
  run deploy "$SHA"
  check "fails" failed
  check "prints the service logs" says "ai log line"
  check "does not say it is done" bash -c '! grep -q "Deployed" "$FAKE/output"'
done

for step in pull parameters config; do
  new_case "$step failure"
  touch "$FAKE/fail-$step"
  run deploy "$SHA"
  check "fails" failed
  check "does not start anything" not_called "start"
  check "does not print the token" no_secret
done

for change in \
  "AI_INTERNAL_TOKEN=REMOVE" \
  "AI_INTERNAL_TOKEN= " \
  "OLLAMA_EMBEDDING_MODEL=REMOVE" \
  "OLLAMA_BASE_URL=http://elsewhere:11434" \
  "APP_ENV=development" \
  "lower=value" \
  "EXTRA=firstNEWLINEsecond"; do
  new_case "settings with $change"
  write_parameters "$change"
  run deploy "$SHA"
  check "fails" failed
  check "does not start anything" not_called "start"
  check "does not print the token" no_secret
done

new_case "incomplete settings"
python3 -I -c 'import json, sys
path = sys.argv[1]
data = json.load(open(path))
data["NextToken"] = "more"
json.dump(data, open(path, "w"))' "$FAKE/parameters.json"
run deploy "$SHA"
check "fails" failed
check "does not start anything" not_called "start"

for invalid in "" "abc" "$SHA; id" "${SHA^^}"; do
  new_case "commit '$invalid'"
  run deploy "$invalid"
  check "is refused" failed
  check "does nothing" test ! -s "$FAKE/calls"
done

new_case "pull models"
run deploy "$SHA"
: > "$FAKE/calls"
run pull-models
check "succeeds" succeeded
check "pulls each model once" calls_are \
  "pull-model qwen3-embedding:0.6b,pull-model qwen3:1.7b,pull-model qwen3:4b-instruct"

new_case "pull models with a bad name"
run deploy "$SHA"
write_parameters "OLLAMA_WRITING_MODEL=-x"
: > "$FAKE/calls"
run deploy "$SHA"
check "deploy stops before pulling" not_called "pull-model"
check "deploy fails" failed
: > "$FAKE/calls"
run pull-models
check "is refused" failed
check "pulls nothing" not_called "pull-model"

new_case "load models after a restart"
run deploy "$SHA"
: > "$FAKE/calls"
run load-models
check "succeeds" succeeded
check "loads only the chat models" calls_are "$load_calls"

new_case "pull model failure"
run deploy "$SHA"
touch "$FAKE/fail-pull-model"
run pull-models
check "fails" failed
check "prints why the pull failed" says "pull error detail"

new_case "before the first deploy"
run pull-models
check "pull-models is refused" failed
run load-models
check "load-models is refused" failed
run status
check "status is refused" failed
check "does nothing" test ! -s "$FAKE/calls"

new_case "status"
run deploy "$SHA"
: > "$FAKE/calls"
run status
check "succeeds" succeeded
check "shows containers, models and health" calls_are "ps,ollama-ps,$health_calls"
touch "$FAKE/fail-curl"
run status
check "fails when unhealthy" failed

new_case "server command"
timeout 30 bash "$SCRIPTS/taskmanly-ai-staging.sh" deploy "$SHA" > "$FAKE/output" 2>&1
status=$?
check "runs the script from the image" succeeded
check "takes the script from the image first" test "$(sed -n 2p "$FAKE/calls")" = "take-script"
check "deploys the commit" says "Deployed $SHA"
for arguments in "status $SHA" "pull-models $SHA" "deploy abc" "deploy ${SHA^^}"; do
  : > "$FAKE/calls"
  status=0
  read -r -a words <<< "$arguments"
  bash "$SCRIPTS/taskmanly-ai-staging.sh" "${words[@]}" > "$FAKE/output" 2>&1 || status=$?
  check "refuses '$arguments'" failed
  check "does nothing for '$arguments'" test ! -s "$FAKE/calls"
done

for image in found missing denied; do
  new_case "ECR image is $image"
  echo "$image" > "$FAKE/ecr-image"
  status=0
  result="$(bash "$SCRIPTS/ecr-image-exists.sh" ai-taskmanly "$SHA" 2> "$FAKE/output")" || status=$?
  case "$image" in
    found) check "returns true" test "$status:$result" = "0:true" ;;
    missing) check "returns false" test "$status:$result" = "0:false" ;;
    denied) check "fails" test "$status:$result" = "1:" ;;
  esac
done

OLD="$(printf 'a%.0s' {1..40})"
new_case "latest commit check"
printf '%s	refs/heads/develop
' "$SHA" > "$FAKE/head"
check "accepts the latest commit" test   "$(bash "$SCRIPTS/is-latest-commit.sh" url develop "$SHA")" = true
check "finds an old commit" test   "$(bash "$SCRIPTS/is-latest-commit.sh" url develop "$OLD")" = false
rm "$FAKE/head"
status=0
bash "$SCRIPTS/is-latest-commit.sh" url develop "$SHA" > "$FAKE/output" 2>&1 || status=$?
check "fails when the branch cannot be read" failed

run_ssm() {
  new_case "SSM status $1"
  tr ',' '
' <<< "$1" > "$FAKE/statuses"
  status=0
  POLL_SECONDS=0 MAX_POLLS="$(wc -l < "$FAKE/statuses")"     bash "$SCRIPTS/run-ssm-deploy.sh" "${2-$SHA}" i-123 > "$FAKE/output" 2>&1 || status=$?
}

run_ssm "error,Pending,InProgress,Delayed,Success"
check "waits for success" succeeded
check "sends only the commit to the deploy document" grep -q   -- "--document-name TaskmanlyAiStagingDeploy --instance-ids i-123 --parameters CommitSha=$SHA " "$FAKE/calls"
for result in Failed Cancelled TimedOut DeliveryTimedOut Undeliverable SomethingNew; do
  run_ssm "InProgress,$result"
  check "fails" failed
  check "stops at that status" says "ended with status $result"
done
run_ssm "InProgress,InProgress"
check "fails when it never finishes" failed
run_ssm "Success" "abc"
check "refuses a short commit" failed
check "does not call SSM" test ! -s "$FAKE/calls"

new_case "unknown command"
run restart
check "is refused" failed
check "does nothing" test ! -s "$FAKE/calls"

echo "$passed checks passed, $failures failed in $case_number cases"
((failures == 0))
