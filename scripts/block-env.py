#!/usr/bin/env python3
"""block-env.py — the .env guard, before and after every tool call of every agent session.

Rule: .claude/rules/env-files.md. An agent reads the KEY names of an env file and adds an empty KEY,
nothing else: no value is read, printed, copied, written or sent anywhere.

  (no flag)  PreToolUse, every tool. Exit 2 refuses the call and tells the agent why. Fails CLOSED: a
             crash refuses the call too — except reading and editing the guard's own code, so a broken
             guard can be repaired from the session instead of locking it (it happened on 2026-11-09).
  --post     PostToolUse, every tool. When a value of a project env file shows up in what a tool sent
             back, the agent is told which KEY (never the value) so it stops and the human changes it.
             A hook cannot erase what was already shown: this one makes sure it is noticed.

Tests: scripts/block-env_test.sh (part of `make lint`).
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

REMEDY = ('An agent never reads, prints, copies or writes a value of an env file. Names only: '
          '`python3 scripts/env-keys.py` lists every KEY of the project (never a value); '
          '`python3 scripts/env-keys.py add <folder> <KEY>` adds an empty KEY for the human to fill. '
          'To search code for the text ".env", use the Grep tool. Rule: .claude/rules/env-files.md')
REPAIR_TOOLS = frozenset(['Read', 'Edit', 'Write', 'MultiEdit'])


def project_root():
    root = os.environ.get('CLAUDE_PROJECT_DIR') or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.realpath(root)


def read_payload():
    payload = json.loads(sys.stdin.read() or '{}')
    return payload if isinstance(payload, dict) else {}


def before(payload, values):
    from envguard import tool_rules
    tool = payload.get('tool_name') or ''
    tool_input = payload.get('tool_input')
    cwd = payload.get('cwd') or os.getcwd()
    reason = tool_rules.check_tool(tool, tool_input if isinstance(tool_input, dict) else {}, cwd, values)
    if reason:
        print(f'BLOCKED (env): {reason}.', file=sys.stderr)
        print(REMEDY, file=sys.stderr)
        sys.exit(2)


def after(payload, values):
    from envguard import leaks
    hits = leaks.leaked_keys(leaks.strings_in(payload.get('tool_response')), values)
    if hits:
        print(f'LEAK (env): the output just returned holds the value of {leaks.describe(hits)}. It is now in '
              'this conversation and cannot be removed. Do not copy it anywhere; stop and tell the human '
              'which KEY leaked so he changes it.', file=sys.stderr)
        sys.exit(2)


def repairs_the_guard(payload):
    """A Read or an edit of the guard's own code (scripts/block-env.py, scripts/envguard/)."""
    tool_input = payload.get('tool_input') if isinstance(payload.get('tool_input'), dict) else {}
    path = tool_input.get('file_path')
    if payload.get('tool_name') not in REPAIR_TOOLS or not isinstance(path, str):
        return False
    scripts = os.path.dirname(os.path.realpath(__file__))
    real = os.path.realpath(os.path.join(payload.get('cwd') or os.getcwd(), path))
    return real == os.path.join(scripts, 'block-env.py') or real.startswith(os.path.join(scripts, 'envguard') + os.sep)


def main():
    post = '--post' in sys.argv[1:]
    payload = {}
    try:
        payload = read_payload()
        if os.environ.get('ENV_GUARD_TEST_CRASH') == '1':
            raise RuntimeError('crash asked by the test')
        from envguard import leaks
        values = leaks.known_values(project_root())
        (after if post else before)(payload, values)
    except SystemExit:
        raise
    except Exception as error:  # noqa: BLE001 - the fail-closed boundary itself
        if not post and repairs_the_guard(payload):
            sys.exit(0)
        print(f'BLOCKED (env): the .env guard failed ({type(error).__name__}), so the call is refused. '
              'Only reading and editing scripts/block-env.py and scripts/envguard/ stay open, to repair it.',
              file=sys.stderr)
        sys.exit(1 if post else 2)


if __name__ == '__main__':
    main()
