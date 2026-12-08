# Repo Codex configuration

This layer is the native equivalent of `.claude/settings.json`, Claude hooks and command rules. The
doctrine is **not** duplicated: `AGENTS.md` routes Codex to the same `.claude/rules/` documents and
`.claude/memory/` registers that Claude Code uses.

## Activation

1. Mark the repo as **trusted** in Codex. Without it, Codex ignores `.codex/config.toml`, `.codex/hooks.json`.
2. Start a new Codex session from the repo root to load `AGENTS.md` and the project config.
3. Open `/hooks`, review and approve the project hooks. Codex ties trust to the hook's hash; any future
   edit of a hook asks for re-approval.

## Mapping

| Claude Code | Codex |
| --- | --- |
| `CLAUDE.md` | `AGENTS.md` |
| `.claude/settings.json` | `.codex/config.toml` + `.codex/hooks.json` |
| `scripts/hook-go-postedit.sh` | `.codex/hooks/verify-go-build.sh` |
| `.claude/skills/` | `.agents/skills/` (shared native format) |
| `.claude/memory/` | same registers, loaded via `AGENTS.md` |

The guards themselves are shared: `scripts/block-prod.sh`, `scripts/block-env.py` and
`scripts/block-search-scope.py` read both payload shapes.

## ⚠️ Verify the hooks actually fire (important)

`.codex/hooks.json` uses matchers such as `"apply_patch|Edit|Write"` and `"Bash|shell|local_shell"`.
Codex's tool names and hook schema have changed across versions — these matchers are **best-effort** and
may not match your Codex build. Confirm each hook runs before relying on it:

```text
codex --strict-config features list        # confirm hooks are enabled
# then make a trivial .go edit in a Codex session and check the hook status message appears
```

If it does not fire, the real guardrail is still in place: `AGENTS.md` (read natively by Codex) states
the full doctrine, and `make verify` / `make lint` enforce it deterministically regardless of agent.

## Autonomy (dev) + production guard

Agents are autonomous in **dev / sandbox**: `make up-dev`, `sqlc generate`, tests and tooling are never
blocked. **Production is human-only.** Two layers enforce it:

- `.codex/rules/prod.rules` (execpolicy, Codex-native and reliable) forbids `make up-prod` and
  irreversible git (`git push --force`, `git reset --hard`, `git clean`).
- the PreToolUse `block-prod` hook (`scripts/block-prod.sh`, shared with Claude) additionally blocks the
  production DB URL, provider control planes, pushes to `main`, tags and skipped pre-push checks.

Human authorization never comes from the command: a command that mentions `ALLOW_PROD` is refused. The
human runs the approved command in their own terminal, or starts the session with `ALLOW_PROD=1`
already exported.

## Assumed limits

- A single instruction is not a security boundary. Hooks, rules and build validations are the mechanical
  guardrails; project hooks stay disableable by a local user, unlike a managed admin policy.
- Codex `apply_patch` payload parsing in the hooks depends on Codex passing the patch in
  `tool_input.command`. If that changes, update `hooks/verify-go-build.sh` and `scripts/sommaire.py`.
