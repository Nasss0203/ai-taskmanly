#!/usr/bin/env bash
set -uo pipefail

script="$(cd "$(dirname "$0")" && pwd)/check-release-tag.sh"
root="$(mktemp -d)"
trap 'rm -rf -- "$root"' EXIT
failures=0

git init --quiet --initial-branch=main "$root/repo"
cd "$root/repo" || exit 1
git -c user.name=test -c user.email=test@example.test commit --quiet --allow-empty -m first
on_main="$(git rev-parse HEAD)"
git switch --quiet -c feature
git -c user.name=test -c user.email=test@example.test commit --quiet --allow-empty -m second
off_main="$(git rev-parse HEAD)"

expect() {
  local want="$1" title="$2" status=0
  bash "$script" "${@:3}" main > /dev/null 2>&1 || status=$?
  if [[ "$want" == pass && "$status" != 0 || "$want" == fail && "$status" == 0 ]]; then
    echo "FAILED: $title"
    failures=$((failures + 1))
  fi
}

expect pass "accepts a version tag on main" v1.2.0 "$on_main"
expect pass "accepts a large version" v10.20.30 "$on_main"
expect fail "refuses a commit outside main" v1.2.0 "$off_main"
expect fail "refuses an unknown commit" v1.2.0 "$(printf 'f%.0s' {1..40})"
for tag in v1.2 1.2.0 v1.2.0-rc1 release-1 v01.2.0 "v1.2.0; id" ""; do
  expect fail "refuses tag '$tag'" "$tag" "$on_main"
done

echo "check-release-tag: $failures failed"
((failures == 0))
