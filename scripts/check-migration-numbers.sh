#!/usr/bin/env bash
# check-migration-numbers.sh
# Refuses two migrations that carry the same number. A release branch and a fix on main can each create
# a 0052 under a different name: git merges them without any conflict, and golang-migrate then refuses
# to start (« duplicate migration file »). The one that arrives last renumbers itself
# (.claude/rules/release-flow.md).
#
# Usage: ./scripts/check-migration-numbers.sh  (exit 1 when a number is taken twice)

set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
[[ -d sql/migrations ]] || { echo "check-migration-numbers: no sql/migrations yet"; exit 0; }
cd sql/migrations

status=0

# One number = one name, shared by its .up.sql and its .down.sql.
while read -r number; do
	[[ -n "$number" ]] || continue
	echo "DUPLICATE MIGRATION (${number}): $(ls "${number}"_*.up.sql | tr '\n' ' ')→ renumber the one that arrived last"
	status=1
done < <(ls ./*.up.sql 2>/dev/null | sed -E 's#^\./([0-9]+)_.*#\1#' | sort | uniq -d)

exit "$status"
