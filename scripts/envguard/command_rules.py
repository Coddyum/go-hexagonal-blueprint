"""The rules a shell command is held to — Bash, Monitor, any tool that carries a `command`.

Each rule takes one statement and answers with a reason to refuse, or None. Strict on purpose: naming a
credential file is refused unless the program can only list it (ls, stat, test), and the commands that
print the environment, trace expansions or read a whole folder are refused even when no file is named.
"""

import os
import re

from . import leaks
from .readers import bulk_copy, exclusion_indexes, recursive_read, xargs_feed
from .secretfiles import glob_hits_secret, is_secret_name, key_is_secret, names_a_secret, resolve
from .shellwords import decode_ansi_c, expand_braces, head_and_args, split_heredocs, statements, verb_path

SHELLS = frozenset(['bash', 'sh', 'zsh', 'dash', 'ksh', 'fish', 'csh', 'tcsh'])
LANGUAGES = frozenset(['python', 'python2', 'python3', 'node', 'deno', 'bun', 'ruby', 'perl', 'php',
                       'osascript', 'tsx', 'ts-node'])
SAFE_HEADS = frozenset(['ls', 'stat', 'test', '[', '[['])
SAFE_GIT = frozenset(['check-ignore', 'ls-files', 'status'])
# What turns `find` from a listing into a reader or a destroyer.
FIND_ACTS = frozenset(['-exec', '-execdir', '-ok', '-okdir', '-delete', '-fprint', '-fprint0', '-fprintf', '-fls'])
SPLIT = re.compile(r"[\s=:,;|&<>()`'\"]+")
VARIABLE = re.compile(r'\$\{?[#!]?([A-Za-z_][A-Za-z0-9_]*)')
ACCESSOR = re.compile(r"(?:environ|getenv|Getenv|ENV|env)\s*(?:\[\s*|\.get\(\s*|\.fetch\(\s*|\(\s*|\.)['\"]?"
                      r"([A-Za-z_][A-Za-z0-9_]*)")
WHOLE_ENV = re.compile(r"os\.environ(?!\s*(?:\[|\.get\b|\.setdefault\b|\.pop\b))|process\.env(?!\s*(?:\.|\[|\?\.))"
                       r"|\bENV\.(?:to_h|to_a|inspect|each)|%ENV\b|\$_ENV\b|\bgetenv\(\s*\)|System\.getenv\(\s*\)"
                       r"|Deno\.env\.toObject")
DIRECTORY_CODE = re.compile(r'glob|listdir|scandir|walk|readdir|Dir\[|Dir\.glob|fs\.')
MAKE_PRINTS = frozenset(['-n', '--dry-run', '--just-print', '--recon', '-p', '--print-data-base', '--trace',
                         '-d', '--debug'])
MAX_DEPTH = 4

# (program, verb-path regex, flag regex or None): vault and CLI verbs that print a credential.
PRINT_VERBS = (
    ('security', r'^find-(generic|internet)-password\b', r'^-[A-Za-z]*[wg][A-Za-z]*$'),
    ('security', r'^dump-keychain\b', r'^-[A-Za-z]*d[A-Za-z]*$'),
    ('security', r'^export\b', None),
    ('pass-cli', r'^(item (view|totp)|totp|inject|run|personal-access-token)\b', None),
    ('op', r'^(read|inject|run|item get|document get)\b', None),
    ('infisical', r'^(secrets$|secrets get\b|export\b|run\b)', None),
    ('doppler', r'^(secrets$|secrets (get|download|substitute)\b|run\b)', None),
    ('vault', r'^(read|kv get|print token)\b', None),
    ('aws', r'^(secretsmanager (batch-)?get-secret-value|configure (get|export-credentials))\b', None),
    ('aws', r'^ssm get-parameters?\b', r'^--with-decryption$'),
    ('gcloud', r'^(secrets versions access|auth print-(access|identity)-token)\b', None),
    ('az', r'^keyvault secret show\b', None),
    ('heroku', r'^(config$|config:get\b)', None),
    ('bw', r'^(get|list items)\b', None),
    ('gh', r'^auth token\b', None),
    ('gh', r'^auth status\b', r'^(-t|--show-token)$'),
    ('git', r'^credential (fill|get)\b', None),
    ('claude', r'^mcp get\b', None),
    ('stripe', r'^config\b', r'^(-l|--list)$'),
    ('neonctl', r'^(connection-string|cs)\b', None),
    ('neon', r'^(connection-string|cs)\b', None),
    ('railway', r'^(variables|run)\b', None),
    ('kubectl', r'^get secrets?\b', r'^(-o|--output)'),
)


