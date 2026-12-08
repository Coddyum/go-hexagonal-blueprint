#!/usr/bin/env bash
# sommaire_test.sh — table test of scripts/sommaire.py on throwaway Go files: what `check` refuses, what
# `sync` rewrites or leaves alone, and what the post-edit hook (`postedit`) fixes, refuses
# and hands back.
# Run: ./scripts/sommaire_test.sh  (also part of `make lint`).

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TOOL="$ROOT/scripts/sommaire.py"
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
export PYTHONDONTWRITEBYTECODE=1

pass=0
failures=0

fail() {
	echo "FAIL: $1"
	failures=$((failures + 1))
}

# expect_check <case> <file> <exit> [text the output must hold]
expect_check() {
	local out code
	out="$(python3 "$TOOL" check "$2" 2>&1)"
	code=$?
	if [[ $code -ne $3 ]]; then
		fail "$1: exit $code, attendu $3 — $out"
	elif [[ -n "${4:-}" && "$out" != *"$4"* ]]; then
		fail "$1: « $4 » absent de — $out"
	else
		pass=$((pass + 1))
	fi
}

# A right file: a generic receiver, a one-line method, a `type (` group, a signature on several lines.
cat >"$WORK/good.go" <<'EOF'
package demo

// SOMMAIRE (lire en premier, sauter directement au bon passage)
//
// | Élément   | Résumé                                  | Ligne |
// |-----------|-----------------------------------------|-------|
// | Store     | Garde les mots en mémoire, par clé      | 15    |
// | Store.Get | Rend le mot d'une clé, vide s'il manque | 19    |
// | Pair      | Deux mots qui vont ensemble, et un rang | 22    |
// | Load      | Lit une liste de mots dans un fichier   | 27    |
//
// Fin du sommaire.
// =====================================================================

type Store[K comparable] struct {
	words map[K]string
}

func (s *Store[K]) Get(key K) string { return s.words[key] }

// Pair and Rank travel together.
type (
	Pair struct{ A, B string }
	Rank int
)

func Load(
	path string,
) []string {
	return []string{path}
}
EOF

variant() { # variant <name> <sed expression> — a copy of good.go with one change
	sed "$2" "$WORK/good.go" >"$WORK/$1.go"
}

expect_check "fichier juste" "$WORK/good.go" 0 "check-sommaire: OK"

variant wrong-line 's/| Store.Get | Rend le mot d.une clé, vide s.il manque | 19 /| Store.Get | Rend le mot d'"'"'une clé, vide s'"'"'il manque | 18 /'
expect_check "numéro faux" "$WORK/wrong-line.go" 2 "le sommaire dit ligne 18, la déclaration est ligne 19"

variant receiver-var 's/| Store.Get |/| s.Get     |/'
expect_check "méthode nommée par la variable du récepteur" "$WORK/receiver-var.go" 2 "« s.Get » ne nomme aucune déclaration"

variant no-row '/| Load      |/d'
expect_check "déclaration sans ligne" "$WORK/no-row.go" 2 "« Load » (ligne 26) n'a pas de ligne"

variant twice 's/| Pair      |/| Rank      |/; s/| Load      | Lit une liste de mots dans un fichier   | 27/| Pair      | Lit une liste de mots dans un fichier   | 22/'
expect_check "déclaration décrite deux fois" "$WORK/twice.go" 2 "a deux lignes"

python3 - "$WORK/good.go" "$WORK/order.go" <<'PY'
import sys
lines = open(sys.argv[1]).read().split("\n")
lines[6], lines[7] = lines[7], lines[6]
open(sys.argv[2], "w").write("\n".join(lines))
PY
expect_check "ordre du tableau différent du fichier" "$WORK/order.go" 2 "l'ordre du tableau suit le fichier"

chars() { printf 'a%.0s' $(seq 1 "$1"); }

# The limit follows the declaration's size: 80 characters up to 10 lines, 160 up to 30, 320 above.
variant too-long "s/Lit une liste de mots dans un fichier  /$(chars 81)/"
expect_check "petite déclaration, 81 caractères" "$WORK/too-long.go" 2 "description de 81 caractères (au plus 80 pour une déclaration de 5 lignes)"

variant at-limit "s/Lit une liste de mots dans un fichier  /$(chars 80)/"
expect_check "petite déclaration, 80 caractères" "$WORK/at-limit.go" 0

