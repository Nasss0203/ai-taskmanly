#!/usr/bin/env bash
set -euo pipefail

tag="$1"
sha="$2"
branch="${3:-origin/main}"

if [[ ! "$tag" =~ ^v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]]; then
  echo "Tag $tag must look like v1.2.3" >&2
  exit 1
fi

if ! git merge-base --is-ancestor "$sha" "$branch" 2> /dev/null; then
  echo "Commit $sha of tag $tag is not on $branch" >&2
  exit 1
fi

echo "Tag $tag is on $branch"
