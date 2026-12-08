# Rule — release flow (branches, PR, migrations, version)

Referenced by `AGENTS.md` / `CLAUDE.md`. Once real users run `main`, a fix must reach production
without dragging along what is not ready. Learned the hard way: an urgent fix once could only ship
together with two unfinished features already merged into `main`, migrations included.

## Where a branch starts and where its PR goes

| Branch | Holds | Starts from | Its PR targets |
| --- | --- | --- | --- |
| `main` | what runs in production, and what goes out at the next deployment | — | — |
| `fix/…` | a correction that must go out now | `main` up to date | `main` |
| `docs/…`, `chore/…` that change nothing a user gets (agent rules, docs, guards) | tooling every branch needs | `main` up to date | `main` |
| `release/X.Y` | the next version being prepared | `main`, once the previous release has landed | `main`, when the human decides to ship it |
| `feat/…` and anything else | what waits for the next version | the open `release/X.Y` | that `release/X.Y` |

One question settles a doubt: **« must this go out at the next deployment, whatever sits beside
it? »** Yes → `main`. No, or not sure → the release. Before the first real users, a single `main` with
`feat/…` branches is enough; switch to this table the day production data matters.

- **One release open at a time.** The next one is created from `main` the day the current one lands.
- The branch name carries the target: a `fix/…` PR never targets a release, a `feat/…` PR never
  targets `main`. Check the base before opening (`gh pr create --base …`).
- A PR's base is `main` or the open `release/X.Y`, never another `feat/…` branch: a PR opened on top of
  another one gets merged into a branch already merged, and never reaches production.

## Keeping branches up to date: merge, never rebase

A release branch is pushed and shared. Rebasing it would recreate its commits under new ids, and
pushing them would need a force push — refused by the `block-prod` hook — while every `feat/…` built on
the old commits would break. So a branch takes in what it lacks with **a merge commit**:

- after each fix merged into `main`: merge `main` into the open `release/X.Y`;
- a `feat/…` branch takes its release the same way (`git merge origin/release/X.Y`).

## Migrations across branches

Migration numbers follow each other (`0050`, `0051`…). Two branches can each add a `0052` under a
different name: git merges them without any conflict, and golang-migrate then refuses to start. Worse,
golang-migrate applies only versions **strictly above** the one recorded in the database: a dev database
that ran another branch's `0045` silently skips yours.

- **The branch that arrives last renumbers its own migrations** above the highest number of the
  branch it joins. A migration already applied in production — any migration on `main` — is never
  renumbered.
- Before writing one, check whether another branch took the number:
  `git log --all --oneline -- 'sql/migrations/00NN*'`.
- On the dev database, roll the migration back first (`make down-dev`, once per migration), rename,
  then `make up-dev`: dev recorded it under its old number.
- `scripts/check-migration-numbers.sh` (in `make lint`) fails when two migrations share a number.

## Switch branches as little as possible

An editor has the checkout open: each `git switch` rewrites every file that differs, and the editor and
its extensions re-scan them all. Many switches back and forth in one session ended in dozens of search
processes at 100 % CPU. So: one switch to the work branch, one back at the end; read another branch in
place (`git show <branch>:<path>`, `git diff <a> <b>`), never by checking it out.

Work in the main checkout, on its own branch. A second checkout (worktree) only for a very particular
reason, and then inside the repository (`.claude/worktrees/<name>`, git-ignored) — never beside it, where
nobody knows to clean it up. It starts without `.env`: never copy one in.

## Commits

- Conventional Commits for anything the autocommit hook does not record, one subject line under ~70
  characters.
- The hook's `checkpoint: …` commits are never squashed, amended or rewritten once pushed.
- A commit that adds a migration or needs a production variable says so in its body: the PR template
  turns it into a deployment step.

## Before a push — `.githooks/pre-push`

What the machine can prove is proven before the commits leave, not by CI minutes: `make setup` points
git at `.githooks/`, whose `pre-push` runs `make verify` (`validation-before-done.md`). It refuses the
push on a failed check.

- Never skipped: no `--no-verify`, no `core.hooksPath` pointed elsewhere (`block-prod` refuses both).
- What it does not see: the result of merging the PR into its base — merge the up-to-date base into the
  branch before pushing.

## CI

Keep in CI only what the machine cannot prove: store tests and migrations (up, every `.down.sql` and
back up) against a throwaway Postgres, `golangci-lint` pinned to a version, the Docker image building
and answering `/health`. No secret, nothing that touches production. Run a job only when the part it
checks changed: minutes are counted.

Never make a red CI green by weakening it (`continue-on-error`, removing a step, unpinning a tool).

## Pull request

- The template (`.github/pull_request_template.md`, if the project has one) is filled, not deleted.
- One PR = one tracker note = one coherent batch. A PR that mixes a feature and an unrelated refactor is
  split.
- Red CI = the PR is not ready.

## Version and changelog

- One version = one tag `vX.Y.Z` on `main` = **one deployment**: several merged PRs go out under the
  same version.
- The middle number belongs to the releases (`release/1.4` lands as `v1.4.0`), the last one to the
  fixes merged straight into `main` (`v1.4.1`).
- An agent may **prepare** changelog entries under an « Unreleased » heading, on the branch that carries
  the change. It never tags, never pushes a tag, never publishes a release.

## Who does what

| Step | Agent | Human |
| --- | --- | --- |
| Branch, commits, `make verify` before handing over | yes | — |
| Push the branch, open the PR | on explicit request only | yes |
| Merge a PR into `main` or into a release | **never** | yes |
| Tag, release, deployment | **never** | yes |

## What the agent does not do

- Merge into `main`, locally or on GitHub (`gh pr merge` is blocked by the `block-prod` hook).
- Push a tag, create a release, run or edit a workflow, set a repository secret or setting.
- Push a branch or open a PR without an explicit request.
- Rewrite pushed history (squash, amend, rebase, force push).
- Renumber a migration that is already on `main`.
- Declare a task done while build, vet, tests, `make lint` or the CI are red.
