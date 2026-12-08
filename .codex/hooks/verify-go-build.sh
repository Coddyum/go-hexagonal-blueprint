#!/usr/bin/env bash
# Codex PostToolUse hook: validate the Go files touched by an apply_patch before continuing.
# Autonomy-friendly — it never blocks commands, only bad code (broken build/vet, cross-feature
# import, wrong sommaire). Exit 2 blocks and feeds the message back to Codex.
set -euo pipefail

payload=$(cat)
root=$(git rev-parse --show-toplevel)
cd "$root"

# The Codex sandbox cannot write user Go caches. Build cache goes to the allowed temp dir;
# -buildvcs=false avoids writing the main module stat cache into GOMODCACHE; -mod=readonly
# guarantees the hook does not touch go.mod/go.sum.
go_cache_dir="${TMPDIR:-/tmp}/blueprint-go-build-cache"
mkdir -p "$go_cache_dir"
export GOCACHE="$go_cache_dir"
export GOFLAGS="${GOFLAGS:-} -mod=readonly -buildvcs=false"

# Codex passes the patch in tool_input.command. Does it touch a .go file?
patch=$(printf '%s' "$payload" | jq -r '.tool_input.command // ""')
printf '%s\n' "$patch" | grep -qE '^\*\*\* (Add|Update|Delete) File: .*\.go$' || exit 0

if ! build_output=$(go build ./... 2>&1); then
  { echo "BUILD BROKEN after Go edit"; echo "$build_output"; echo "Fix before continuing or declaring done."; } >&2
  exit 2
fi

if ! vet_output=$(go vet ./... 2>&1); then
  { echo "go vet failed after Go edit"; echo "$vet_output"; echo "Fix before continuing or declaring done."; } >&2
  exit 2
fi

if ! cross_output=$(./scripts/check-cross-feature-imports.sh 2>&1); then
  { echo "$cross_output"; echo "Fix the cross-feature import before continuing."; } >&2
  exit 2
fi

# Sommaire of every .go the patch adds or updates: line numbers and order fixed in place, the block
# checked (exit 2 with the problems), and the description of each touched declaration quoted back so it
# is re-read (.claude/rules/file-sommaire.md).
printf '%s' "$payload" | python3 ./scripts/sommaire.py postedit-patch