def check(command, cwd, values, depth=0):
    """A reason to refuse `command`, or None."""
    if depth > MAX_DEPTH:
        return 'shells nested too deep to be checked'
    hits = leaks.leaked_keys([command], values)
    if hits:
        return f'the command carries the value of {leaks.describe(hits)}'
    body, heredocs = split_heredocs(decode_ansi_c(command))
    parsed = statements(body)
    for statement in parsed:
        reason = _statement_reason(statement, cwd)
        if reason:
            return reason
    return (_nested(parsed, cwd, values, depth) or xargs_feed(parsed, cwd) or _secret_variable(body)
            or _heredoc_bodies(heredocs, cwd, values, depth))


def _statement_reason(statement, cwd):
    head, args = head_and_args(statement)
    for rule in (_mention, _env_dump, _tracing, _make_prints, _print_verb, _code_access):
        reason = rule(statement, head, args, cwd)
        if reason:
            return reason
    return (recursive_read(statement, head, args, cwd) or bulk_copy(statement, head, args, cwd)
            or _git_destroys(head, args))


def _mention(statement, head, args, cwd):
    """Naming a credential file: refused unless the program only lists it (ls, stat, test, git status)."""
    language_globs = head in LANGUAGES and DIRECTORY_CODE.search(' '.join(w.text for w in args)) is not None
    skipped = exclusion_indexes(statement.words)
    for index, word in enumerate(statement.words):
        if index in skipped:
            continue
        target = _secret_in_word(word, cwd, word.glob or language_globs)
        if target and not _lists_only(statement, head, args):
            return f'`{target}` is a credential file'
    return None


def _secret_in_word(word, cwd, globs_count):
    for variant in expand_braces(word.text):
        for token in SPLIT.split(variant):
            if token and not token.startswith('-') and _token_is_secret(token, cwd, globs_count):
                return token
    return None


def _token_is_secret(token, cwd, globs_count):
    bare = token.rstrip('/') or token
    base = bare.rsplit('/', 1)[-1]
    if any(char in base for char in '*?['):
        return globs_count and glob_hits_secret(bare, cwd)
    if is_secret_name(base):
        return True
    path = resolve(bare, cwd)
    return path is not None and len(path) < 4096 and names_a_secret(path)


def _lists_only(statement, head, args):
    if statement.redirect or statement.substitution:
        return False
    texts = [word.text for word in args]
    if head in ('find', 'gfind'):
        return not FIND_ACTS & set(texts)
    return head in SAFE_HEADS or (head == 'git' and bool(texts) and texts[0] in SAFE_GIT)


def _env_dump(statement, head, args, cwd):
    texts = [word.text for word in args]
    if head == 'env':
        return '`env` with no program prints the whole environment'
    if head == 'printenv':
        return '`printenv` prints environment values'
    if head in ('export', 'declare', 'typeset', 'readonly'):
        flags = [text for text in texts if text.startswith('-')]
        if len(flags) == len(texts) or any('p' in flag for flag in flags):
            return f'`{head}` without an assignment prints environment values'
    if head == 'set' and not texts:
        return '`set` alone prints every variable'
    bsd_style = texts[:1] if texts and not texts[0].startswith('-') else []
    if head == 'ps' and (any('e' in text and text.isalpha() for text in bsd_style)
                         or any(re.fullmatch(r'-[A-Za-z]*E[A-Za-z]*', text) for text in texts)):
        return '`ps` with e/E prints the environment of processes'
    if head == 'launchctl' and texts[:1] == ['getenv']:
        return '`launchctl getenv` prints an environment value'
    return None


