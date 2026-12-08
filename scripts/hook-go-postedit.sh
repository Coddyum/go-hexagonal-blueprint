#!/usr/bin/env bash
# hook-go-postedit.sh
# PostToolUse hook (Edit|Write|MultiEdit). Reads the hook JSON on stdin and takes the edited file.
# If it is a .go: go build + go vet + structural guards. Exit 2 = blocks (feedback to the agent).
# Does nothing when the tool did not touch a .go.

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
payload="$(cat)"

# The edited file, from the hook payload (tool_input.file_path).
file="$(printf '%s' "$payload" | sed -nE 's/.*"file_path"[[:space:]]*:[[:space:]]*"([^"]+)".*/\1/p' | head -n1)"

[[ -n "$file" && "$file" == *.go ]] || exit 0

# The Go module is the repository root.
cd "$ROOT" || exit 0

fail=0

# 1. Build + vet of the whole module (an error elsewhere must block too).
if ! go build ./... 2>&1; then
	echo "hook: go build fails — fix it before going on." >&2
	fail=2
fi
if ! go vet ./... 2>&1; then
	echo "hook: go vet fails." >&2
	fail=2
fi

# 2. Imports between features (when the file sits in a feature).
if [[ "$file" == *internal/feature/* ]]; then
	if ! "$ROOT/scripts/check-cross-feature-imports.sh" >&2; then
		fail=2
	fi
fi

# 3. Sommaire of the edited file (scripts/sommaire.py postedit): line numbers and order fixed in place, by
#    name; then names, missing rows, block position and descriptions checked (exit 2 when wrong); and the
#    description of each declaration the edit changed handed back to the agent, who re-reads it and
#    rewrites it if it no longer holds (file-sommaire.md). With no failure, that reminder goes out as
#    additional context (JSON on stdout, exit 0); after a failure above, it joins stderr.
if (( fail )); then
	printf '%s' "$payload" | python3 "$ROOT/scripts/sommaire.py" postedit --stderr
else
	printf '%s' "$payload" | python3 "$ROOT/scripts/sommaire.py" postedit || fail=2
fi

exit $fail
