#!/usr/bin/env python3
"""env-keys.py — the only two things an agent does with an env file: read its KEY names, add an empty KEY.

  python3 scripts/env-keys.py                      every env file of the project, one `KEY=` per line
  python3 scripts/env-keys.py list <folder>...     the same, for these folders only
  python3 scripts/env-keys.py add <folder> <KEY>   append `KEY=` (empty) to <folder>/.env

Never prints a value: the human fills it in. A key a secret manager injects at run time (`op run`,
`doppler run`…) must NOT be added here — an empty `KEY=` line would override the injected value.
Rule: .claude/rules/env-files.md. Tests: scripts/block-env_test.sh.
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from envguard.secretfiles import is_env_family, names_of, project_env_files  # noqa: E402

NEW_KEY = re.compile(r'^[A-Z][A-Z0-9_]{1,63}$')


def project_root():
    root = os.environ.get('ENV_KEYS_ROOT') or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.realpath(root)


def inside(path, root):
    return path == root or path.startswith(root + os.sep)


def env_files_in(folder):
    try:
        return sorted(os.path.join(folder, name) for name in os.listdir(folder)
                      if is_env_family(name) and os.path.isfile(os.path.join(folder, name)))
    except OSError:
        return []


def list_keys(folders, root):
    files = [path for folder in folders for path in env_files_in(folder)] if folders else project_env_files(root)
    if not files:
        print('no env file found')
    for path in files:
        print(os.path.relpath(path, root))
        names = names_of(path)
        if not names:
            print('  (unreadable)' if names is None else '  (no key)')
        for name in names or []:
            print(f'  {name}' if name.startswith('(') else f'  {name}=')
    return 0


def add_key(folder, key, root):
    if not NEW_KEY.match(key):
        print(f'refused: {key!r} is not an UPPER_SNAKE key name', file=sys.stderr)
        return 2
    if not os.path.isdir(folder) or not inside(folder, root):
        print('refused: the folder must exist inside the project', file=sys.stderr)
        return 2
    target = os.path.join(folder, '.env')
    shown = os.path.relpath(target, root)
    if key in (names_of(target) or []):
        print(f'{key} is already declared in {shown}', file=sys.stderr)
        return 1
    needs_newline = os.path.isfile(target) and os.path.getsize(target) > 0 and not _ends_with_newline(target)
    descriptor = os.open(target, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    with os.fdopen(descriptor, 'a', encoding='utf-8') as handle:
        handle.write(('\n' if needs_newline else '') + f'{key}=\n')
    print(f'added {key}= to {shown}: the human fills in the value')
    return 0


def _ends_with_newline(path):
    with open(path, 'rb') as handle:
        handle.seek(-1, os.SEEK_END)
        return handle.read(1) == b'\n'


def main(argv):
    root = project_root()
    if argv[:1] == ['add']:
        if len(argv) != 3:
            print('usage: env-keys.py add <folder> <KEY>', file=sys.stderr)
            return 2
        return add_key(os.path.realpath(os.path.join(os.getcwd(), argv[1])), argv[2], root)
    folders = argv[1:] if argv[:1] == ['list'] else argv
    resolved = [os.path.realpath(os.path.join(os.getcwd(), folder)) for folder in folders]
    if any(not inside(folder, root) for folder in resolved):
        print('refused: folders must be inside the project', file=sys.stderr)
        return 2
    return list_keys(resolved, root)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
