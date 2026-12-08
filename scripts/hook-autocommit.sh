#!/usr/bin/env bash
# hook-autocommit.sh
# PostToolUse (Edit|Write|MultiEdit). ULTRA-FREQUENT checkpoint commit: as soon as an edit leaves the
# code in a VIABLE state (it compiles), commit a checkpoint. Do NOT wait for a feature to be finished.
# If it does not compile → no commit (history stays green).
#
# Viability by edited zone:
#   - *.go                 → `go build ./...` must pass.
#   - docs / sql / config  → viable as-is (text), commit.
#
# Never on main nor on a release branch: they take work only through a pull request (release-flow.md).
# There the edit stays uncommitted, in front of the human, and exit 2 tells the agent to move it to its
# own branch. No checkpoint on a detached HEAD either. Exit 0 everywhere else.
# Disable: export BLUEPRINT_AUTOCOMMIT=0.

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# Escape hatch (e.g. when you want grouped manual commits).
[[ "${BLUEPRINT_AUTOCOMMIT:-1}" == "0" ]] && exit 0

payload="$(cat)"
file="$(printf '%s' "$payload" | sed -nE 's/.*"file_path"[[:space:]]*:[[:space:]]*"([^"]+)".*/\1/p' | head -n1)"
[[ -n "$file" ]] || exit 0

# Only inside this repo.
case "$file" in "$ROOT"/*) ;; *) exit 0 ;; esac
# Noise / non-source.
case "$file" in */node_modules/*|*/.git/*|*/scratchpad/*|*/bin/*|*/.next/*|*/out/*) exit 0 ;; esac

# No commit during an in-progress merge/rebase.
gitdir="$(cd "$ROOT" && git rev-parse --git-dir 2>/dev/null)" || exit 0
[[ "$gitdir" != /* ]] && gitdir="$ROOT/$gitdir"
[[ -e "$gitdir/MERGE_HEAD" || -d "$gitdir/rebase-merge" || -d "$gitdir/rebase-apply" ]] && exit 0

branch="$(cd "$ROOT" && git symbolic-ref --quiet --short HEAD 2>/dev/null)" || exit 0
case "$branch" in
	main | release/*)
		echo "checkpoint refused: « $branch » takes nothing without a pull request (.claude/rules/release-flow.md)." \
			"${file#"$ROOT"/} stays modified, not committed. Move to your own branch before going on:" \
			"git switch -c fix/<name> (from main) or feat/<name> (from the release) — your changes follow." >&2
		exit 2
		;;
esac

# Viability check by zone.
ok=1
case "$file" in
	*.go) ( cd "$ROOT" && go build ./... ) >/dev/null 2>&1 || ok=0 ;;
	*) : ;; # docs / sql / config: viable as-is.
esac
[[ "$ok" == "1" ]] || exit 0

cd "$ROOT" || exit 0

# Nothing to commit for this file? `git status` sees a NEW file too: `git diff` alone ignores untracked
# files, so a file created while nothing else was modified was never checkpointed.
[[ -n "$(git status --porcelain -- "$file" 2>/dev/null)" ]] || exit 0

# Stage ONLY the edited file — never `-A`. Each checkpoint = the touched file only.
git add -- "$file" >/dev/null 2>&1 || exit 0
git diff --cached --quiet && exit 0 # file was git-ignored / nothing to commit

rel="${file#"$ROOT"/}"
git commit -q \
	-m "checkpoint: ${rel}" \
	-m "Auto-commit of a viable (compiling) state after edit — frequent checkpoint, not a finished feature." \
	>/dev/null 2>&1 || true

exit 0
