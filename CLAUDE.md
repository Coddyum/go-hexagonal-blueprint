# CLAUDE.md — <PROJECT_NAME>

Claude Code entry point. Same doctrine as `AGENTS.md` (the agent-neutral authority) — the detailed
rules are shared in `.claude/rules/`. **Project state and decisions live in the tracker**, not in this
repository's markdown. This file stays slim on purpose: the detail lives in the rules, not here.

> Replace `<PROJECT_NAME>` and fill the **Project** section. Everything else is settled doctrine.

## Session start

Before any task:

- **Tracker first**: list the notes of the area the task touches, pick up an existing note instead of
  duplicating it, and read the matching **decision sheet** before relying on a choice.
  Detail: `.claude/rules/project-state.md`.
- **Heavy request → session note first.** Several points to deliver, a pasted list, a plan: open its
  note in the tracker before exploring, keep its deliverables current, and never say « done » while one
  is open. Detail: `.claude/rules/project-state.md`.
- Verify any factual claim from a note, doc or report against the code before trusting it — the code wins.
- Unknown area → `docs/ARCHITECTURE.md` + the `zoom-out` skill before editing.
- Check `git status --short` first; never overwrite the user's uncommitted changes. Work on a branch.

## Project

> **FILL IN.** One to three sentences: what the product does, for whom, the scope of this repo — and
> where the tracker lives (vault path, issue board…).

## Stack

Go 1.26 · PostgreSQL 18 · `net/http` (stdlib) · sqlc · golang-migrate. No ORM, no HTTP framework, no `func init()`.

## Architecture — invariant summary

Hexagonal + module system. Data flow is absolute:

```text
handler → service → store → DB
```

| Layer | May access | Forbidden |
| --- | --- | --- |
| handler | service only | store, `*database.Queries`, `*sql.DB` |
| service | store (via interface) | `*database.Queries`, `*sql.DB` directly |
| store | `*database.Queries` | business logic, HTTP calls |

Every feature is `handler/` + `service/` + `store/`; `service.go` and `store.go` are contracts only.
Detail: `.claude/rules/module-system.md`, `feature-structure.md`. Skeleton: `ARCHITECTURE-BLUEPRINT.md`.

## File sommaire

Every `.go` with ≥ 2 top-level declarations carries the `// SOMMAIRE` block. Generate/update with the
`sommaire` skill; the `PostToolUse` hook checks names, line numbers and order, and quotes the description
of each declaration you change: re-read it, rewrite it if no longer exactly true (≤ 80 characters up to
10 lines, 160 up to 30, 320 above). Detail: `.claude/rules/file-sommaire.md`.

## Release & production — PR, CI, tag, deploy

`main` is what a real user gets: reached only through a **pull request with a green CI**, merged by a
human. A `fix/…` starts from `main` and targets it; new work starts from the open `release/X.Y` and
targets it. Branches are updated by merging, never rebasing. Before handing a branch over:
`make verify-final` green. The `pre-push` git hook runs `make verify` (never skipped).
Detail: `.claude/rules/release-flow.md`.

Anything live — the production database, hosting, storage, payments, email, DNS, tags, releases — is
human-only and refused by the `block-prod` hook. An agent finishes what does not touch production, then
writes the exact commands for the human. Detail: `.claude/rules/production.md`.

## Database — dev autonomous, prod human

Write migrations/queries, update `sql/schema/`, and run `make up-dev` + `sqlc generate` yourself in
dev/sandbox. Never hand-edit `internal/database/*` (generated) and never put SQL in a `.go`. **Production
(`make up-prod`, prod deploy/DB) is human-only** — the `block-prod` hook enforces it. See the
`sql-workflow` skill and the Database section of `AGENTS.md`.

## Conventions & security

Idiomatic Go, wrapped errors, `log.Fatal` only in `main.go`. Fail-closed security. Detail:
`.claude/rules/code-conventions.md` + the Security section of `AGENTS.md`.

**Env files: KEY names only.** `python3 scripts/env-keys.py` lists them, `… add <folder> <KEY>` adds an
empty one; no value, ever, by any program. The `block-env.py` hook guards every tool call.
Detail: `.claude/rules/env-files.md`.

## Search scope — the project, never the machine

Every search runs inside the project: Grep/Glob without `path` or with a relative one, `rg "pattern"
internal/` in Bash. Never from `/`, `~`, `/Users` or `/Volumes`; `find` / `grep -r` exclude
`node_modules`; a command's output is filtered with `grep`, never `| rg`. A file outside the project:
ask for its exact path, never search for it. The `block-search-scope.py` hook refuses the rest.
Detail: `.claude/rules/search-scope.md`.

## Reports

Final reports only — the write-up of a finished piece of work, too big for a note — go to
`docs/rapport/<name>.md`, **in French, caveman OFF**, linked from their tracker note. Never state, plans
or progress in this repository's markdown. Git-ignored. Detail: `.claude/rules/reports.md`.

## Memory & guardrails

State, tasks and decisions → the tracker (`.claude/rules/project-state.md`). Technical pitfall that will
bite again → `.claude/memory/LEARNINGS.md`; friction over 30 min that will recur →
`.claude/memory/BLOCKERS.md`. Nothing else lives in `.claude/memory/`. `PostToolUse` hook runs
`go build` + `go vet` + guardrails and blocks on failure; the autocommit hook checkpoints every edit that
compiles, never on `main` or a release branch.

## Validation before done — `make verify`

gofmt · build · vet · imports between features · sommaires · file size · migration numbers · tests ·
race, one at a time. « Done », « delivered », a PR box: only once it is green on the current state, read
in this session. Sub-agents never run it; the main session does, once.
Detail: `.claude/rules/validation-before-done.md`.

## Skills — when to use

Skills live in `.claude/skills/` (and `.agents/skills/`, shared with Codex/openCode). Full routing table:
`AGENTS.md` → "Skills and routing". Key ones: `new-feature` (new `internal/feature/<name>`), `module-interface`
(inter-feature dep), `sql-workflow` (any SQL), `tdd`, `diagnose`, `zoom-out`, `grill-me` / `grill-with-docs`,
`sommaire`, `handoff`.

## What Claude does not do

Touch production (`make up-prod`, prod deploy/DB, provider control planes) · merge into `main`, push a
tag, publish a release or change a repository setting · rewrite pushed history (squash, amend, rebase,
force push) · import a feature from another feature · skip a layer · put implementation in
`service.go`/`store.go` · mix handler and service in one file · modify `internal/core/module/`
(`module.go`, `contracts.go`) or the engine without validation · add external deps unrequested ·
overwrite the user's changes · `git push` / open a PR without an explicit request (local checkpoint
commits by the autocommit hook are fine) · read or print a value of an env file · search outside the
project · declare a task done while `make verify` is red or was not run.
