"""Commands that read a whole folder without naming a file in it: `grep -r`, `rg -uu`, `find -exec`,
`… | xargs cat`, `tar`, `cp -r`. They reach the env files below the folder, so they are refused when one
sits there, unless the command itself leaves the env files out (`--exclude='.env*'`, `-g '!.env*'`,
`-name '*.go'`). `rg` without -u is fine: it skips what .gitignore lists, the env files included.
"""

import fnmatch
import glob
import os
import re

from .secretfiles import DOT_CANDIDATES, resolve, subtree_has_secret
from .shellwords import head_and_args

GREP = frozenset(['grep', 'egrep', 'fgrep', 'ggrep', 'zgrep'])
GREP_VALUE_FLAGS = frozenset(['-e', '--regexp', '-f', '--file', '-A', '-B', '-C', '-m', '--max-count',
                              '--include', '--exclude', '--exclude-dir', '--exclude-from', '-d', '--directories',
                              '-D', '--devices', '--label', '--context', '--after-context', '--before-context',
                              '--binary-files'])
RG_VALUE_FLAGS = frozenset(['-e', '--regexp', '-f', '--file', '-g', '--glob', '--iglob', '-t', '--type', '-T',
                            '--type-not', '--type-add', '-A', '-B', '-C', '-m', '--max-count', '-M', '-j', '-d',
                            '--max-depth', '--ignore-file', '--pre', '--pre-glob', '--sort', '--sortr', '-E',
                            '-r', '--replace', '--max-filesize', '--engine'])
RG_NO_IGNORE = re.compile(r'^(-u+|--unrestricted|--no-ignore(-[a-z-]+)?|-[A-Za-z]*u[A-Za-z]*)$')
AG_NO_IGNORE = frozenset(['-u', '--unrestricted', '-U', '--skip-vcs-ignores'])
FIND_EXEC = frozenset(['-exec', '-execdir', '-ok', '-okdir'])
FIND_FILTERS = frozenset(['-name', '-iname', '-path', '-ipath', '-wholename', '-regex', '-iregex'])
# Programs run by find -exec or xargs that never print a file's content.
NAME_ONLY = frozenset(['ls', 'stat', 'basename', 'dirname', 'echo', 'printf', 'test', 'true', 'wc'])
COPIERS = frozenset(['tar', 'bsdtar', 'gtar', 'zip', '7z', '7za', '7zz', 'ditto', 'rsync', 'cp', 'gcp', 'scp',
                     'gzip', 'bzip2', 'xz'])
NAME_CANDIDATES = DOT_CANDIDATES + ('prod.env', 'key.pem', 'key.p8')


def exclusion_indexes(words):
    """Indexes of the words that are exclusion patterns (--exclude=X, -g '!X', ! -name X, -path X -prune):
    naming an env file there keeps it out, which is the opposite of reading it."""
    texts, out = [word.text for word in words], set()
    for i, text in enumerate(texts):
        following = texts[i + 1] if i + 1 < len(texts) else ''
        if re.match(r'^--(exclude|exclude-dir|ignore|ignore-dir)=', text) or re.match(r'^--i?glob=!', text):
            out.add(i)
        elif text in ('--exclude', '--exclude-dir', '--ignore', '--ignore-dir', '-x'):
            out.add(i + 1)
        elif text in ('-g', '--glob', '--iglob') and following.startswith('!'):
            out.add(i + 1)
        elif text in FIND_FILTERS and i > 0 and texts[i - 1] in ('!', '-not'):
            out.add(i + 1)
        elif text in FIND_FILTERS and i + 2 < len(texts) and texts[i + 2] == '-prune':
            out.add(i + 1)
    return out


def _leaves_env_out(words):
    """True when one of the command's exclusion patterns covers `.env`."""
    for index in exclusion_indexes(words):
        if index < len(words):
            pattern = words[index].text.split('=', 1)[-1].lstrip('!')
            if '.env' in pattern or fnmatch.fnmatch('.env', pattern):
                return True
    return False


def _reaches_secret(targets, cwd, words):
    if _leaves_env_out(words):
        return None
    for target in targets or ['.']:
        paths = glob.glob(resolve(target, cwd) or '')[:64] if any(c in target for c in '*?[') else [resolve(target, cwd)]
        for path in paths:
            if path and subtree_has_secret(path):
                return target
    return None


def _positionals(args, value_flags):
    """(positional words, pattern given by a flag). Flags and their values are left out."""
    out, skip, pattern_flag = [], False, False
    for word in args:
        text = word.text
        if skip:
            skip = False
        elif text == '--':
            skip = False
        elif text.startswith('-') and text != '-':
            skip = text in value_flags
            pattern_flag = pattern_flag or text in ('-e', '--regexp', '-f', '--file') or text.startswith(('--regexp=', '--file='))
        else:
            out.append(text)
    return out, pattern_flag


