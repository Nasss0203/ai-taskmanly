#!/usr/bin/env bash
set -euo pipefail

repository_url="$1"
branch="$2"
sha="$3"

head="$(git ls-remote "$repository_url" "refs/heads/$branch" | cut -f1)"
if [[ ! "$head" =~ ^[0-9a-f]{40}$ ]]; then
  echo "Could not read the latest commit of $branch" >&2
  exit 1
fi

if [[ "$head" == "$sha" ]]; then
  echo "true"
else
  echo "false"
fi
