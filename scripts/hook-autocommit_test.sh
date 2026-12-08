#!/usr/bin/env bash
# hook-autocommit_test.sh — table test of scripts/hook-autocommit.sh in a throwaway git repository: a checkpoint
# on a work branch, none on main, on a release branch, on a detached HEAD or for a file outside the repository.
# Run: ./scripts/hook-autocommit_test.sh  (also part of `make lint`).

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
REPO="$WORK/repo"
export GIT_AUTHOR_NAME=t GIT_AUTHOR_EMAIL=t@example.com GIT_COMMITTER_NAME=t GIT_COMMITTER_EMAIL=t@example.com

mkdir -p "$REPO/scripts" "$REPO/docs"
cp "$ROOT/scripts/hook-autocommit.sh" "$REPO/scripts/"
cd "$REPO" || exit 1
echo one >docs/a.md
git init -q -b main . && git add -A && git commit -qm base

failures=0
total=0

# check NAME EXPECTED_EXIT EXPECTED_COMMITS(on HEAD since the case started) PATTERN(stderr, "" = any)
check() {
	local name="$1" want_exit="$2" want_commits="$3" pattern="$4" before output got commits
	before="$(git rev-parse HEAD)"
	echo "$name" >>docs/a.md
	output="$(printf '{"tool_input":{"file_path":"%s"}}' "${FILE:-$REPO/docs/a.md}" | bash scripts/hook-autocommit.sh 2>&1)"
	got=$?
	commits="$(git rev-list --count "$before..HEAD")"
	total=$((total + 1))
	if [ "$got" != "$want_exit" ] || [ "$commits" != "$want_commits" ]; then
		echo "FAIL [$name]: exit $got (expected $want_exit), $commits commit(s) (expected $want_commits) — $output"
		failures=$((failures + 1))
	elif [ -n "$pattern" ] && ! grep -Eq -- "$pattern" <<<"$output"; then
		echo "FAIL [$name]: output does not match « $pattern » — $output"
		failures=$((failures + 1))
	fi
}

check "main: refused, nothing committed" 2 0 "checkpoint refused: « main »"
git stash -q
git switch -qc release/1.4
check "release: refused" 2 0 "« release/1.4 » takes nothing"
git stash -q
git switch -qc feat/trial
check "work branch: one checkpoint" 0 1 ""
git log -1 --format=%s | grep -q '^checkpoint: docs/a.md$' || { echo "FAIL [checkpoint message]"; failures=$((failures + 1)); }
total=$((total + 1))
git switch -q --detach
check "detached HEAD: nothing, without blocking" 0 0 ""
git checkout -q -- docs/a.md
git switch -q main
FILE="$WORK/elsewhere.md" check "file outside the repository: ignored" 0 0 ""

if [ "$failures" -ne 0 ]; then
	echo "hook-autocommit: $failures / $total cases FAILED"
	exit 1
fi
echo "hook-autocommit: $total cases OK"
