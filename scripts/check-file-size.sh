#!/usr/bin/env bash
# check-file-size.sh
# Flags the .go files over MAX_LINES (default 300), generated code and _test.go excluded.
# A file too big = a sign it must be split (SRP).
#
# Usage: ./scripts/check-file-size.sh  (exit 1 when a file is over)

set -euo pipefail

# The Go module is the repository root.
cd "$(dirname "${BASH_SOURCE[0]}")/.."

MAX_LINES="${MAX_LINES:-300}"
status=0

while IFS= read -r -d '' file; do
	# Excluded: sqlc-generated code, files marked DO NOT EDIT.
	case "$file" in
		*/internal/database/*) continue ;;
	esac
	if head -n 3 "$file" | grep -q 'Code generated .* DO NOT EDIT'; then
		continue
	fi

	lines="$(wc -l < "$file" | tr -d ' ')"
	if (( lines > MAX_LINES )); then
		echo "TOO BIG (${lines} > ${MAX_LINES}): ${file} → split it"
		status=1
	fi
done < <(find . \( -path ./.git -o -path ./vendor -o -path '*/node_modules' -o -path ./.claude \) -prune \
	-o -type f -name '*.go' ! -name '*_test.go' -print0)

if [[ $status -eq 0 ]]; then
	echo "check-file-size: OK (limit ${MAX_LINES})"
fi
exit $status
