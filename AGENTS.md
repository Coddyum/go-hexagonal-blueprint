# AGENTS.md — <PROJECT_NAME>

Instruction authority for any coding agent in this repo (Codex, openCode, Gemini CLI, …). Claude Code
reads `CLAUDE.md`, which points to the same rules — there is no second doctrine. The detailed rules live
in `.claude/rules/`, shared across all agents.

Language: this repo's doctrine is written in **English**. The one exception is **reports** (see below),
written in French.

## Mandatory session start

Before any task:

1. **Tracker first.** Project state and decisions live in the tracker named in **Project** below, not in
   this repository. List the notes of the area the task touches; pick up an existing note instead of
   opening a duplicate; read the matching **decision sheet** before relying on a choice.
2. **Heavy request → session note first**: several points, a pasted list or a plan opens its note in the
   tracker before any exploration (`.claude/rules/project-state.md`).
3. Load `.claude/memory/LEARNINGS.md` and `BLOCKERS.md` when the task touches an area they name.
4. For an unknown area, read `docs/ARCHITECTURE.md`, then use the `zoom-out` skill before editing.
5. Inspect `git status --short` before modifying. Existing changes belong to the user: never overwrite
   them or fold them into another task. Work on a branch.

A note, a doc or a report can be stale: verify any factual claim against the code or git. The code wins.

## Project

> **FILL IN.** One to three sentences: what the product does, for whom, the scope of this repo — and
> where the tracker lives.

## Stack

Go 1.26 · PostgreSQL 18 · `net/http` (stdlib, no HTTP framework) · sqlc · golang-migrate. No ORM.
No `func init()`. No external dependency added unless requested.

## Architecture map

Hexagonal (ports & adapters) + module system.

```text
cmd/api/main.go          entry point; only place allowed to call log.Fatal
internal/core/           engine, Module/CoreServices/FeatureRegistry, inter-feature contracts, shared services
internal/feature/<name>/ business module: handler/ + service/ + store/
internal/store/          global contracts and cross-cutting composition
internal/database/       sqlc-generated code — never edit by hand
internal/pkg/            reusable infra (config, cache, db, crypto, monitoring, …)
sql/                     migrations, sqlc queries, schema snapshot
```

Full skeleton spec: `ARCHITECTURE-BLUEPRINT.md`. Module-system detail: `.claude/rules/module-system.md`.

## Absolute data flow

```text
handler → service → store → DB
```

- A handler calls a service only. It never knows a store, `*database.Queries` or `*sql.DB`.
- A service calls a store via a local interface. It never knows sqlc or `*sql.DB`.
- A store may use `*database.Queries`, but contains no business logic and no HTTP calls.
- For a transaction, the store exposes a `Transactor`; the DB driver never leaks into the service.

No exception. Detail: `.claude/rules/feature-structure.md` + `module-system.md`.

## Mandatory feature structure

Every feature is `handler/` + `service/` + `store/`. `service.go` and `store.go` are **contracts only**
(interface + struct + constructor, zero implementation). A file is a handler or a service, never both.
Middleware is bound once in `module.go`. Use the `new-feature` skill before creating `internal/feature/<name>`.

## Modules and dependencies

A feature never imports another feature — enforced by `scripts/check-cross-feature-imports.sh`. All
inter-feature calls go through `FeatureRegistry.Get("key")` or `CoreServices`. The module system lives in
`internal/core/module/module.go`, the contracts between features in `contracts.go` beside it; adding or
changing one, the `Module` interface, or the engine is a critical decision — validate with the user
first. Use the `module-interface` skill.

## Database — autonomous in dev, human in prod

The agent is autonomous in **dev / sandbox** (dedicated dev DB, payment test mode, …): it writes AND applies.

- Write migration pairs `.up.sql` / `.down.sql` in `sql/migrations/`, queries in `sql/queries/`, update `sql/schema/`.
- Run `make up-dev` and `sqlc generate` yourself.
- Never hand-write `internal/database/*.go` (generated — run `sqlc generate`); never put SQL in a `.go` file.
- A migration survives a deployment: it adds, never renames or drops what the running code uses; it
  ships a `.down.sql`; two branches never share a number (`.claude/rules/release-flow.md`).

**Production is human, always.** `make up-prod` and anything touching production (prod DB, prod deploy,
prod data, provider control planes) are refused by the `block-prod` hook. Authorization never comes
from the command: the human runs the approved command in their own terminal. Detail:
`.claude/rules/production.md`. Use the `sql-workflow` skill for any new/changed table, column,
migration or query.

## Go file sommaire

Every `.go` file with ≥ 2 top-level declarations carries the `// SOMMAIRE` block right after `package`.
Update it in the same edit — and when you change a declaration, re-read its description and rewrite it
if it is no longer exactly true. Run `scripts/check-sommaire.sh <file>`. Use the `sommaire` skill.
Format: `.claude/rules/file-sommaire.md`.

## Go conventions

Wrap every error with what/where/why. `log.Fatal` only in `cmd/api/main.go`. No `panic` in business
logic. `errors.Is`/`errors.As`, small interfaces, table-driven tests. Files > 300 lines (excluding
generated and tests) get split. Detail: `.claude/rules/code-conventions.md`.

