#!/usr/bin/env python3
"""block-search-scope.py — PreToolUse guard (Bash, Grep, Glob): searches stay inside the project.

Rule: .claude/rules/search-scope.md. A recursive search started from /, ~, /Users or /Volumes walks
the whole Mac (Library, caches, iCloud, other repos) and pegs the CPU for minutes: it happened with
`rg` on 2026-09-28. This hook refuses:

  - a recursive search (rg, find, fd, ag, ack, grep -r, locate, mdfind) whose target directory is
    outside the project, or that runs with no path from a working directory outside the project;
  - a Grep or Glob tool call whose path or pattern is absolute and outside the project;
  - a find / grep -r / rg --no-ignore over a folder holding node_modules that does not exclude it
    (a mobile app's node_modules alone weighs gigabytes).

A single file outside the project may still be read or searched (a dotfile whose exact path is
known). Temporary folders (/tmp, /private/tmp, /var/folders: the agent's scratchpad) are allowed.

Exit 2 blocks and feeds the reason back to the agent; exit 0 lets the call through.
Tests: scripts/block-search-scope_test.sh (part of `make lint`).
"""

import json
import os
import re
import shlex
import sys

SEARCH_TOOLS = {'rg', 'find', 'fd', 'fdfind', 'ag', 'ack', 'grep', 'egrep', 'fgrep', 'locate', 'mdfind'}
PREFIXES = {'sudo', 'command', 'time', 'nice', 'nohup', 'exec', 'xargs', 'env'}
SHELLS = {'bash', 'sh', 'zsh'}
TEMP_ROOTS = ('/tmp', '/private/tmp', '/var/folders', '/private/var/folders')
OPERATORS = {';', '&&', '||', '|', '&', '|&', '(', ')', '\n'}

# Flags that take a value, per tool: the value is never a search root.
VALUE_FLAGS = {
    'rg': {'-e', '--regexp', '-f', '--file', '-g', '--glob', '--iglob', '-t', '--type', '-T', '--type-not',
           '--type-add', '-A', '-B', '-C', '--after-context', '--before-context', '--context', '-m',
           '--max-count', '-M', '--max-columns', '-j', '--threads', '-d', '--max-depth', '--ignore-file',
           '--pre', '--pre-glob', '--sort', '--sortr', '--color', '--colors', '-E', '--encoding', '-r',
           '--replace', '--max-filesize', '--path-separator', '--engine'},
    'grep': {'-e', '--regexp', '-f', '--file', '-A', '-B', '-C', '-m', '--max-count', '--include',
             '--exclude', '--exclude-dir', '--color', '--colour', '-d', '--directories', '-D', '--devices'},
    'fd': {'-e', '--extension', '-t', '--type', '-E', '--exclude', '-d', '--max-depth', '--min-depth',
           '--exact-depth', '-x', '--exec', '-X', '--exec-batch', '-j', '--threads', '-S', '--size',
           '--changed-within', '--changed-before', '-o', '--owner', '--base-directory', '--search-path',
           '-c', '--color', '--max-results', '--ignore-file'},
    'ag': {'-G', '--file-search-regex', '--ignore', '--ignore-dir', '-A', '-B', '-C', '-m', '--depth'},
}
VALUE_FLAGS['egrep'] = VALUE_FLAGS['fgrep'] = VALUE_FLAGS['grep']
VALUE_FLAGS['fdfind'] = VALUE_FLAGS['fd']
VALUE_FLAGS['ack'] = VALUE_FLAGS['ag']
# With one of these, the pattern is given by the flag and every positional is a path.
PATTERN_FLAGS = {'-e', '--regexp', '-f', '--file', '--files', '-l', '--files-with-matches'}


def project_root():
    root = os.environ.get('CLAUDE_PROJECT_DIR') or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.realpath(root)


def expand(path, cwd):
    home = os.path.expanduser('~')
    path = re.sub(r'^\$\{?HOME\}?', home, path)
    path = os.path.expanduser(path)
    if not os.path.isabs(path):
        path = os.path.join(cwd, path)
    return os.path.normpath(path)


def inside(path, root):
    return path == root or path.startswith(root + os.sep)


def allowed_target(path, root):
    real = os.path.realpath(path)
    if inside(real, root) or inside(path, root):
        return True
    if any(inside(real, t) or inside(path, t) for t in TEMP_ROOTS):
        return True
    return os.path.isfile(real)


def block(reason, detail):
    print(f'BLOCKED (search-scope): {reason}', file=sys.stderr)
    print(f'Call: {detail}', file=sys.stderr)
    print('Search inside the project with a relative path (rg "motif" src/). For a file outside the '
          'project, ask the human for its exact path. Rule: .claude/rules/search-scope.md', file=sys.stderr)
    sys.exit(2)


def strip_heredocs(command):
    """Heredoc bodies are data, not commands: drop them so prose with quotes cannot break parsing."""
    lines, out, delimiter = command.split('\n'), [], None
    for line in lines:
        if delimiter is not None:
            if line.strip() == delimiter:
                delimiter = None
            continue
        match = re.search(r"<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1", line)
        if match:
            delimiter = match.group(2)
        out.append(line)
    return '\n'.join(out)


def simple_commands(command):
    lexer = shlex.shlex(command, posix=True, punctuation_chars=';&|()\n')
    lexer.whitespace = ' \t\r'
    lexer.whitespace_split = True
    current = []
    for token in lexer:
        if token in OPERATORS or set(token) <= set(';&|()\n'):
            if current:
                yield current
            current = []
        else:
            current.append(token)
    if current:
        yield current


