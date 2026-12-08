# Rule — file header sommaire (.go)

Referenced by `AGENTS.md` / `CLAUDE.md`. Generate/update with the `sommaire` skill. Hardened after an
audit of a real ~460-file back-end: a guard that only counted rows had let 103 blocks drift — 425 wrong
line numbers, 13 names that matched nothing, 22 tables out of order.

> **A sommaire that lies is worse than no sommaire.** An agent trusts it to jump to a function and to
> know what the function does without reading it. A stale number sends it to the wrong place; a stale
> description makes it reason on code that no longer exists.

> The marker string `// SOMMAIRE (...)` and the table header are fixed literal sentinels, kept verbatim
> (French, not translated) so the `sommaire` skill and `scripts/sommaire.py` agree on them. Only the
> surrounding prose is in English.

## Principle

A `.go` file with **≥ 2 top-level declarations** (`func`/`type`) must have, right after `package xxx`,
a `// SOMMAIRE` comment block listing each declaration with a short description and its line number.
Goal: jump straight to the right passage, and know what it does, without re-reading the whole file.

Excluded files: `internal/database/*` (sqlc-generated), `_test.go`, files with a
`// Code generated ... DO NOT EDIT` header.

## Exact format

```go
package service

// SOMMAIRE (lire en premier, sauter directement au bon passage)
//
// | Élément        | Résumé                                                    | Ligne |
// |----------------|-----------------------------------------------------------|-------|
// | service        | The account service: its store, its mailer, its clock      | 14    |
// | New            | Builds the service; refuses an empty signing key           | 21    |
// | service.Cancel | Schedules the end of the subscription, without refunding   | 30    |
//
// Fin du sommaire.
// =====================================================================

import (
	...
)
```

- Exact start marker: `// SOMMAIRE (lire en premier, sauter directement au bon passage)`, on the first
  non-blank line after `package` (nothing between them, not even a comment).
- End marker: a `// ====...` line (free length, ≥ 3 `=`). The table opens on its header row
  (`Élément | Résumé | Ligne`) and its dashes row.
- **One row per top-level declaration**, nothing else: a `const` or `var` block has no row.
- **Élément** = the declaration's name. A method is `Type.Method`, named after the receiver's **type**,
  never its variable (`service.Cancel`, not `svc.Cancel` or `s.Cancel`); a generic receiver drops its
  parameters (`Store.Get` for `func (s *Store[K]) Get`). A `type ( … )` group is one declaration: its row
  names one of its types.
- **Ligne** = the line of the `func` / `type` keyword, in the final file (block included).
- **Rows follow the file's order.**
- **Résumé** = what the declaration does, read in its body — never a restatement of its name
  (« Implementation », « Constructor »): what it does, and the case a reader would get wrong (what it
  refuses, what it skips, what it writes besides what it returns). No `|` (it breaks the table).
  **Its length follows the declaration's size**, counted from the `func` / `type` line to its closing
  brace:

  | Declaration | At most | Typically |
  | --- | --- | --- |
  | up to 10 lines (about 60 % of a real back-end) | **80 characters** | one short sentence |
  | 11 to 30 lines | **160 characters** | a sentence and the case a reader would miss |
  | over 30 lines | **320 characters** | the steps, the refusals, what it writes |

  A limit is a ceiling, not a target: a small function that says it all in 40 characters stays at 40.

## Mandatory maintenance (non-negotiable)

On every creation, modification or deletion of a top-level declaration in a `.go` file, in the same
edit or right after it:

1. **Modified a declaration → re-read its description against the new code, and rewrite it if it is
   no longer exactly true.** « Exactly » means a reader who trusts the description and never opens the
   body is not misled: a new case refused, a new write, a changed return, a renamed field all make the
   old description false. This is not optional: the post-edit hook quotes the description of every
   declaration the edit touched, so it is in front of you.
2. Added a declaration → add its row, with a description written from its body.
3. Removed or renamed one → remove or rename its row.
4. Line numbers and order are bookkeeping: the post-edit hook fixes them in place after each edit (it
   then says so — re-read the file before the next Edit). By hand: `./scripts/sync-sommaire-lines.sh
   <file>`. Both match rows by name, refuse to guess, and never touch a description.
5. If the file drops below 2 declarations, remove the block; if a new file reaches 2, create it.

## Automatic guardrail

`scripts/sommaire.py` (entry points `check-sommaire.sh`, `sync-sommaire-lines.sh`), run by the
`PostToolUse` hook on every `.go` edit (`scripts/hook-go-postedit.sh` → `sommaire.py postedit` for
Claude Code, which first fixes the numbers and the order in place; `.codex/hooks/verify-go-build.sh` →
`sommaire.py postedit-patch` for Codex) and by `make lint`. It refuses (exit 2):

| Refused | Example message |
| --- | --- |
| block missing (≥ 2 declarations) or present with fewer than 2 | `SOMMAIRE manquant (4 déclarations)` |
| block not right after `package`, no end line, no header | `le bloc doit suivre directement la ligne \`package\`` |
| a row that is not three cells | `ligne mal formée, il faut trois cellules…` |
| a name that matches no declaration | `« svc.Cancel » ne nomme aucune déclaration du fichier` |
| a declaration with no row, or with two | `« Load » (ligne 26) n'a pas de ligne dans le sommaire` |
| a wrong line number | `« New » : le sommaire dit ligne 39, la déclaration est ligne 40` |
| rows out of file order | `« service » (ligne 169) est rangé après une déclaration plus bas` |
| an empty description, or one that repeats the name, or one over its size's limit | `« Load » : description de 81 caractères (au plus 80 pour une déclaration de 5 lignes)` |

After an edit that passes, the hook hands back the description of each declaration the edit changed
(not when the same edit also rewrote that row). Table test: `scripts/sommaire_test.sh` (in `make lint`).

The guard proves the block **points** at the right code. Whether a description is still **true** is
the agent's job — rule 1 above — and the reason the hook quotes it.
