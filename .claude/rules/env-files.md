# Rule — env files (.env and other credential files)

Referenced by `AGENTS.md` / `CLAUDE.md`. Born on a real project after commands run by agents kept
putting values of a `.env` into the conversation — an API key had to be rotated twice in one month.

> **An agent reads the KEY names of an env file and adds an empty KEY. Nothing else.** Not a value, not
> part of one, not its length, not through any program, not even when the human seems to ask for it.

## What an agent may do

```bash
python3 scripts/env-keys.py                     # every env file of the project, one `KEY=` per line
python3 scripts/env-keys.py list . other        # the same, for these folders
python3 scripts/env-keys.py add . NEW_KEY       # appends `NEW_KEY=` (empty) to ./.env
```

The human fills in the value. `.env.example` (and `.sample`, `.template`) stays readable.
Listing a file is fine too: `ls`, `stat`, `test -f`, `find -name` (without `-exec`), `git status`.

Do not `add` a KEY that a secret manager injects at run time (`op run`, `doppler run`…): an empty
`KEY=` line in `.env` would override the injected value.

## Better: no secret in `.env` at all

The strongest version of this rule is a `.env` that holds no secret. Keep secrets in a password manager
with a CLI, and let the `make` targets that need them run their program under it, e.g.
`op run --env-file=.env.tpl -- go run ./cmd/api`. Two pitfalls seen in practice:

- **make never holds a value.** A recipe reads a secret in the program's own shell (`bash -c '…
  "$$NAME" …'`), never as `$(NAME)`: make expands every `$` inside a value, and an argon2 hash arrived
  mangled that way.
- The value stored in the manager is the bare value: the quotes that wrapped it in `.env` are file
  syntax (a quoted hash stopped an API at startup).

Production secrets never sit beside the development ones: a separate vault, read only by the human's
own targets (`make up-prod`…).

## What is protected

- the env family: `.env`, `.env.<anything>`, `.envrc`, `*.env`, `.xcode.env*` — examples excepted;
- key material: `*.pem`, `*.p8`, `*.p12`, `.netrc`, `.pgpass`, `.git-credentials`;
- shell histories (`.zsh_history`, `.bash_history`) — they hold whatever was ever pasted at a prompt;
- under the home folder: `~/.aws/credentials`, `~/.ssh/id_*`, `~/.config/gh/hosts.yml`,
  `~/.docker/config.json`, `~/.claude.json`, `~/.claude/file-history/`
  (`HOME_SECRET_PATTERNS` in `scripts/envguard/secretfiles.py`: add your secret manager's session files).

## The guard — `scripts/block-env.py`

A hook on **every** tool call, for Claude Code (`.claude/settings.json`) and Codex (`.codex/hooks.json`).
Before a call it refuses (exit 2):

| What | Examples |
| --- | --- |
| Naming a protected file, whatever the program or the spelling | `cat`, `grep`, `awk`, `source`, `cp`, `xxd`, `bash -c "…"`, `$(…)`, `.en''v`, `.e*v`, `{.env,x}`, `$'\x2eenv'`, a symlink, `cd sub && cat .env`, `python3 -c "open(…)"` |
| The file tools on a protected file | Read, Grep (path or glob), Edit, Write, Codex `apply_patch` |
| Printing the environment | `env`, `printenv`, `export -p`, `declare -x`, bare `set`, `ps eww`, `print(os.environ)`, `node -p process.env` |
| Expanding a secret variable | `echo $STRIPE_SECRET_KEY`, `curl -H "Bearer $TOKEN"`, `os.environ['JWT_SECRET']` |
| Tracing or dry-running | `set -x`, `bash -x`, `make -n`, `make -p`, `make --trace` (they print expanded values) |
| Reading a whole folder that holds an env file | `grep -r`, `rg -u`, `find -exec cat`, `find … \| xargs cat`, `tar`, `zip -r`, `cp -r`, `rsync` — unless the command excludes `.env*` |
| Deleting or hiding the env files | `git clean -x`, `git stash --all` |
| Vault and CLI verbs that print a credential | `security find-generic-password -w`, `op read`, `pass-cli item view`, `gh auth token`, `neonctl connection-string`… |
| Carrying a known value | any tool input holding the value of a secret KEY of the project's env files (a command, a file being written, a sub-agent's prompt) |

To search the code for the text `.env`, use the **Grep tool** (its pattern is free); in Bash, `rg` is fine
since it skips what `.gitignore` lists.

After a call (`--post`) it reads what the tool sent back: if a value of a project env file is there, the
agent is told **which KEY** leaked (never the value). It must stop and tell the human, who rotates it — a
hook cannot erase what was already shown.

On top of the hook, `permissions.deny` refuses Read and Edit of the env family: that gate holds even if
the hook is off.

**It fails closed**: if the guard crashes, every call is refused, except reading and editing the guard's
own code (`scripts/block-env.py`, `scripts/envguard/`) so it can be repaired. A hook added or changed in
`.claude/settings.json` applies from the very next call of the running session: edit the guard in **one**
Write per file, tested first in a copy — a half-applied edit once locked a whole session.

The guard reads the **text** of a Bash command, heredocs included: code that reads an environment
variable whose name holds a secret segment (`KEY`, `TOKEN`, `SESSION`…) passes for reading a secret.
Edit such a file with the Edit or Write tool, which the guard checks by path and known values only —
never split the name to slip past it.

## Limits — what no hook sees

- **A program that reads the file itself.** `make` with `include .env` exports it to every target; an
  API reads it at startup. Anything they print can carry a value; the `--post` check notices it, it
  cannot stop it. The fix is to take the secrets out of `.env` (above).
- **A script the agent writes, then runs.** The read happens inside a process the hook is not shown.
- **A file name computed at run time** (`p='.e'+'nv'`). The guard reads text, it holds no model of a
  program's state.

These are why the rule is a rule and not only a hook: the hook catches shortcuts and accidents; it is
not a cage, and working around it is a violation in itself.

## Tests

`scripts/block-env_test.sh` (in `make lint`): a throwaway project with decoy values, ~190 cases refused
or allowed, and a check that no message ever carries a decoy value.
