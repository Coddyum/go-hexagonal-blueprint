# Rule — production

Referenced by `AGENTS.md` / `CLAUDE.md`. Once a project serves real accounts, a wrong migration or a
wrong variable loses real data. This file is what an agent may and may not do; the human procedure
(deploy, rollback, incident) lives in `docs/RUNBOOK-PROD.md` when the project has one.

> **Production is human.** Not « human unless it is urgent », not « human unless the agent is sure ».
> The `scripts/block-prod.sh` hook enforces it (exit 2); this rule says why, so the refusal is
> understood rather than worked around.

## The line

| Zone | Agent | Why |
| --- | --- | --- |
| Dev database (`make up-dev`, `down-dev`, `sqlc`, `schema`) | free | isolated database, no user data |
| Writing migrations, queries, schema snapshot | free | the code is where they belong |
| `make up-prod`, anything reading or writing `DATABASE_URL_PROD` | **never** | one wrong migration and the accounts are gone |
| Hosting, database and storage control planes (CLI, API, dashboard tools) | **never** | deploys, variables, branches, plans |
| Payments: any change to a product, price, webhook, customer or subscription | **never** | money, and an account state rebuilt from events |
| Email and DNS providers | **never** | breaking them breaks sign-up and contact |
| Tags, releases, workflows, repository secrets and settings | **never** | a tag publishes a release; settings are the guardrails themselves |
| Read-only debugging tools the human explicitly opened (logs, metrics, deploy list) | free, read only | finding the cause of a crash without asking the human to copy it |

Building the image locally and reading versioned files is fine: neither leaves the machine.

Logs can carry real users' data (email, account id, IP address). Read them to diagnose; never copy a
log line holding personal data into a note, a report, a commit or the chat — describe it (« a sign-up
failed at 14:02 with a 500 »).

## When production work is needed

The agent does not ask for the hook to be lifted. It:

1. finishes everything that does **not** touch production (migration written, code merge-ready,
   changelog entry prepared);
2. says in one line what the human must run, in which order, with the exact commands;
3. leaves its tracker note waiting for the human, with those steps written down.

`ALLOW_PROD=1` is the human's, exported in their own shell before starting a session. A command that
carries it is refused on purpose: authorization never comes from the command itself.

## Migrations: the shape that survives a deployment

Migrations are applied **before** the new binary is deployed, so the old binary runs a few minutes
against the new schema. Therefore a migration:

- adds (nullable column, table, index) and never renames or drops what the running code still uses;
- drops a column only one version after the code stopped reading and writing it;
- ships a `.down.sql` that goes back without losing user data;
- creates an index on a growing table with `CREATE INDEX CONCURRENTLY`, outside a transaction.

## Secrets

- Never read, print, copy or commit `.env`, a token, a connection string or a webhook secret. Env files:
  KEY names only, through `scripts/env-keys.py` (`.claude/rules/env-files.md`, enforced by a hook).
- Never put a secret in a note, a report, a commit message or a log line.
- A secret seen by accident (in a log, an error, a paste) is reported to the human so they rotate it —
  not reused, not « just this once » to unblock a task.

## Adapting the hook

`scripts/block-prod.sh` ships with patterns for common providers (Neon, Render, Cloudflare wrangler,
Fly.io, kubectl, terraform). Add your own in its « Project-specific » block — on the **execution** of a
tool, never on a bare word that a commit message could contain — with a blocked and an allowed case in
`scripts/block-prod_test.sh`.

## What the agent does not do

- Run any command of the « never » rows above, or find a way around the hook (another binary, a script
  that hides the pattern, a subshell, an MCP server).
- Reason about production state from a doc or a note: the code, then the human, decide.
- Consider a deployment its own job. Delivering means: branch green, PR ready, steps written.