# sized.go: Medium spans 11 lines, Large 31 — the first size of each larger limit.
sized() { # sized <name> <Medium's description> <Large's description>
	python3 - "$WORK/$1.go" "$2" "$3" <<'PY'
import sys
path, medium, large = sys.argv[1:]
body = lambda n: "\n".join(["\tx := 0"] * (n - 3) + ["\treturn x"])
width = max(len(medium), len(large), 6)
row = lambda name, desc, line: f"// | {name:<7} | {desc:<{width}} | {line:<5} |"
lines = [
    "package demo", "",
    "// SOMMAIRE (lire en premier, sauter directement au bon passage)", "//",
    row("Élément", "Résumé", "Ligne"), "// |---------|" + "-" * (width + 2) + "|-------|",
    row("Medium", medium, "13"), row("Large", large, "25"),
    "//", "// Fin du sommaire.", "// =====================================================================", "",
    "func Medium() int {", body(11), "}", "",
    "func Large() int {", body(31), "}",
]
open(path, "w").write("\n".join(lines) + "\n")
PY
}
sized sized-ok "$(chars 160)" "$(chars 320)"
expect_check "moyenne à 160, grosse à 320" "$WORK/sized-ok.go" 0
sized sized-medium "$(chars 161)" "Grosse"
expect_check "moyenne déclaration, 161 caractères" "$WORK/sized-medium.go" 2 "description de 161 caractères (au plus 160 pour une déclaration de 11 lignes)"
sized sized-large "Moyenne" "$(chars 321)"
expect_check "grosse déclaration, 321 caractères" "$WORK/sized-large.go" 2 "description de 321 caractères (au plus 320 pour une déclaration de 31 lignes)"

variant empty-desc 's/Lit une liste de mots dans un fichier  /                                     /'
expect_check "description vide" "$WORK/empty-desc.go" 2 "« Load » : description vide"

variant name-as-desc 's/Lit une liste de mots dans un fichier  /Load/'
expect_check "description qui répète le nom" "$WORK/name-as-desc.go" 2 "« Load » : description vide"

variant two-cells 's/| Load      | Lit une liste de mots dans un fichier   | 27    |/| Load | 27 |/'
expect_check "ligne à deux cellules" "$WORK/two-cells.go" 2 "ligne mal formée"

variant no-end '/^\/\/ =====/d'
expect_check "fin du bloc absente" "$WORK/no-end.go" 2 "fin du bloc introuvable"

variant no-header '/| Élément/d'
expect_check "en-tête du tableau absent" "$WORK/no-header.go" 2 "commencer par son en-tête"

variant after-comment '2s/^$/\/\/ Un commentaire avant le bloc./'
expect_check "bloc après un commentaire" "$WORK/after-comment.go" 2 "suivre directement la ligne \`package\`"

sed '3,14d' "$WORK/good.go" >"$WORK/missing.go"
expect_check "bloc absent avec quatre déclarations" "$WORK/missing.go" 2 "SOMMAIRE manquant (4 déclarations)"

cat >"$WORK/single.go" <<'EOF'
package demo

// SOMMAIRE (lire en premier, sauter directement au bon passage)
//
// | Élément | Résumé              | Ligne |
// |---------|---------------------|-------|
// | Only    | La seule fonction   | 11    |
//
// Fin du sommaire.
// =====================================================================

func Only() {}
EOF
expect_check "bloc pour une seule déclaration" "$WORK/single.go" 2 "SOMMAIRE en trop"

mkdir -p "$WORK/internal/database"
cp "$WORK/wrong-line.go" "$WORK/internal/database/queries.go"
expect_check "code sqlc exclu" "$WORK/internal/database/queries.go" 0
cp "$WORK/wrong-line.go" "$WORK/wrong_test.go"
expect_check "fichier de test exclu" "$WORK/wrong_test.go" 0
{ echo "// Code generated by hand. DO NOT EDIT."; cat "$WORK/wrong-line.go"; } >"$WORK/generated.go"
expect_check "fichier généré exclu" "$WORK/generated.go" 0

# --- sync ---

# A row that describes a const block names no declaration. Before, every number below it
# shifted by one; now the file is left exactly as it was.
cat >"$WORK/placement.go" <<'EOF'
package demo

// SOMMAIRE (lire en premier, sauter directement au bon passage)
//
// | Élément  | Résumé                        | Ligne |
// |----------|-------------------------------|-------|
// | Domain*  | Les six domaines mesurés      | 30    |
// | Measures | Mesures brutes d'un bilan     | 99    |
// | Scores   | Une note de 0 à 1 par domaine | 99    |
//
// Fin du sommaire.
// =====================================================================

const (
	DomainA = "a"
	DomainB = "b"
)

type Measures struct{}

