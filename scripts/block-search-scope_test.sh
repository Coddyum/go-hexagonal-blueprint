#!/usr/bin/env bash
# block-search-scope_test.sh — table test of scripts/block-search-scope.py: each call must be blocked
# (2) or allowed (0). Run: ./scripts/block-search-scope_test.sh  (also part of `make lint`).

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HOOK="$ROOT/scripts/block-search-scope.py"

bash_cases=(
	# expected|command   (run from the project root)
	"2|rg foo /"
	"2|rg foo ~"
	"2|rg foo ~/"
	"2|rg foo \$HOME"
	"2|rg foo /Users"
	"2|rg foo /Users/someone"
	"2|rg --files ~"
	"2|rg -n --glob '*.md' motif /Volumes"
	"2|cd / && rg foo"
	"2|cd ~ && rg -l foo"
	"2|find / -name x"
	"2|find ~ -name '*.yaml'"
	"2|find /Users -name x 2>/dev/null"
	"2|grep -r foo /"
	"2|grep -rn foo ~"
	"2|grep -R foo /Volumes"
	"2|fd config ~"
	"2|locate pnpm"
	"2|mdfind pnpm"
	"2|bash -c 'rg foo /'"
	"2|ls && rg foo / | head"
	"2|find . -name '*.ts'"
	"2|find app -name '*.tsx'"
	"2|grep -rn foo frontend"
	"2|rg --no-ignore foo app"
	"0|rg foo"
	"0|rg foo src/"
	"0|rg -n \"/auth/refresh\" shared"
	"0|rg '/Users' docs"
	"0|rg -e /Users docs"
	"0|rg foo \"\$CLAUDE_PROJECT_DIR\""
	"0|find frontend/src -name '*.tsx'"
	"0|find . -path ./node_modules -prune -o -name '*.go' -print"
	"0|find app -path '*/node_modules' -prune -o -type f -print"
	"0|grep -rn --exclude-dir=node_modules foo frontend"
	"0|grep -n foo ~/.claude/settings.json"
	"0|grep foo /etc/hosts"
	"0|rg foo ~/.claude/settings.json"
	"0|rg foo /tmp"
	"0|command -v rg"
	"0|which rg"
	"0|git grep -n foo"
	"0|ls ~"
	"0|cat <<'EOF'
rg foo / — l'app ne cherche jamais là
EOF"
	"0|mdfind -onlyin web foo"
)

tool_cases=(
	# expected|tool|json input
	"2|shell|{\"command\":[\"bash\",\"-lc\",\"rg foo ~\"]}"
	"2|local_shell|{\"command\":\"find / -name x\"}"
	"0|shell|{\"command\":[\"bash\",\"-lc\",\"rg foo internal\"]}"
	"2|Grep|{\"pattern\":\"foo\",\"path\":\"/\"}"
	"2|Grep|{\"pattern\":\"foo\",\"path\":\"/Users\"}"
	"2|Grep|{\"pattern\":\"foo\",\"path\":\"~\"}"
	"2|Glob|{\"pattern\":\"/**/*.ts\"}"
	"2|Glob|{\"pattern\":\"~/**/config.yaml\"}"
	"2|Glob|{\"pattern\":\"*.ts\",\"path\":\"/Users\"}"
	"0|Grep|{\"pattern\":\"foo\"}"
	"0|Grep|{\"pattern\":\"foo\",\"path\":\"frontend/src\"}"
	"0|Grep|{\"pattern\":\"foo\",\"path\":\"$ROOT/web\"}"
	"0|Glob|{\"pattern\":\"**/*.ts\"}"
	"0|Glob|{\"pattern\":\"$ROOT/frontend/**/*.tsx\"}"
)

# Some cases depend on what exists on disk: the hook blocks a walk only over a folder that really holds
# node_modules, and lets through a single file only if it exists. The CI's Go job has no node_modules
# and no ~/.claude/settings.json, so the test creates what is missing and removes it afterwards.
created=()
ensure_dir() {
	[ -d "$1" ] && return
	local parent
	parent="$(dirname "$1")"
	# A fixture folder (frontend/, app/) that does not exist is created for the test and removed after it.
	if [ ! -d "$parent" ]; then
		mkdir -p "$1" && created+=("$1" "$parent")
	else
		mkdir -p "$1" && created+=("$1")
	fi
}
ensure_file() {
	[ -f "$1" ] && return
	mkdir -p "$(dirname "$1")" && : >"$1" && created+=("$1")
}
cleanup() {
	for path in ${created[@]+"${created[@]}"}; do
		if [ -d "$path" ]; then rmdir "$path"; else rm -f "$path"; fi
	done
}
trap cleanup EXIT
for dir in "$ROOT/node_modules" "$ROOT/app/node_modules" "$ROOT/frontend/node_modules"; do
	ensure_dir "$dir"
done
ensure_file "$HOME/.claude/settings.json"

failures=0
run() {
	CLAUDE_PROJECT_DIR="$ROOT" python3 "$HOOK" <<<"$1" >/dev/null 2>&1
}

for entry in "${bash_cases[@]}"; do
	expected="${entry%%|*}"
	command="${entry#*|}"
	payload="$(jq -n --arg c "$command" --arg d "$ROOT" '{tool_name: "Bash", cwd: $d, tool_input: {command: $c}}')"
	run "$payload"
	got=$?
	if [ "$got" != "$expected" ]; then
		echo "FAIL: expected $expected, got $got: $command"
		failures=$((failures + 1))
	fi
done

for entry in "${tool_cases[@]}"; do
	expected="${entry%%|*}"
	rest="${entry#*|}"
	tool="${rest%%|*}"
	input="${rest#*|}"
	payload="$(jq -n --arg t "$tool" --arg d "$ROOT" --argjson i "$input" '{tool_name: $t, cwd: $d, tool_input: $i}')"
	run "$payload"
	got=$?
	if [ "$got" != "$expected" ]; then
		echo "FAIL: expected $expected, got $got: $tool $input"
		failures=$((failures + 1))
	fi
done

total=$((${#bash_cases[@]} + ${#tool_cases[@]}))
if [ "$failures" -gt 0 ]; then
	echo "block-search-scope: $failures case(s) failed"
	exit 1
fi
echo "block-search-scope: $total cases OK"