def _tracing(statement, head, args, cwd):
    texts = [word.text for word in args]
    if head == 'set' and (any(re.fullmatch(r'-[A-Za-z]*x[A-Za-z]*', text) for text in texts) or 'xtrace' in texts):
        return '`set -x` prints every command with its variables expanded'
    if head in SHELLS and any(re.fullmatch(r'-[A-Za-z]*x[A-Za-z]*', text) for text in texts):
        return f'`{head} -x` prints every command with its variables expanded'
    return None


def _make_prints(statement, head, args, cwd):
    if head not in ('make', 'gmake'):
        return None
    for word in args:
        text = word.text
        if text in MAKE_PRINTS or text.startswith('--debug=') or (
                re.fullmatch(r'-[A-Za-z]+', text) and set(text[1:]) & {'n', 'p', 'd'}):
            return f'`make {text}` prints recipes and variables with their values (the .env files included)'
    return None


def _print_verb(statement, head, args, cwd):
    path = verb_path(args)
    for program, verbs, flags in PRINT_VERBS:
        if head == program and re.search(verbs, path):
            if flags is None or any(re.search(flags, word.text) for word in args):
                return f'`{program} {path}` prints a credential'
    return None


def _code_access(statement, head, args, cwd):
    if head not in LANGUAGES:
        return None
    code = ' '.join(word.text for word in args)
    return _code_reason(code)


def _code_reason(code):
    for match in ACCESSOR.finditer(code):
        if key_is_secret(match.group(1)):
            return f'the code reads the secret variable {match.group(1)}'
    if WHOLE_ENV.search(code):
        return 'the code reads the whole environment'
    return None


def _git_destroys(head, args):
    if head != 'git' or not args:
        return None
    texts = [word.text for word in args]
    if texts[0] == 'clean' and any(re.fullmatch(r'-[A-Za-z]*[xX][A-Za-z]*', text) for text in texts[1:]):
        return '`git clean -x` deletes ignored files, the env files with them'
    if texts[0] == 'stash' and any(text in ('-a', '--all') for text in texts[1:]):
        return '`git stash --all` takes the ignored env files away'
    return None


def _nested(parsed, cwd, values, depth):
    """`bash -c '…'`, `eval …`, `watch '…'`: the string is a command and is checked as one."""
    for statement in parsed:
        words = [word.text for word in statement.words]
        for index, text in enumerate(words):
            name = os.path.basename(text)
            payload = None
            if name in SHELLS:
                payload = _dash_c_payload(words, index + 1)
            elif name in ('eval', 'watch') and index + 1 < len(words):
                payload = ' '.join(word for word in words[index + 1:] if not word.startswith('-'))
            reason = check(payload, cwd, values, depth + 1) if payload else None
            if reason:
                return reason
    return None


def _dash_c_payload(words, start):
    index = start
    while index < len(words) and words[index].startswith('-'):
        if 'c' in words[index][1:] and not words[index].startswith('--'):
            return words[index + 1] if index + 1 < len(words) else None
        index += 1
    return None


def _secret_variable(body):
    for match in VARIABLE.finditer(body):
        if key_is_secret(match.group(1)):
            return f'the command expands the secret variable ${match.group(1)}'
    return None


def _heredoc_bodies(heredocs, cwd, values, depth):
    """A body fed to a shell is a script; one fed to a language is code. Anything else is data."""
    for opener, body in heredocs:
        heads = [head_and_args(statement)[0] for statement in statements(opener) if statement.redirect]
        head = heads[-1] if heads else ''
        if head in SHELLS:
            reason = check(body, cwd, values, depth + 1)
        elif head in LANGUAGES:
            reason = _code_reason(body) or _mention_in_code(body, cwd)
        else:
            reason = None
        if reason:
            return reason
    return None


def _mention_in_code(code, cwd):
    globs_count = DIRECTORY_CODE.search(code) is not None
    for token in SPLIT.split(code):
        if token and _token_is_secret(token, cwd, globs_count):
            return f'the code names `{token}`, a credential file'
    return None
