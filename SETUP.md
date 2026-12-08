# SETUP.md — scaffold this architecture (instructions for an AI agent)

You are an AI coding agent (Claude Code, Codex, openCode, …). This repo is an **architecture
blueprint** for a Go hexagonal backend. Your job: turn it into a working, building skeleton — then
hand it to the human to fill the domain. Follow these steps in order. Do not invent business features.

> This blueprint is **skeleton + doctrine + guardrails only**. The domain is project-specific and is
> NOT described here. Your output of this setup is: a compiling `cmd/api` that mounts an example
> feature, with every guardrail wired and `make verify` green.

## 0. Prerequisites (check, report if missing — do not auto-install)

- Go 1.26+ · PostgreSQL 18 · `sqlc` · `golang-migrate` (`migrate` CLI) · `golangci-lint` ·
  `jq` (used by hooks) · `python3` (used by the guards).

## 1. Read the doctrine first

- `AGENTS.md` (if you are Codex/openCode) **or** `CLAUDE.md` (if you are Claude Code) — same doctrine.
- `ARCHITECTURE-BLUEPRINT.md` — the millimeter spec. **This is the canonical source for the core
  interfaces and wiring.** Reproduce its §3 (`internal/core/module/module.go`) and §4 (`cmd/api/main.go`) exactly.
- `.claude/rules/` — module-system, feature-structure, code-conventions, file-sommaire,
  validation-before-done, release-flow, production, env-files, search-scope, project-state, reports.
- Skills you will use: `new-feature` (scaffold a feature), `sql-workflow` (any SQL). Read the `SKILL.md` before acting.

> If the `new-feature` skill and `ARCHITECTURE-BLUEPRINT.md` disagree on the module signature,
> **follow `ARCHITECTURE-BLUEPRINT.md`** — it is the canonical spec.

## 2. Fill the placeholders

Ask the human for three values, then replace everywhere:

- `<PROJECT_NAME>` — the product/repo name. Appears in: `AGENTS.md`, `CLAUDE.md`, `Makefile`, `.claude/memory/*.md`.
- `<module>` — the Go module path (e.g. `github.com/you/proj`). Appears in `go.mod` (you create it) and code samples.
- **The tracker** — where project state and decisions will live (an Obsidian vault in its own git
  repository, GitHub Issues, Linear…). See `.claude/rules/project-state.md`.

Fill the **Project** section of `AGENTS.md` + `CLAUDE.md` (1–3 sentences, plus the tracker) from what the human tells you.

## 3. Generate the Go skeleton (from ARCHITECTURE-BLUEPRINT.md)

Create, reproducing the spec exactly:

```
go.mod                              # module <module>; go 1.26
cmd/api/main.go                     # §4 wiring — the ONLY log.Fatal
cmd/api/routes_test.go              # mounts every module like main.go (catches overlapping routes)
internal/core/module/module.go      # §3 — Module, CoreServices, FeatureRegistry, ModuleConfig
internal/core/module/contracts.go   # §7 — inter-feature contracts (empty to start)
internal/core/server/               # module registration loop + root router + global middleware
internal/pkg/{config,database}/     # config.Load (env→struct, fail fast) + DB connect
sql/{migrations,queries,schema}/    # empty dirs, ready
sqlc.yaml                           # schema from sql/migrations, queries from sql/queries, out internal/database
```

Then scaffold ONE example feature with the `new-feature` skill (e.g. `health` or `ping`) so the wiring
is exercised end to end and `cmd/api` builds and mounts it.

## 4. Wire the guardrails

```
make setup        # git hooks (pre-push runs make verify) + executable scripts
make guards       # the table test of every guard and hook: must print OK for each
```

- Claude Code: `.claude/settings.json` is already wired — PreToolUse: `block-env` (every tool),
  `block-prod` (Bash), `block-search-scope` (Bash, Grep, Glob); PostToolUse: `block-env --post`, the Go
  post-edit check and the autocommit. Skills are auto-discovered. These hooks apply from the next tool
  call of the running session.
- Codex: mark the repo **trusted**, start a session from root (loads `AGENTS.md`), approve the hooks in
  `/hooks`. Read `.codex/README.md` — **verify the hook matchers fire on your Codex version.**
- Other agents: they read `AGENTS.md`; `make verify` / `make lint` and the pre-push hook are the
  deterministic guardrails regardless of agent.
- Adapt `scripts/block-prod.sh` to the project's providers (its « Project-specific » block), with a
  case per pattern in `scripts/block-prod_test.sh`.

## 5. Verify (a task is not done until these pass)

```
make verify-final     # gofmt, build, vet, guards, tests, race — then golangci-lint + guard tests
```

## Autonomy & conventions (reminders)

- You are **autonomous in dev/sandbox**: run dev migrations (`make up-dev`), `sqlc generate`, tests, tooling yourself.
- **Production is human**: `make up-prod`, prod deploy/DB, provider control planes, merging into `main`,
  tags and releases are refused by the `block-prod` hook. Authorization never comes from a command.
- **Env files: KEY names only** (`python3 scripts/env-keys.py`). Never a value, by any program.
- Never hand-edit `internal/database/*` (generated). Never put SQL in a `.go`. Never import one feature from another.
- Final reports the human asks for → `docs/rapport/<name>.md`, **in French, caveman OFF** (git-ignored).
- Checkpoint commits happen automatically on work branches (autocommit hook). Do not `git push` or open
  a PR without an explicit request.
