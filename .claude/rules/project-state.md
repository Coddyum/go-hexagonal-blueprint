# Rule — project state, decisions and memory

Referenced by `AGENTS.md` / `CLAUDE.md`. The first version of this blueprint kept the project's state in
eight markdown registers inside the repository (context, decisions, iteration log, drift log…). On a real
project they drifted from the code within weeks: two places that both claim to hold the state means
neither does. State and decisions moved to a **tracker** outside the repository; the repository keeps
only what is versioned with the code.

## One home per kind of information

| Information | Lives in | Never in |
| --- | --- | --- |
| What is left to do, in progress, waiting for the human | a tracker note (below) | a `PROGRESS.md`, `TODO.md`, plan or state file of this repo |
| A decision in force, and why | the tracker's decision sheets (below) | a task note, a memory register, a report |
| How the code works today | `docs/` (versioned with the code, present tense only) | the tracker |
| Rules for agents | `AGENTS.md`, `CLAUDE.md`, `.claude/rules/` | the tracker |
| Technical pitfalls that will bite again | `.claude/memory/LEARNINGS.md` | the tracker |
| Friction that cost > 30 min and will recur, with its workaround | `.claude/memory/BLOCKERS.md` | the tracker |
| Final report of a finished piece of work, too big for a note | `docs/rapport/<name>.md`, linked from its note | — |
| Fine-grained steps of the current session | the agent's own todo list | the tracker |

**The tracker** is whatever the team reads: an Obsidian vault in its own git repository, GitHub Issues,
Linear… Pick one, write it in the **Project** section of `CLAUDE.md` / `AGENTS.md`, and keep it the only
place for state. A vault in its own repository works well with agents: one command lists a project, one
searches every note, and nothing runs anywhere.

## Notes

- A note per feature, fix or refactor that spans several files or outlives the session; per non-trivial
  bug found outside the current task; per security issue (plus an inline `// BUG TODO FIX:`).
- Statuses that say what would end them: a note waiting for the human carries one sentence saying
  **what** they must test or decide; a blocked note names a **checkable** condition (a PR merged, a
  date, a version released). A « review » status without that sentence becomes a parking lot nobody
  can empty.
- Work on a branch → the note names the branch, and the PR names the note: from a line of code, the
  commit, the PR, the note and the decision can then be followed back (« why is it like this? »).
- Closing a note says how it ended: **delivered** (PR, commit), **abandoned** (why, who decided) or
  **replaced** (by which note). An archive full of unchecked boxes tells nobody what happened.
- Facts in a note carry their date: an undated state cannot be re-checked. A note, a doc or a report
  can be stale: verify any factual claim against the code or git before trusting it. The code wins.

## Decisions

- One sheet per **theme** (architecture, payments, hosting, product…), never one note per decision. Each
  sheet lists the rules in force, one sentence each, a dated line per decision.
- A superseded rule is **rewritten in place**, saying what it replaces. No second line that contradicts
  the first.
- **A decision is built when it is taken**, in the session that records it. A sheet line without its
  code is not done. A decision that must wait for a condition gets a blocked note naming that condition,
  written into the steps of the event that will meet it (the release, the deployment).
- Before asking the human a question, read the note's original request and the sheet: if they answer
  it, build it.

## Heavy requests — a session contract

A request with several points, a pasted list or a plan opens a **session note** in the tracker before
any exploration:

```markdown
## Request
1. What was asked, point by point, close to the human's words — written before exploring.

## Deliverables
| # | Deliverable | State | Proof or follow-up |
| L1 | something checkable: a file, a behaviour, a command that passes | to do | |

## Out of scope
- What was mentioned but is not this session's, and the note that carries it.

## Scope log
- 13/11 · what changes · why · who decided

## Wrap-up
```

- Every point of the request is a row or sits under « Out of scope »: nothing is dropped silently.
- A row is **delivered** only with proof seen in this session (a command run, its output read). It is
  never deleted: it becomes **postponed** (to which note) or **abandoned** (why, who decided).
- « Done » is said only when every row has a final state.

## `.claude/memory/` — two registers, nothing else

`LEARNINGS.md` (a pitfall that changes how the next session works) and `BLOCKERS.md` (> 30 minutes
stuck, will recur, with its workaround). Apply each register's validity test before adding an entry: an
observation that changes nothing next session is not a learning. No close-out ritual, no other register:
everything else has its home in the table above.

## What the agent does not do

- Keep state, plans or progress in a markdown file of this repository.
- Open a note per decision, or archive a decision sheet.
- Close a note that is not really finished, or close abandoned work without saying so.
- Mark a deliverable done without proof seen in this session.
