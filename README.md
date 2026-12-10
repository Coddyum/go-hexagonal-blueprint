# go-hexagonal-blueprint

A starting point for a **Go back-end built with AI coding agents** (Claude Code, Codex, openCode…):
a hexagonal architecture with a module system, the rules the agents follow, and the hooks that make
those rules hold even when an agent forgets them.

It holds no application code. You copy it into a new repository and ask your agent to follow
[`SETUP.md`](SETUP.md): it scaffolds a compiling skeleton from the spec, wires every guard, and stops
there — the domain is yours.

The blueprint was extracted from a real project and first used to start one in August 2026. This version
(December 2026) carries what that project learned once it served real users: the guards that were
added after something went wrong, and why.

## What is inside

| Path | What it is |
| --- | --- |
| [`ARCHITECTURE-BLUEPRINT.md`](ARCHITECTURE-BLUEPRINT.md) | The millimeter spec of the skeleton: `handler → service → store → DB`, modules that never import each other, contracts, transactions, wiring |
| [`SETUP.md`](SETUP.md) | The instructions an agent follows to scaffold the project |
| [`CLAUDE.md`](CLAUDE.md), [`AGENTS.md`](AGENTS.md) | The entry points: one doctrine, read by Claude Code and by every other agent |
| [`.claude/rules/`](.claude/rules) | The detailed rules: architecture, sommaire, validation, release flow, production, env files, search scope, project state, reports |
| [`.claude/skills/`](.claude/skills), [`.agents/skills/`](.agents/skills) | Agent skills for the core: scaffold a feature, add an inter-feature contract, write SQL, keep sommaires — plus TDD, diagnose and zoom-out |
| [`.claude/memory/`](.claude/memory) | Two registers only: technical pitfalls (`LEARNINGS.md`, seeded with seven that hold for any project on this stack) and long blockers (`BLOCKERS.md`) |
| [`scripts/`](scripts) | The guards and hooks, each with its table test |
| [`.codex/`](.codex) | The same guards wired for Codex |
| [`.githooks/pre-push`](.githooks/pre-push) | Runs `make verify` before any push |

## The guards

Rules written in a markdown file are suggestions; these run on every tool call.

| Guard | When | Refuses |
| --- | --- | --- |
| `block-env.py` | before and after every tool call | reading, printing, copying or sending any value of a `.env` or credential file — 180+ cases tested (`cat .en''v`, `$(…)`, `python -c open(…)`, `make -n`…); after a call, names the KEY whose value leaked |
| `block-prod.sh` | before every shell command | the production database, provider control planes, pushes to `main`, tags, force pushes, skipped pre-push checks, `git reset --hard` — and any command that tries to authorize itself |
| `block-search-scope.py` | before shell, Grep and Glob | a search started from `/`, `~` or outside the project |
| `hook-go-postedit.sh` | after every `.go` edit | a broken build or vet, a feature importing another, a wrong sommaire — and quotes back the description of each function you changed, to re-read |
| `hook-autocommit.sh` | after every edit | nothing: it checkpoints each edit that compiles — never on `main` or a release branch |
| `.githooks/pre-push` | before every push | a push while `make verify` fails |

`make guards` runs the table test of every guard. `make verify` runs gofmt, build, vet, the structural
checks, the tests and the race detector, one at a time.

## The sommaire

Every Go file with two or more top-level declarations opens with a table of its functions and types —
name, what it does, line number — so an agent jumps to the right place without reading the whole file.
The marker and the column names are in French (`// SOMMAIRE`, `Élément | Résumé | Ligne`): they are
literal sentinels the tools match, kept as they were born. A hook fixes the line numbers after each edit
and refuses a row that points at nothing; whether a description is still true is the agent's job, which
is why the hook quotes it back. See [`.claude/rules/file-sommaire.md`](.claude/rules/file-sommaire.md).

## Quick start

```bash
git clone https://github.com/Coddyum/go-hexagonal-blueprint my-project
cd my-project
rm -rf .git && git init
```

Then, in your agent: « Follow SETUP.md. » It asks you for the project name, the Go module path and
where your tracker lives (an Obsidian vault, GitHub Issues, Linear…).

Requirements: Go 1.26+, PostgreSQL 18, `sqlc`, `golang-migrate`, `golangci-lint`, `jq`, `python3`.

## Adapting it

- **Your providers**: add their control planes to the « Project-specific » block of
  `scripts/block-prod.sh`, with a blocked and an allowed case in `scripts/block-prod_test.sh`.
- **Your tracker**: name it in the Project section of `CLAUDE.md` / `AGENTS.md`. The rules say what
  goes there, not which tool it is.
- **Reports** are written in French by default (`.claude/rules/reports.md`): change the language there.

## Credits and license

MIT — see [`LICENSE`](LICENSE). Three skills (`tdd`, `diagnose`, `zoom-out`) come from
[Matt Pocock's skills](https://github.com/mattpocock/skills), under the MIT License: see
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).
