# Rule — validation before done

Referenced by `AGENTS.md` / `CLAUDE.md`. Born on a real project: work announced « done » by agents was
found broken days later, and a point of the request had quietly disappeared on the way.

> **Nothing is « done », « delivered » or ready for a PR until `make verify` is green on the current
> state of the branch.** A done that is not proven is a guess.

## The list — `make verify`

Run in this order, one at a time, stopping at the first failure:

| Check | Command | Catches |
| --- | --- | --- |
| format | `gofmt -l .` must print nothing | an unformatted file |
| build | `go build ./...` | a compile error anywhere in the module |
| vet | `go vet ./...` | suspicious constructs |
| imports | `scripts/check-cross-feature-imports.sh` | a feature importing another one |
| sommaires | `scripts/check-sommaire.sh` | a missing, wrong or out-of-order `// SOMMAIRE` |
| size | `scripts/check-file-size.sh` | a `.go` over 300 lines |
| migrations | `scripts/check-migration-numbers.sh` | two migrations with the same number |
| tests | `go test ./...` | a broken behaviour |
| race | `go test -race ./...` | a data race |

`make verify-final` = `make verify`, then `make lint` (golangci-lint + every guard's own tests), once, at
the end, before handing a branch over. The `pre-push` git hook runs `make verify` (`release-flow.md`).

## Rules

- **Proof, not memory.** « Done » is said after running the checks on the current state and reading
  their output — never from an earlier run, never from a sub-agent's report alone.
- **Say what is not verified.** When a check cannot run (no database, a tool missing), say so plainly
  and name it; never round it up to « done ».
- **Never label an error « pre-existing » without reproducing it on the base state** (the base branch's
  CI run, or `git stash` + the same command).
- **Never weaken a check** to make it pass: no `--no-verify`, no skipped test, no removed guard, no
  `t.Skip` added for the occasion.
- **One heavy job at a time.** A build, a test run with `-race` and a linter at once can freeze a
  laptop and the editor with it. Sub-agents never run `make verify`; the main session does, once.

## What the agent does not do

- Say « done », « delivered », « ready » on a state `make verify` has not passed — or say plainly what is
  not verified and why.
- Tick a PR checkbox for a check it did not run.
- Run two heavy jobs at once, or a heavy job from a sub-agent.
