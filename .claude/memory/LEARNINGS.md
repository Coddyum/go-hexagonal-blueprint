# LEARNINGS register — <PROJECT_NAME>

What the project learned while moving forward. Reusable patterns, avoided traps.

**Trigger question**: what changes the way we work as soon as the next session?
**Validity test**: if the learning changes nothing next session, it is an observation, not a
learning — no entry.

The entries below came from the project this blueprint was first used on. They hold for any project on
this stack; keep them, and add yours after them.

## Index

| ID | Discovery | Impact |
| --- | --- | --- |
| LRN-001 | A CTE is not visible inside an `ON CONFLICT DO UPDATE` subquery | Batch upserts needing per-row inputs: `UPDATE … FROM recordset`, then `INSERT … DO NOTHING` |
| LRN-002 | sqlc pulls dependencies into generated code: a nullable jsonb `sqlc.narg` imports `sqlc-dev/pqtype`, an `integer[]` param imports `lib/pq` | Keep jsonb params non-null; pass id lists as jsonb; check the generated imports after every `make sqlc` |
| LRN-003 | `block-prod` reads the whole text of a command, heredocs and commit messages included | Never quote a production command in a commit message: `git commit -F <file>` |
| LRN-004 | golang-migrate applies only versions above the one in the database: a dev database that ran another branch's migration skips yours | Number above every branch; check with `git log --all -- 'sql/migrations/00NN*'` |
| LRN-005 | Two overlapping route patterns compile, pass every unit test, then Go's `ServeMux` panics at startup | Every module mounted in `main.go` is also mounted by `cmd/api/routes_test.go` |
| LRN-006 | The `.env` guard reads the text of a Bash command: code that reads a variable named `…SESSION…`, `…KEY…` passes for reading a secret | Edit such files with the Edit/Write tools; never split the name |
| LRN-007 | A hook added to `.claude/settings.json` applies from the next call of the running session: a fail-closed guard broken by a half-applied edit locks the session | A fail-closed guard lets its own code be repaired; edit it in one Write per file, tested in a copy first |

## Entries

## LRN-001 : CTEs and ON CONFLICT DO UPDATE

**Discovery**: `WITH w AS (…) INSERT … ON CONFLICT … DO UPDATE SET x = (SELECT … FROM w …)` fails with
"column w.… does not exist": the conflict action does not resolve the statement's CTE.
**Impact**: for a batch upsert whose update needs extra per-row inputs, run
`UPDATE … FROM jsonb_to_recordset(...)` then `INSERT … ON CONFLICT DO NOTHING`, in one transaction.

## LRN-002 : sqlc and nullable jsonb, sqlc and array params

**Discovery**: with the `database/sql` driver, `COALESCE(sqlc.narg('x'), col)` on a jsonb column
generates `pqtype.NullRawMessage` and imports `github.com/sqlc-dev/pqtype`. Comparisons like
`sqlc.arg('a') >= sqlc.arg('b')` generate `interface{}` params unless cast (`::integer`).
`id = ANY(sqlc.arg('ids')::integer[])` makes sqlc call `pq.Array` and import `github.com/lib/pq` — an
external dependency for one query. Pass the list as jsonb instead:
`id IN (SELECT x.id FROM jsonb_to_recordset(sqlc.arg('ids')::jsonb) AS x(id integer))`, the store
building the `[]byte` with `json.Marshal`.
**Impact**: grep `interface{}` and new imports in `internal/database` after every `make sqlc`
(`git diff internal/database/` shows them in seconds).

## LRN-003 : block-prod matches the text, not the intent

**Discovery**: `scripts/block-prod.sh` rejects any Bash command containing `DATABASE_URL_PROD`, including
`docker run -e DATABASE_URL_PROD=fake`, and reads heredocs and commit messages too.
**Impact**: test production fail-closed paths without that variable; never work around the hook. A
pattern on a bare file name also blocks `wc`, `git add` and the edit of the hook itself: match the
execution (`python … publish.py`). A commit message that quotes a production command goes through
`git commit -F <file>` (a PR body: `--body-file`).

## LRN-004 : the dev database carries the other branches' migrations

**Discovery**: `make up-dev` applied two of three new migrations numbered from 0045: the dev database
was already at version 45, from another branch's `0045_…`. golang-migrate records one number and applies
only versions strictly above it; the skipped table is missing in silence until the first call that
reads it. On a branch without that file, `make up-dev` then refuses everything (« no migration found
for version 45 »).
**Impact**: before writing a migration, `git log --all --oneline -- 'sql/migrations/00NN*'` and number
above. To migrate a dev database ahead of another branch: copy that version's two files in for the
command (`git show origin/<branch>:sql/migrations/<file>`), run `make up-dev`, delete them uncommitted.

## LRN-005 : overlapping routes compile, then the API refuses to start

**Discovery**: `POST /api/v1/teams/invitations/{handle}` and `POST /api/v1/teams/{handle}/stop` both
match `/api/v1/teams/invitations/stop`, neither more specific than the other. Build, vet and the service
tests pass; Go's `ServeMux` panics at startup (« neither is more specific than the other »).
**Impact**: a test (`cmd/api/routes_test.go`) mounts every module exactly as `main.go` does; a new module
joins it the day it joins `main.go`. Put a fixed segment before a parameter (`/teams/members/{handle}/stop`).

## LRN-006 : the .env guard reads the code of a Bash command

**Discovery**: a `python3 - <<'EOF'` rewriting a script was refused because it copied a line reading an
environment variable named `…_SESSION_STATE_DIR`. `block-env.py` reads the command text: a variable whose
name holds a secret segment (`SESSION`, `KEY`, `TOKEN`, `PASSWORD`… — `SECRET_SEGMENTS` in
`scripts/envguard/secretfiles.py`) passes for a secret.
**Impact**: modify a file that reads the environment with the Edit or Write tool. Never split the name
to slip past the guard.

## LRN-007 : a hook in .claude/settings.json applies at once

**Discovery**: `block-env.py` (matcher `*`, fails closed) locked a session: its code, changed in four
Edits, was broken after the first; it refused the next three, then every call, Bash included, and a
human had to repair it by hand.
**Impact**: a fail-closed guard on `*` lets its own code be repaired (`REPAIR_TOOLS` in `block-env.py`);
that code changes in one Write per file, tested first in a copy (scratchpad).

<!-- Format:

## LRN-XXX : [Short title]

**Date**: YYYY-MM-DD
**Discovery**: [...]
**Impact**: [what to do differently from now on]
**Source**: [linked file]
-->
