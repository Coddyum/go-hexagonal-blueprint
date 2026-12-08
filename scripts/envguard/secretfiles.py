"""Which files hold credentials, which KEY names an env file declares, which folders hold one.

A name may leave this module; a value may not. `parse_env` hands values to leaks.py only, which compares
them in memory and reports a KEY, never what it holds.
"""

import collections
import fnmatch
import os
import re

# Committed templates: they hold names, never a value, and stay readable.
EXAMPLE_SUFFIXES = ('.example', '.sample', '.template', '.dist', '.schema')
# Key material outside the .env family. A shell history holds whatever was ever pasted at a prompt.
OTHER_SECRET_NAMES = frozenset(['.netrc', '.pgpass', '.git-credentials', '.zsh_history', '.bash_history'])
OTHER_SECRET_SUFFIXES = ('.pem', '.p8', '.p12')
# Files under the home folder that are nothing but credentials (fnmatch, relative to $HOME).
# Add here the session or config files of your own secret manager.
HOME_SECRET_PATTERNS = ('.aws/credentials', '.ssh/id_*', '.config/gh/hosts.yml', '.docker/config.json',
                        '.claude.json', '.claude/file-history/*')
# `<word>.env` that is a language idiom, never a file: process.env, Bun.env, ctx.env…
ENV_IDIOMS = frozenset(['process', 'meta', 'os', 'bun', 'deno', 'ctx', 'c', 'this', 'self', 'window',
                        'globalthis', 'config', 'cfg', 'app', 'import', 'context', 'req', 'event', 'vite'])
# Names a glob is tested against even when its folder is not on disk: the shell would expand onto them.
DOT_CANDIDATES = ('.env', '.env.local', '.env.production', '.env.development', '.envrc', '.xcode.env',
                  '.xcode.env.local', '.netrc', '.pgpass', '.git-credentials', '.zsh_history')
# Folders a walk never enters: heavy, and never home to a project env file.
PRUNED_DIRS = frozenset(['node_modules', '.git', '.next', 'out', 'dist', 'build', 'Pods', 'DerivedData',
                         '.expo', 'target', 'vendor', '.turbo', '.cache', 'captures'])
WALK_LIMIT = 20000
READ_LIMIT = 256 * 1024

KEY_LINE = re.compile(r'^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_.-]*)\s*=\s*(.*)$')
PRINTABLE_KEY = re.compile(r'^[A-Z][A-Z0-9_]{0,63}$')
SECRET_SEGMENTS = frozenset(['KEY', 'SECRET', 'TOKEN', 'PASSWORD', 'PASSWD', 'PASS', 'PRIVATE', 'CREDENTIAL',
                             'CREDENTIALS', 'DSN', 'HASH', 'SIGNING', 'APIKEY', 'AUTH', 'COOKIE', 'SESSION'])
NOT_SECRET_KEYS = frozenset(['SSH_AUTH_SOCK', 'GPG_AGENT_INFO', 'TERM_SESSION_ID'])


def is_secret_name(base):
    """True when a file name alone marks a credential file (case-insensitive: the Mac's disk is)."""
    name = base.lower()
    if not name or name.endswith(EXAMPLE_SUFFIXES):
        return False
    if name in OTHER_SECRET_NAMES or name.endswith(OTHER_SECRET_SUFFIXES):
        return True
    if name.startswith('.'):
        return name in ('.env', '.envrc') or name.startswith('.env.') or name.endswith('.env') or '.env.' in name
    stem, dot, extension = name.rpartition('.')
    return bool(dot) and extension == 'env' and stem not in ENV_IDIOMS and re.fullmatch(r'[a-z0-9_-]+', stem) is not None


def is_env_family(base):
    """The files env-keys.py lists: .env, .env.local, .envrc, prod.env… — not keys nor histories."""
    name = base.lower()
    return is_secret_name(base) and (name.startswith('.env') or name.endswith('.env') or '.env.' in name)


def is_secret_path(path):
    """True when an absolute path names a credential file, by its name or by its place under $HOME."""
    if is_secret_name(os.path.basename(path.rstrip('/'))):
        return True
    home = os.path.expanduser('~')
    if path.endswith('.pub') or not path.startswith(home + os.sep):
        return False
    relative = path[len(home) + 1:]
    return any(fnmatch.fnmatchcase(relative, pattern) for pattern in HOME_SECRET_PATTERNS)


def resolve(token, cwd):
    """The absolute path a shell word names, or None for a word that names no fixed path."""
    text = token
    for prefix in ('$HOME/', '${HOME}/'):
        if text.startswith(prefix):
            text = '~/' + text[len(prefix):]
    if text.startswith('~'):
        if text != '~' and not text.startswith('~/'):
            return None
        text = os.path.expanduser(text)
    if '$' in text or '\0' in text:
        return None
    base = cwd if cwd and os.path.isabs(cwd) else os.getcwd()
    return os.path.normpath(os.path.join(base, text))


