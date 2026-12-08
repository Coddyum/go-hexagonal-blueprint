#!/usr/bin/env bash
# block-prod.sh — PreToolUse(Bash) guard shared by Claude Code and Codex. Blocks production-touching
# commands, pushes that could land on main or delete a remote branch, and irreversible git.
# Dev/sandbox autonomy is UNAFFECTED (up-dev, sqlc, tests, local merges, dev tooling all pass).
#
# Authorization never comes from the command itself: an agent can type anything, so a command that
# mentions ALLOW_PROD is refused. The human either runs the approved command in their own terminal,
# or starts the agent session with ALLOW_PROD=1 already exported (the hook reads its own environment).
#
# The hook reads the WHOLE text of the command, heredocs and commit messages included: a commit message
# that quotes a production command is refused too — write it to a file and `git commit -F <file>`.
#
# Exit 2 blocks and feeds the reason back to the agent. Tests: scripts/block-prod_test.sh.
# Add your own providers in the « Project-specific » block below, with a case in the test.

set -uo pipefail

payload="$(cat)"
if command -v jq >/dev/null 2>&1; then
	cmd="$(printf '%s' "$payload" | jq -r '.tool_input.command // .tool_input.cmd // ""' 2>/dev/null || true)"
else
	cmd="$(printf '%s' "$payload" | sed -nE 's/.*"command"[[:space:]]*:[[:space:]]*"(([^"\\]|\\.)*)".*/\1/p' | head -n1)"
fi
[ -n "$cmd" ] || exit 0

# Human authorization: set in the environment of the agent session, never in the command.
[ "${ALLOW_PROD:-0}" = "1" ] && exit 0

blocked() {
	{
		echo "BLOCKED (block-prod): $1"
		echo "Command: $cmd"
		echo "Production, pushes that could reach main and irreversible git are human-only."
		echo "Ask the human: they run it in their own terminal, or restart the session with ALLOW_PROD=1 exported."
	} >&2
	exit 2
}

matches() { printf '%s\n' "$cmd" | grep -qiE -e "$1"; }

# --- Production database and deployment ---
matches 'ALLOW_PROD'                                                                && blocked "the command tries to authorize itself (ALLOW_PROD)"
matches '(^|[;&|[:space:]])make[[:space:]]+up-prod([[:space:]]|$)'                 && blocked "make up-prod (production migration)"
matches 'DATABASE_URL_PROD'                                                         && blocked "references the production database"

# --- Project-specific: the control planes of your providers (hosting, database, storage, DNS…) ---
# Keep a pattern on the EXECUTION of a tool, not on a bare word: the word « render » in a commit message
# or a doc search must pass. Each line gets a blocked and an allowed case in block-prod_test.sh.
matches '(^|[;&|[:space:]])neonctl([[:space:]]|$)'                                  && blocked "Neon control plane"
printf '%s\n' "$cmd" | grep -qE '(^|[;&|])[[:space:]]*render[[:space:]]+(deploys|services|jobs|psql|ssh)([[:space:]]|$)' \
	&& blocked "Render CLI (production control plane)"
matches 'api\.render\.com'                                                          && blocked "Render API"
matches 'wrangler[[:space:]]+(r2|deploy|pages|secret)'                              && blocked "Cloudflare wrangler (production)"
matches '(^|[;&|[:space:]])flyctl[[:space:]]+(deploy|secrets|scale|machine)'        && blocked "Fly.io control plane"
matches '(^|[;&|[:space:]])kubectl[[:space:]]+(apply|delete|edit|patch|scale|rollout)' && blocked "kubectl write (cluster)"
matches '(^|[;&|[:space:]])terraform[[:space:]]+(apply|destroy|import)'             && blocked "terraform apply/destroy"

# --- The repository itself: releases, workflows, settings ---
matches '(^|[;&|[:space:]])gh[[:space:]]+(pr[[:space:]]+merge|release|workflow[[:space:]]+(run|enable|disable)|secret|variable|repo[[:space:]]+(edit|delete)|ruleset)' && blocked "gh command that changes the repository, a release or a workflow"
matches '(^|[;&|[:space:]])gh[[:space:]]+api[[:space:]][^;&|]*(-X|--method)[[:space:]]*(POST|PUT|PATCH|DELETE)' && blocked "gh api write call"

# --- Irreversible ---
matches 'migrate[[:space:]].*(force|drop)([[:space:]]|$)'                           && blocked "irreversible migrate (force/drop)"
matches 'git[[:space:]]+reset[[:space:]]+[^;&|]*--hard'                             && blocked "git reset --hard"
matches 'git[[:space:]]+clean[[:space:]]+[^;&|]*-[a-z]*[fd]'                        && blocked "git clean -fd"
# The pre-push hook lives in .githooks (core.hooksPath): pointing it elsewhere or unsetting it turns it off.
matches 'core\.hooksPath(=|[[:space:]]+)(/dev/null|""|'"''"'|[[:space:]]|$)'           && blocked "turns the git hooks off (the pre-push checks)"
matches '--unset(-all)?[[:space:]]+core\.hooksPath'                                  && blocked "turns the git hooks off (the pre-push checks)"

# check_push WORDS... — refuses a git push that names no branch (it would push the current one, maybe
# main), targets main or HEAD, deletes a remote ref, pushes every branch, pushes a tag, skips the
# pre-push checks or forces.
check_push() {
	local -a refs=()
	local skip_value=0 word ref dst
	for word in "$@"; do
		if [ "$skip_value" = 1 ]; then skip_value=0; continue; fi
		case "$word" in
			--all | --mirror | --branches) blocked "git push $word (pushes every branch, main included)" ;;
			--tags | --follow-tags) blocked "git push $word (a tag publishes a release)" ;;
			--delete | -d) blocked "git push --delete (deletes a remote branch)" ;;
			--force | -f | --force-with-lease* | --force-if-includes) blocked "force push" ;;
			--no-verify) blocked "git push --no-verify (skips the pre-push checks)" ;;
			-o | --push-option | --repo | --receive-pack | --exec) skip_value=1 ;;
			-*) ;;
			*) refs+=("$word") ;;
		esac
	done
	# refs[0] is the remote; a push needs at least one explicit refspec after it.
	[ "${#refs[@]}" -ge 2 ] || blocked "git push without an explicit branch (would push the current branch, maybe main)"
	for ref in "${refs[@]:1}"; do
		case "$ref" in +*) blocked "force push (+refspec)" ;; esac
		case "$ref" in :*) blocked "git push :branch (deletes a remote branch)" ;; esac
		dst="${ref#*:}"
		dst="${dst#refs/heads/}"
		case "$ref" in refs/tags/*) blocked "git push of a tag (a tag publishes a release)" ;; esac
		case "$dst" in
			main | HEAD | @ | *'*'*) blocked "git push to $dst (main, the current branch or a pattern)" ;;
			v[0-9]*) blocked "git push to $dst (a version tag publishes a release)" ;;
		esac
	done
}

# Scan every git invocation, including ones nested in `bash -c "..."`: quotes and separators become
# blanks or line breaks, then each `git [-C dir] push ...` is checked up to its segment end.
segments="$(printf '%s\n' "$cmd" | tr "\"'\`()" '     ' | tr ';&|' '\n\n\n')"
while IFS= read -r segment; do
	read -r -a words <<<"$segment"
	count="${#words[@]}"
	for ((i = 0; i < count; i++)); do
		case "${words[$i]}" in git | */git) ;; *) continue ;; esac
		j=$((i + 1))
		while [ "$j" -lt "$count" ]; do
			case "${words[$j]}" in
				-C | -c | --git-dir | --work-tree | --namespace) j=$((j + 2)) ;;
				-*) j=$((j + 1)) ;;
				*) break ;;
			esac
		done
		[ "$j" -lt "$count" ] && [ "${words[$j]}" = "push" ] && check_push "${words[@]:$((j + 1))}"
	done
done <<<"$segments"

exit 0