func Scores(m Measures) map[string]float64 { return nil }
EOF
cp "$WORK/placement.go" "$WORK/placement.before"
out="$(python3 "$TOOL" sync "$WORK/placement.go" 2>&1)"
code=$?
if [[ $code -ne 1 || "$out" != *"sans déclaration : Domain*"* ]]; then
	fail "sync const block : exit $code — $out"
elif ! cmp -s "$WORK/placement.go" "$WORK/placement.before"; then
	fail "sync const block : le fichier a été modifié"
else
	pass=$((pass + 1))
fi

# Wrong numbers and wrong order: both fixed, and the file passes the check afterwards.
python3 - "$WORK/order.go" "$WORK/resync.go" <<'PY'
import sys
text = open(sys.argv[1]).read().replace("| 15    |", "| 3     |").replace("| 27    |", "| 270   |")
open(sys.argv[2], "w").write(text)
PY
python3 "$TOOL" sync "$WORK/resync.go" >/dev/null 2>&1
expect_check "sync répare numéros et ordre" "$WORK/resync.go" 0
if grep -q '^// | Store.Get *| .* | 19 *|$' "$WORK/resync.go" && grep -q '^// | Load *| .* | 27 *|$' "$WORK/resync.go" &&
	[[ "$(grep -n '| Store  ' "$WORK/resync.go" | cut -d: -f1)" == 7 ]]; then
	pass=$((pass + 1))
else
	fail "sync : numéros ou ordre inattendus — $(sed -n 5,10p "$WORK/resync.go")"
fi

# A right block with a loose alignment is not rewritten: a pass over the whole repository only
# changes what is wrong.
sed 's/| Store     | Garde/| Store | Garde/' "$WORK/good.go" >"$WORK/loose.go"
cp "$WORK/loose.go" "$WORK/loose.before"
python3 "$TOOL" sync "$WORK/loose.go" >/dev/null 2>&1
if cmp -s "$WORK/loose.go" "$WORK/loose.before"; then pass=$((pass + 1)); else fail "sync a réaligné un bloc juste"; fi

# --- postedit (the PostToolUse hook) ---

# expect_postedit <case> <payload> <exit> <text stdout+stderr must hold, or empty for silence> [--stderr]
expect_postedit() {
	local out code
	out="$(printf '%s' "$2" | python3 "$TOOL" postedit ${5:-} 2>&1)"
	code=$?
	if [[ $code -ne $3 ]]; then
		fail "$1: exit $code, attendu $3 — $out"
	elif [[ -z "$4" && -n "$out" ]]; then
		fail "$1: sortie inattendue — $out"
	elif [[ -n "$4" && "$out" != *"$4"* ]]; then
		fail "$1: « $4 » absent de — $out"
	else
		pass=$((pass + 1))
	fi
}

G="$WORK/good.go"
patch_body="$(jq -n --arg f "$G" '{tool_name: "Edit", tool_input: {file_path: $f, old_string: "x", new_string: "y"},
	tool_response: {structuredPatch: [{oldStart: 30, oldLines: 1, newStart: 30, newLines: 1, lines: ["-\treturn nil", "+\treturn []string{path}"]}]}}')"
expect_postedit "corps modifié (structuredPatch)" "$patch_body" 0 "« Load » (ligne 27, au plus 80 caractères) : « Lit une liste de mots dans un fichier »"

json_out="$(printf '%s' "$patch_body" | python3 "$TOOL" postedit 2>/dev/null)"
if printf '%s' "$json_out" | jq -e '.hookSpecificOutput.hookEventName == "PostToolUse" and (.hookSpecificOutput.additionalContext | contains("« Load »"))' >/dev/null; then
	pass=$((pass + 1))
else
	fail "postedit : JSON inattendu sur stdout — $json_out"
fi

stderr_only="$(printf '%s' "$patch_body" | python3 "$TOOL" postedit --stderr 2>/dev/null)"
if [[ -z "$stderr_only" ]]; then pass=$((pass + 1)); else fail "postedit --stderr : stdout non vide — $stderr_only"; fi
expect_postedit "rappel sur stderr après un échec plus haut" "$patch_body" 0 "« Load »" --stderr

by_string="$(jq -n --arg f "$G" '{tool_name: "Edit", tool_input: {file_path: $f, old_string: "x", new_string: "words map[K]string"}}')"
expect_postedit "corps modifié (new_string)" "$by_string" 0 "« Store » (ligne 15, au plus 80 caractères)"

group="$(jq -n --arg f "$G" '{tool_name: "Edit", tool_input: {file_path: $f, old_string: "x", new_string: "Rank int"}}')"
expect_postedit "membre d'un groupe de types" "$group" 0 "« Pair » (ligne 22, au plus 80 caractères)"

