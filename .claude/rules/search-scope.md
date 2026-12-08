# Rule — search scope (files and code)

Referenced by `AGENTS.md` / `CLAUDE.md`. Born on a real project after an agent's `rg` started from the
root of the machine pegged the CPU: a search from `/`, `~` or `/Users` walks Library, caches, cloud
folders and every other repository on the machine.

> **Always search inside the current project. Never from `/`, `~`, `/Users` or `/Volumes`.**

## How

- **Grep / Glob tools**: omit `path`, or give a path relative to the project. Never an absolute Glob
  pattern (`/**/…`, `~/**/…`).
- **Bash**: `rg` with a relative path: `rg "pattern" internal/`. It already skips what `.gitignore`
  lists (`vendor`, `node_modules`, `bin`…).
- `find` or `grep -r` over a folder that holds `node_modules` must exclude it:
  `find . -path '*/node_modules' -prune -o …`, `grep -r --exclude-dir=node_modules`. Same for
  `rg --no-ignore` / `-u`. Also exclude `.git`, `dist`, `vendor` when they are not ignored.
- **A file outside the project** (global config, dotfile…): ask the human for its exact path, then read
  that file. Never search for it.
- **Never pipe into `rg`** (`git log … | rg -v x`): filter a command's output with `grep`. `rg` is for
  searching files, always with an explicit path. Dozens of `rg` processes stuck at 100 % CPU were seen
  right after such pipes, and a human cannot tell an agent's `rg` from the ones an editor starts.
- **Before handing back after a long session**, check that no `rg` is left running
  (`ps -Ao pid,etime,command | grep -E '(/| )rg( |$)' | grep -v grep`).

## Forbidden in Bash

`find /`, `find ~`, `rg --files ~`, `grep -r /`, `fd … ~`, `locate`, `mdfind` without `-onlyin`, and every
equivalent — including `cd ~ && rg …`, and a search wrapped in `bash -c`.

## Guardrail

`scripts/block-search-scope.py`, a `PreToolUse` hook on `Bash`, `Grep` and `Glob`
(`.claude/settings.json`), refuses (exit 2):

- a recursive search (`rg`, `find`, `fd`, `ag`, `ack`, `grep -r`, `locate`, `mdfind`) whose target
  directory, or working directory when no path is given, is outside the project;
- a Grep or Glob call whose `path` or pattern is absolute and outside the project;
- a `find` / `grep -r` / `rg --no-ignore` over a folder holding `node_modules` that does not exclude it.

Allowed outside the project: a single existing file (`grep -n foo ~/.claude/settings.json`) and the
temporary folders (`/tmp`, `/private/tmp`, `/var/folders` — the agent's scratchpad). The hook fails
closed. Table test: `scripts/block-search-scope_test.sh` (in `make lint`).

## What the agent does not do

- Search from `/`, `~`, `/Users`, `/Volumes`, or any folder outside the project.
- Hunt for a file outside the project instead of asking for its exact path.
- Get around the hook (another binary, a script that hides the path, a variable holding `/`).