## Security

- Any control gated by config is **fail-closed**. A permissive mode requires an explicit flag, never a value inferred from empty/absent config.
- A pub/sub channel (SSE/WS) carrying a per-resource secret is keyed on that exact resource, never only its parent.
- **Env files: KEY names only.** Never read, print, copy, edit or commit a value of `.env` or any
  credential file. `python3 scripts/env-keys.py` lists the KEY names; `… add <folder> <KEY>` adds an
  empty one for the human to fill. `scripts/block-env.py` guards every tool call. Detail:
  `.claude/rules/env-files.md`.
- A secret seen by accident is reported to the human so they rotate it — never reused.
- If an obvious vulnerability appears, add `// BUG TODO FIX: ...` and a tracker note, and continue — do
  not go hunting out of scope.

## Search scope

Every search stays inside the project: never from `/`, `~`, `/Users` or `/Volumes`; `find` / `grep -r`
exclude `node_modules`; filter a command's output with `grep`, never `| rg`. A file outside the project:
ask for its exact path. `scripts/block-search-scope.py` enforces it. Detail: `.claude/rules/search-scope.md`.

## Reports

Final reports only (a finished piece of work too big for a note) go to `docs/rapport/<name>.md`,
**in French, with caveman mode OFF** (full normal prose), linked from their tracker note. Never state,
plans or progress. The folder is git-ignored. Detail: `.claude/rules/reports.md`.

## Branches, pull requests and releases

`main` is production. `fix/…` from `main` → PR to `main`; new work from the open `release/X.Y` → PR to
it. Branches take in their base by merge, never rebase. A push runs the `pre-push` hook (`make verify`),
never skipped. Agents push and open PRs only on explicit request, and never merge, tag or release.
Detail: `.claude/rules/release-flow.md`.

## Autonomy and forbidden actions

Agents are autonomous in **dev / sandbox**: run dev migrations, `sqlc generate`, tests, tools; checkpoint
commits are made automatically by the autocommit hook (never on `main` or a release branch). Still
forbidden (safety and architecture):

- touch **production** — `make up-prod`, prod DB, prod deploy, provider control planes (blocked by the
  `block-prod` hook; a command that tries to authorize itself is refused);
- **merge into `main`**, push a tag, publish a release, or change a repository setting;
- rewrite pushed history (squash, amend, rebase, force push);
- bypass a hook, rule, test or sandbox (`--no-verify`, disabling a guardrail) to force a task through;
- read or print a value of an env file, or search outside the project;
- hand-edit sqlc-generated code, or put SQL in a `.go` file;
- import one feature from another, or skip a handler/service/store layer;
- put implementation in `service.go` or `store.go`, or mix handler and service in one file;
- modify `internal/core/module/` (`module.go`, `contracts.go`), the `Module` interface or the engine without user validation;
- add an external dependency without a request, or create unrequested helpers/abstractions/refactors;
- overwrite or revert the user's existing uncommitted changes;
- `git push` or open a PR without an explicit request;
- declare a task done if `make verify` fails or was not run.

## Validation before done

`make verify` runs gofmt, `go build`, `go vet`, the cross-feature import guard, the sommaire check, the
file-size check, the migration-number check, `go test` and `go test -race`, one at a time.
`make verify-final` adds `make lint` (golangci-lint + every guard's table test) before handing a branch
over. « Done » only after reading their output on the current state, in this session. Never label an
error "pre-existing" without reproducing it on the base state. Detail:
`.claude/rules/validation-before-done.md`.

## Memory and traceability

| Information | Home |
| --- | --- |
| What is left to do, in progress, waiting for the human | a tracker note |
| A decision in force, and why | the tracker's decision sheet for its theme (one dated line) |
| How the code works today | `docs/` |
| Technical pitfall that will bite again | `.claude/memory/LEARNINGS.md` |
| > 30-min friction that will recur, with its workaround | `.claude/memory/BLOCKERS.md` |

A decision is built in the session that records it. Apply each register's validity test before adding
an entry — no entry for a plain observation. Detail: `.claude/rules/project-state.md`.

## Skills and routing

Skills live in `.agents/skills/` (native for Codex/openCode) and `.claude/skills/` (Claude Code). Read
the triggered `SKILL.md` fully before acting.

| Situation | Skill |
| --- | --- |
| New feature `internal/feature/<name>` | `new-feature` |
| New inter-feature dependency | `module-interface` |
| Migration, schema or SQL query | `sql-workflow` |
| Testable code requested in TDD | `tdd` |
| Bug/regression, unknown cause | `diagnose` |
| Unknown code area | `zoom-out` |
| Design to challenge before building | `grill-me` / `grill-with-docs` |
| Missing/desynced Go sommaire | `sommaire` |
| Hand the session over to another agent | `handoff` |
| Lead mode, no code writing | `lead` |
| Explicitly requested atomic commits / branch / PR | `commit-clean` |

If a skill contradicts an explicit user request, the explicit request wins — except the safety and
non-destruction rules above.