def names_a_secret(path):
    """The path itself, or what its symlinks lead to, is a credential file."""
    if is_secret_path(path):
        return True
    try:
        return os.path.lexists(path) and is_secret_path(os.path.realpath(path))
    except (OSError, ValueError):
        return False


def key_is_secret(key):
    name = key.upper()
    if name in NOT_SECRET_KEYS:
        return False
    if 'DATABASE_URL' in name or name.endswith('_DSN'):
        return True
    return bool(SECRET_SEGMENTS & set(re.split(r'[_-]', name)))


def parse_env(text):
    """(KEY, value) pairs, multi-line quoted values included. A line that is not `KEY=…` is skipped,
    so a stray pasted value never comes back as a key."""
    entries, lines, index = [], text.replace('\r\n', '\n').split('\n'), 0
    while index < len(lines):
        line = lines[index]
        index += 1
        match = KEY_LINE.match(line)
        if not match or line.strip().startswith('#'):
            continue
        key, rest = match.group(1), match.group(2).strip()
        if rest[:1] in ('"', "'"):
            quote, body = rest[0], rest[1:]
            end = _closing_quote(body, quote)
            while end < 0 and index < len(lines):
                body += '\n' + lines[index]
                index += 1
                end = _closing_quote(body, quote)
            value = body if end < 0 else body[:end]
        else:
            value = re.split(r'\s+#', rest, maxsplit=1)[0].strip()
        entries.append((key, value))
    return entries


def _closing_quote(body, quote):
    escaped = False
    for position, char in enumerate(body):
        if escaped:
            escaped = False
        elif char == '\\' and quote == '"':
            escaped = True
        elif char == quote:
            return position
    return -1


def readable_name(key):
    """A key printed as is: UPPER_SNAKE, bounded. Anything else could be a pasted value in disguise."""
    return PRINTABLE_KEY.match(key) is not None and ('_' in key or len(key) <= 16)


def read_text(path):
    with open(path, encoding='utf-8', errors='replace') as handle:
        return handle.read(READ_LIMIT)


def names_of(path):
    """The KEY names an env file declares, in file order — never a value. None when unreadable."""
    try:
        text = read_text(path)
    except OSError:
        return None
    names = []
    for line_number, (key, _value) in enumerate(parse_env(text), start=1):
        label = key if readable_name(key) else f'(name not shown, entry {line_number})'
        if label not in names:
            names.append(label)
    return names


def project_env_files(root):
    """The env files of the project: the root and two folder levels below it, heavy folders skipped."""
    found, level = [], [root]
    for _depth in range(3):
        below = []
        for folder in level:
            try:
                entries = sorted(os.scandir(folder), key=lambda entry: entry.name)
            except OSError:
                continue
            for entry in entries:
                if entry.is_dir(follow_symlinks=False) and entry.name not in PRUNED_DIRS:
                    below.append(entry.path)
                elif entry.is_file() and is_env_family(entry.name):
                    found.append(entry.path)
        level = below
    return found


def subtree_has_secret(path):
    """True when `path` is, or holds below it, a credential file. A walk that reaches WALK_LIMIT answers
    True: a guard that could not finish looking does not get to say no."""
    if not os.path.isdir(path):
        return names_a_secret(path)
    queue, seen = collections.deque([path]), 0
    while queue:
        try:
            entries = list(os.scandir(queue.popleft()))
        except OSError:
            continue
        for entry in entries:
            seen += 1
            if seen > WALK_LIMIT:
                return True
            if entry.is_dir(follow_symlinks=False):
                if entry.name not in PRUNED_DIRS:
                    queue.append(entry.path)
            elif is_secret_name(entry.name):
                return True
    return False


def glob_hits_secret(pattern_path, cwd, dot_rule=True):
    """True when a glob's last component would expand onto a credential file. With `dot_rule`, a leading
    dot must be spelled out, as the shell requires; find's -name has no such rule. Names without a dot
    (prod.env, key.pem) are tested only when they really sit in the folder: `cat *` stays allowed."""
    folder_text, _, pattern = pattern_path.rstrip('/').rpartition('/')
    names = list(DOT_CANDIDATES) if dot_rule else list(DOT_CANDIDATES) + ['prod.env', 'key.pem', 'key.p8']
    folder = resolve(folder_text or '.', cwd)
    if folder and not any(char in folder_text for char in '*?[') and os.path.isdir(folder):
        try:
            names += os.listdir(folder)[:2000]
        except OSError:
            pass
    for name in names:
        if dot_rule and name.startswith('.') and not pattern.startswith('.'):
            continue
        if is_secret_name(name) and fnmatch.fnmatchcase(name.lower(), pattern.lower()):
            return True
    return False