def recursive_read(statement, head, args, cwd):
    texts = [word.text for word in args]
    if head in GREP and _grep_recursive(texts) and not _grep_includes_only_code(texts):
        positionals, pattern_flag = _positionals(args, GREP_VALUE_FLAGS)
        return _refusal(head, _reaches_secret(positionals if pattern_flag else positionals[1:], cwd, statement.words))
    if head == 'rg' and any(RG_NO_IGNORE.match(text) for text in texts):
        positionals, pattern_flag = _positionals(args, RG_VALUE_FLAGS)
        return _refusal('rg -u', _reaches_secret(positionals if pattern_flag else positionals[1:], cwd, statement.words))
    if head in ('ag', 'ack') and (head == 'ack' or AG_NO_IGNORE & set(texts)):
        positionals, _ = _positionals(args, frozenset(['-G', '--ignore', '--ignore-dir', '-A', '-B', '-C', '-m']))
        return _refusal(head, _reaches_secret(positionals[1:], cwd, statement.words))
    if head == 'git' and texts[:1] == ['grep'] and '--no-exclude-standard' in texts:
        return '`git grep --no-exclude-standard` searches the ignored env files'
    if head in ('find', 'gfind'):
        return _find_reason(statement, texts, cwd)
    if head in ('fd', 'fdfind') and {'-x', '--exec', '-X', '--exec-batch'} & set(texts) and (
            {'-I', '--no-ignore', '-u', '--unrestricted'} & set(texts)):
        return '`fd --no-ignore --exec` runs a program on the ignored env files'
    return None


def _grep_recursive(texts):
    return any(text in ('-r', '-R', '--recursive', '--dereference-recursive', '--directories=recurse')
               or re.fullmatch(r'-[A-Za-z]*[rR][A-Za-z]*', text) for text in texts) or (
        '-d' in texts and texts[texts.index('-d') + 1:texts.index('-d') + 2] == ['recurse'])


def _grep_includes_only_code(texts):
    """`--include='*.go'` limits grep to files no env file matches."""
    includes = [text.split('=', 1)[1] for text in texts if text.startswith('--include=')]
    includes += [texts[i + 1] for i, text in enumerate(texts[:-1]) if text == '--include']
    return bool(includes) and not any(fnmatch.fnmatch(name, pattern) for pattern in includes for name in NAME_CANDIDATES)


def _refusal(program, target):
    if target is None:
        return None
    return (f'`{program}` would read every file under `{target}`, the env files included: use `rg` '
            "(it skips what .gitignore lists) or add --exclude='.env*'")


def _find_reason(statement, texts, cwd):
    starts = [i for i, text in enumerate(texts) if text.startswith(('-', '!', '('))]
    targets = texts[:starts[0]] if starts else texts
    runs = [texts[i + 1] for i, text in enumerate(texts[:-1]) if text in FIND_EXEC]
    readers = [os.path.basename(program) for program in runs if os.path.basename(program) not in NAME_ONLY]
    if not readers and '-delete' not in texts:
        return None
    if _find_filters_skip_env(texts) or _reaches_secret(targets, cwd, statement.words) is None:
        return None
    action = f'-exec {readers[0]}' if readers else '-delete'
    return f'`find {action}` would reach the env files under `{targets[0] if targets else "."}`'


def _find_filters_skip_env(texts):
    """True when find only keeps names no env file has (`-name '*.go'`)."""
    positive = [texts[i + 1] for i, text in enumerate(texts[:-1])
                if text in FIND_FILTERS and not (i > 0 and texts[i - 1] in ('!', '-not'))]
    if not positive:
        return False
    for pattern in positive:
        for name in NAME_CANDIDATES:
            if fnmatch.fnmatch(name, pattern) or fnmatch.fnmatch('./x/' + name, pattern):
                return False
    return True


def bulk_copy(statement, head, args, cwd):
    """tar, zip, rsync, cp -r… of a folder holding an env file copy its values somewhere else."""
    if head not in COPIERS:
        return None
    texts = [word.text for word in args]
    if head in ('cp', 'gcp', 'scp', 'gzip', 'bzip2', 'xz') and not any(
            re.fullmatch(r'-[A-Za-z]*[rRa][A-Za-z]*', text) or text == '--recursive' for text in texts):
        return None
    folders = [text for text in texts if not text.startswith('-') and os.path.isdir(resolve(text, cwd) or '')]
    target = _reaches_secret(folders, cwd, statement.words) if folders else None
    if target is None:
        return None
    return f'`{head}` would copy `{target}` with the env files inside it: add an exclusion for .env*'


def xargs_feed(parsed, cwd):
    """`find … | xargs cat`: the names come from a listing, the reading happens in xargs."""
    by_pipeline = {}
    for statement in parsed:
        by_pipeline.setdefault(statement.pipeline, []).append(statement)
    for group in by_pipeline.values():
        reader = next((args for statement in group[1:] for head, args in [head_and_args(statement)]
                       if head == 'xargs' and _xargs_program(args) not in NAME_ONLY), None)
        if reader is None:
            continue
        head, args = head_and_args(group[0])
        texts = [word.text for word in args]
        lists_ignored = head in ('find', 'gfind', 'fd', 'fdfind', 'ls', 'tree') or (
            head == 'rg' and any(RG_NO_IGNORE.match(text) for text in texts))
        listing_reaches = (lists_ignored and not _find_filters_skip_env(texts)
                           and _reaches_secret(texts[:1] if texts and not texts[0].startswith('-') else [], cwd,
                                               group[0].words) is not None)
        if listing_reaches:
            return f'`{head} … | xargs {_xargs_program(reader)}` would read the env files the listing names'
    return None


def _xargs_program(args):
    skip = False
    for word in args:
        if skip:
            skip = False
        elif word.text in ('-n', '-I', '-P', '-L', '-s', '-d', '-E', '-J', '-R', '-S'):
            skip = True
        elif not word.text.startswith('-'):
            return os.path.basename(word.text)
    return 'echo'