def command_word(words):
    """Skip env assignments and prefixes (sudo, xargs, env…) to reach the program that runs."""
    i = 0
    while i < len(words):
        word = words[i]
        if re.match(r'^[A-Za-z_][A-Za-z0-9_]*=', word):
            i += 1
            continue
        name = os.path.basename(word)
        if name == 'command' and i + 1 < len(words) and words[i + 1] in ('-v', '-V'):
            return None, []
        if name in PREFIXES:
            i += 1
            while i < len(words) and words[i].startswith('-'):
                i += 1
            continue
        return name, words[i + 1:]
    return None, []


def is_recursive_flag(arg):
    """grep -r, -R, a cluster holding one of them (-rn), --recursive, --directories=recurse."""
    if arg in ('--recursive', '--dereference-recursive', '--directories=recurse'):
        return True
    return bool(re.match(r'^-[a-zA-Z]*[rR][a-zA-Z]*$', arg))


def search_targets(tool, args):
    """The directories a search walks, and whether its flags make it walk what .gitignore hides."""
    if tool == 'find':
        paths = []
        for arg in args:
            if arg.startswith('-') or arg in ('(', '!', ')'):
                break
            paths.append(arg)
        return paths, True
    if tool in ('locate', 'mdfind'):
        if tool == 'mdfind' and '-onlyin' in args:
            return [args[args.index('-onlyin') + 1]] if args.index('-onlyin') + 1 < len(args) else ['/'], False
        return ['/'], False
    if tool in ('grep', 'egrep', 'fgrep') and not any(is_recursive_flag(a) for a in args):
        return None, False
    value_flags = VALUE_FLAGS.get(tool, set())
    positionals, pattern_given, skip = [], False, False
    for arg in args:
        if skip:
            skip = False
            continue
        if arg == '--':
            continue
        if arg.startswith('-'):
            flag = arg.split('=', 1)[0]
            if flag in PATTERN_FLAGS:
                pattern_given = True
            if flag in value_flags and '=' not in arg:
                skip = True
            continue
        positionals.append(arg)
    if not pattern_given and tool != 'fd' and tool != 'fdfind' and positionals:
        positionals = positionals[1:]
    if tool in ('fd', 'fdfind') and positionals:
        positionals = positionals[1:]
    walks_ignored = tool in ('grep', 'egrep', 'fgrep') or any(
        a in ('--no-ignore', '-u', '-uu', '-uuu', '--unrestricted', '-I', '--no-ignore-vcs') for a in args)
    return positionals, walks_ignored


def check_search(tool, args, cwd, root, raw):
    targets, walks_ignored = search_targets(tool, args)
    if targets is None:
        return
    resolved = [expand(t, cwd) for t in targets] or [cwd]
    for target in resolved:
        if not allowed_target(target, root):
            where = 'from the working directory ' if not targets else ''
            block(f'{tool} searches {where}{target}, outside the project', raw)
        if walks_ignored and os.path.isdir(os.path.join(target, 'node_modules')) and 'node_modules' not in raw:
            block(f'{tool} walks {target}/node_modules: exclude it (-prune, --exclude-dir, or no --no-ignore)', raw)


def check_bash(command, cwd, root, depth=0):
    raw = command
    try:
        commands = list(simple_commands(strip_heredocs(command)))
    except ValueError:
        # Unparseable (unbalanced quotes): refuse only what looks like a search from a root.
        if re.search(r'(^|[;&|(\s])(rg|find|fd|ag|grep\s+-\w*[rR])\b[^;&|\n]*\s(/|~|\$\{?HOME\}?|/Users|/Volumes)(/?\s|/?$)', command):
            block('search from the root of the Mac', raw)
        return
    for words in commands:
        name, args = command_word(words)
        if name is None:
            continue
        if name == 'cd':
            target = args[0] if args else '~'
            if target != '-':
                cwd = expand(target, cwd)
            continue
        if name in SHELLS and '-c' in args and depth < 3:
            index = args.index('-c')
            if index + 1 < len(args):
                check_bash(args[index + 1], cwd, root, depth + 1)
            continue
        if name in SEARCH_TOOLS:
            check_search(name, args, cwd, root, raw)


def check_tool_path(value, cwd, root, raw, label):
    """An absolute (or ~) path or pattern of the Grep / Glob tools must stay in the project."""
    if not value or not value.startswith(('/', '~', '$HOME', '${HOME}')):
        return
    literal = re.split(r'[*?{\[]', value, maxsplit=1)[0]
    target = expand(literal or '/', cwd)
    if not allowed_target(target, root):
        block(f'{label} {value} is outside the project', raw)


def main():
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        sys.exit(0)
    tool = payload.get('tool_name', '')
    data = payload.get('tool_input') or {}
    root = project_root()
    cwd = os.path.realpath(payload.get('cwd') or os.getcwd())
    if tool in ('Bash', 'shell', 'local_shell') or ('command' in data and not tool):
        command = data.get('command') or ''
        if isinstance(command, list):  # Codex: ["bash", "-lc", "…"]: the script is the shell's last word
            words = [str(word) for word in command]
            command = words[-1] if len(words) >= 3 and words[-2] in ('-c', '-lc') else ' '.join(words)
        check_bash(command, cwd, root)
    elif tool in ('Grep', 'Glob'):
        raw = json.dumps(data, ensure_ascii=False)
        check_tool_path(data.get('path'), cwd, root, raw, 'path')
        if tool == 'Glob':
            check_tool_path(data.get('pattern'), cwd, root, raw, 'pattern')
        if not data.get('path') and not inside(cwd, root) and not any(inside(cwd, t) for t in TEMP_ROOTS):
            block(f'{tool} without a path runs from {cwd}, outside the project', raw)
    sys.exit(0)


if __name__ == '__main__':
    main()
