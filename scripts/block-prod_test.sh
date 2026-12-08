#!/usr/bin/env bash
# block-prod_test.sh — table test of scripts/block-prod.sh: each command must be blocked (2) or allowed (0).
# Run: ./scripts/block-prod_test.sh  (also part of `make lint`).

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOOK="$ROOT/scripts/block-prod.sh"

cases=(
	# expected|command
	# Production database: authorization never comes from the command.
	"2|ALLOW_PROD=1 make up-prod"
	"2|export ALLOW_PROD=1; make up-prod"
	"2|make up-prod"
	"2|migrate -database \"\$DATABASE_URL_PROD\" up"
	"0|make up-dev"
	"0|make down-dev"
	# Provider control planes: the execution is blocked, the word in a message or a search is not.
	"2|neonctl branches list"
	"2|render deploys create srv-123"
	"2|go build ./... && render services list"
	"2|curl -X POST https://api.render.com/v1/services"
	"2|wrangler r2 object put bucket/x --file x"
	"2|wrangler deploy"
	"2|flyctl deploy"
	"2|kubectl apply -f deploy.yaml"
	"2|terraform apply -auto-approve"
	"0|git commit -m \"docs: manual Render deploys and the git flow\""
	"0|rg -n \"render services\" docs"
	"0|kubectl get pods"
	"0|terraform plan"
	# Pushes: always an explicit branch, never main, a tag, a deletion, a force or skipped checks.
	"2|git push"
	"2|git push origin"
	"2|git push -u origin"
	"2|git push origin HEAD"
	"2|git push origin main"
	"2|git push origin feat/x:main"
	"2|git push origin HEAD:refs/heads/main"
	"2|git push origin --delete feat/x"
	"2|git push origin :feat/x"
	"2|git push --all origin"
	"2|git push --mirror origin"
	"2|git push --force origin feat/x"
	"2|git push --force-with-lease origin feat/x"
	"2|git push origin +feat/x"
	"2|git -C sub push"
	"2|go build ./... && git push"
	"2|bash -c \"git push origin main\""
	"2|git push --no-verify origin feat/x"
	"2|git push -u origin feat/x --no-verify"
	"2|git push --tags origin"
	"2|git push --follow-tags origin main"
	"2|git push origin v1.1.0"
	"2|git push origin refs/tags/v1.1.0"
	"0|git push origin feat/x"
	"0|git push -u origin fix/auth-refresh"
	"0|git push origin main:backup/main-local"
	# The pre-push hook stays on.
	"2|git -c core.hooksPath=/dev/null push origin feat/x"
	"2|git config core.hooksPath /dev/null"
	"2|git config --unset core.hooksPath"
	"0|git config core.hooksPath .githooks"
	# Irreversible.
	"2|git reset --hard HEAD~1"
	"2|git clean -fd"
	"2|migrate -path sql/migrations -database x force 3"
	"0|git reset --mixed HEAD~1"
	# The repository: releases, workflows, settings are the human's.
	"2|gh pr merge 12 --merge"
	"2|gh release create v1.1.0 --notes-file notes.md"
	"2|gh workflow run CI"
	"2|gh secret set STRIPE_SECRET_KEY"
	"2|gh repo edit --visibility private"
	"2|gh api -X PUT repos/you/project/branches/main/protection"
	"2|gh api --method PATCH repos/you/project"
	"0|gh run list --workflow CI --limit 5"
	"0|gh pr create --fill --base main"
	"0|gh pr view 12"
	"0|git tag -a v1.1.0 -m 'v1.1.0'"
	# Everyday work passes.
	"0|git merge --no-ff feat/x"
	"0|go test ./..."
	"0|git commit -m \"feat: render the list\""
	"0|git status --short"
)

failures=0
for entry in "${cases[@]}"; do
	expected="${entry%%|*}"
	command="${entry#*|}"
	payload="$(jq -n --arg c "$command" '{tool_input: {command: $c}}')"
	env -u ALLOW_PROD bash "$HOOK" <<<"$payload" >/dev/null 2>&1
	got=$?
	if [ "$got" != "$expected" ]; then
		echo "FAIL: expected $expected, got $got: $command"
		failures=$((failures + 1))
	fi
done

if [ "$failures" -gt 0 ]; then
	echo "block-prod: $failures case(s) failed"
	exit 1
fi
echo "block-prod: ${#cases[@]} cases OK"
