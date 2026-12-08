# Rule — final reports (docs/rapport/)

Referenced by `AGENTS.md` / `CLAUDE.md`.

## When

Only for a **final report**: the write-up of a finished piece of work (an overhaul, an audit, an
investigation) that is too big for a note in the tracker. The report is linked from that note.

Never for state, plans, progress, next steps or decisions: those live in the tracker
(`.claude/rules/project-state.md`). A report is a frozen record, not something to reread and update
session after session.

## Where

`docs/rapport/<report-name>.md` (kebab-case name).

This folder is **git-ignored** (see `.gitignore`).

## Language & style

- Reports are written in **French** (adapt to your team's language).
- **Caveman mode is OFF** for reports: full, normal prose. No compression, no dropped articles.
  (This overrides any active caveman mode, for report content only.)

## Discoverability

Git-ignored files are invisible to `git`-aware search (`rg`, `git grep` skip them). Open a report only
when a tracker note links to it; nothing lists reports at session start, on purpose: a report read as
if it were current state misleads more than it helps.
