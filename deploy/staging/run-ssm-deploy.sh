#!/usr/bin/env bash
set -euo pipefail

sha="$1"
instance_id="$2"
poll_seconds="${POLL_SECONDS:-10}"
max_polls="${MAX_POLLS:-330}"

if [[ ! "$sha" =~ ^[0-9a-f]{40}$ ]]; then
  echo "The commit must be a full 40-character SHA" >&2
  exit 2
fi

command_id="$(aws ssm send-command \
  --document-name TaskmanlyAiStagingDeploy \
  --instance-ids "$instance_id" \
  --parameters "CommitSha=$sha" \
  --timeout-seconds 120 \
  --comment "Deploy $sha" \
  --query Command.CommandId --output text)"
echo "SSM command: $command_id"

print_output() {
  aws ssm get-command-invocation --command-id "$command_id" --instance-id "$instance_id" \
    --query '[StandardOutputContent,StandardErrorContent]' --output text || true
}

for ((poll = 1; poll <= max_polls; poll++)); do
  sleep "$poll_seconds"
  if ! status="$(aws ssm get-command-invocation --command-id "$command_id" \
    --instance-id "$instance_id" --query Status --output text 2>&1)"; then
    echo "Could not read the command status yet" >&2
    continue
  fi
  case "$status" in
    Success)
      print_output
      exit 0
      ;;
    Pending | InProgress | Delayed | Cancelling) ;;
    *)
      print_output
      echo "The deploy ended with status $status" >&2
      exit 1
      ;;
  esac
done

echo "Timed out waiting for the deploy. It may still be running on the server" >&2
exit 1