with_row="$(jq -n --arg f "$G" '{tool_name: "Edit", tool_input: {file_path: $f},
	tool_response: {structuredPatch: [
		{oldStart: 10, oldLines: 1, newStart: 10, newLines: 1, lines: ["-// | Load | ancien | 27 |", "+// | Load      | Lit une liste de mots dans un fichier   | 27    |"]},
		{oldStart: 30, oldLines: 1, newStart: 30, newLines: 1, lines: ["-\treturn nil", "+\treturn []string{path}"]}]}}')"
expect_postedit "description réécrite dans la même édition" "$with_row" 0 ""

comment_only="$(jq -n --arg f "$G" '{tool_name: "Edit", tool_input: {file_path: $f, old_string: "x", new_string: "// Pair and Rank travel together."}}')"
expect_postedit "commentaire hors déclaration" "$comment_only" 0 ""

created="$(jq -n --arg f "$G" '{tool_name: "Write", tool_input: {file_path: $f, content: "…"}, tool_response: {type: "create"}}')"
expect_postedit "fichier créé, bloc juste" "$created" 0 ""

expect_postedit "fichier non Go" '{"tool_name": "Edit", "tool_input": {"file_path": "/tmp/x.ts", "new_string": "y"}}' 0 ""
expect_postedit "payload illisible" 'pas du json' 0 ""

# An edit that adds a line shifts every declaration below it: the numbers are fixed in place, the
# agent is told to re-read the file, and the check then passes.
sed '17a\
' "$G" >"$WORK/shifted.go"
shifted="$(jq -n --arg f "$WORK/shifted.go" '{tool_name: "Edit", tool_input: {file_path: $f, old_string: "x", new_string: "y"},
	tool_response: {structuredPatch: [{oldStart: 18, oldLines: 0, newStart: 18, newLines: 1, lines: ["+"]}]}}')"
expect_postedit "lignes décalées recalées d'office" "$shifted" 0 "recalés d'office"
expect_check "fichier décalé juste après le hook" "$WORK/shifted.go" 0

# What needs judgement blocks: a row naming nothing is not guessed, the file stays as it was.
cp "$WORK/receiver-var.go" "$WORK/receiver-var.before"
receiver="$(jq -n --arg f "$WORK/receiver-var.go" '{tool_name: "Edit", tool_input: {file_path: $f, old_string: "x", new_string: "y"}}')"
expect_postedit "nom faux bloque" "$receiver" 2 "« s.Get » ne nomme aucune déclaration"
if cmp -s "$WORK/receiver-var.go" "$WORK/receiver-var.before"; then pass=$((pass + 1)); else fail "postedit a réécrit un fichier au nom faux"; fi

# --- postedit-patch (Codex: the payload is an apply_patch, paths relative to its cwd) ---

expect_patch() {
	local out code payload
	payload="$(jq -n --arg cwd "$WORK" --arg patch "$2" '{tool_name: "apply_patch", cwd: $cwd, tool_input: {command: $patch}}')"
	out="$(printf '%s' "$payload" | python3 "$TOOL" postedit-patch 2>&1)"
	code=$?
	if [[ $code -ne $3 ]]; then
		fail "$1: exit $code, attendu $3 — $out"
	elif [[ -z "$4" && -n "$out" ]]; then
		fail "$1: sortie inattendue — $out"
	elif [[ -n "$4" && "$out" != *"$4"* ]]; then
		fail "$1: « $4 » absent de — $out"
	else
		pass=$((pass + 1))
	fi
}

expect_patch "patch Codex : description citée" $'*** Begin Patch\n*** Update File: good.go\n@@\n+words map[K]string\n*** End Patch' 0 "« Store » (ligne 15, au plus 80 caractères)"
expect_patch "patch Codex : nom faux bloque" $'*** Begin Patch\n*** Update File: receiver-var.go\n@@\n+x\n*** End Patch' 2 "« s.Get » ne nomme aucune déclaration"
expect_patch "patch Codex : fichier ajouté, rien à citer" $'*** Begin Patch\n*** Add File: good.go\n+package x\n*** End Patch' 0 ""
expect_patch "patch Codex : fichier non Go ignoré" $'*** Begin Patch\n*** Update File: notes.ts\n@@\n+x\n*** End Patch' 0 ""

if [[ $failures -gt 0 ]]; then
	echo "sommaire: $failures échec(s), $pass OK"
	exit 1
fi
echo "sommaire: $pass cases OK"
