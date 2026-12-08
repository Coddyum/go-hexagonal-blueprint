"""The rules every other tool is held to: Read, Grep, the write tools, Codex's shell and apply_patch, and
any tool that takes a path or sends text somewhere (a browser upload, an artifact, an email, a prompt).
"""

import fnmatch
import os
import re
import shlex

from . import command_rules, leaks
from .secretfiles import DOT_CANDIDATES, is_env_family, is_secret_name, names_a_secret, names_of, resolve

WRITE_TOOLS = frozenset(['Edit', 'Write', 'MultiEdit', 'NotebookEdit'])
READ_TOOLS = frozenset(['Read', 'NotebookRead'])
# Fields that hold a path, a file or an address, in any tool: checked for a credential file.
PATH_FIELD_WORDS = ('path', 'file', 'url', 'uri', 'root', 'dir', 'from', 'source', 'attachment')
PATCH_FILE = re.compile(r'^\*\*\* (?:Add|Update|Delete) File: (.+)$', re.MULTILINE)


def check_tool(tool, tool_input, cwd, values):
    """A reason to refuse this tool call, or None."""
    command = _command_of(tool_input)
    if command:
        return command_rules.check(command, cwd, values)
    hits = leaks.leaked_keys(leaks.strings_in(tool_input), values)
    if hits:
        return f'the call carries the value of {leaks.describe(hits)}'
    if tool == 'apply_patch':
        return _patch(tool_input, cwd)
    if tool in READ_TOOLS:
        return _read(tool_input, cwd)
    if tool == 'Grep':
        return _grep(tool_input, cwd)
    if tool == 'Glob':
        return None
    if tool in WRITE_TOOLS:
        return _write(tool_input, cwd)
    return _path_fields(tool_input, cwd)


def _command_of(tool_input):
    """The shell command of Claude's Bash and Monitor, or of Codex's shell tool (a string or an argv list)."""
    command = tool_input.get('command') or tool_input.get('cmd')
    if isinstance(command, list) and command and all(isinstance(part, str) for part in command):
        return shlex.join(command)
    return command if isinstance(command, str) and command.strip() else None


def _patch(tool_input, cwd):
    """Codex's apply_patch names each file it touches on a `*** Update File: <path>` line."""
    for text in leaks.strings_in(tool_input):
        for match in PATCH_FILE.finditer(text):
            path = _secret_path(match.group(1).strip(), cwd)
            if path:
                return f'`{path}` is a credential file: an agent never writes it'
    return None


def _secret_path(text, cwd):
    if not isinstance(text, str) or not text:
        return None
    path = resolve(text.replace('file://', '', 1), cwd)
    return path if path and names_a_secret(path) else None


def _read(tool_input, cwd):
    path = _secret_path(tool_input.get('file_path') or tool_input.get('notebook_path'), cwd)
    if path is None:
        return None
    names = names_of(path) if is_env_family(os.path.basename(path)) and os.path.isfile(path) else None
    listed = f' It declares: {", ".join(names)} (names only).' if names else ''
    return f'`{path}` is a credential file: its values are never read.{listed}'


def _grep(tool_input, cwd):
    path = _secret_path(tool_input.get('path'), cwd)
    if path:
        return f'`{path}` is a credential file: Grep would print its values'
    pattern = tool_input.get('glob')
    if isinstance(pattern, str) and any(is_secret_name(name) and fnmatch.fnmatch(name, pattern.rsplit('/', 1)[-1])
                                        for name in DOT_CANDIDATES):
        return f'the glob `{pattern}` targets credential files'
    return None


def _write(tool_input, cwd):
    path = _secret_path(tool_input.get('file_path') or tool_input.get('notebook_path'), cwd)
    if path is None:
        return None
    return (f'`{path}` is a credential file: an agent never writes it (the edit would also copy it into '
            'Claude Code\'s file history). To add an empty KEY for the human to fill: '
            '`python3 scripts/env-keys.py add <folder> <KEY>`')


def _path_fields(tool_input, cwd, depth=0):
    """Any field named like a path, a file or an address, at any depth, that names a credential file."""
    if depth > 6 or not isinstance(tool_input, dict):
        return None
    for key, value in tool_input.items():
        if isinstance(value, dict):
            reason = _path_fields(value, cwd, depth + 1)
        elif any(word in key.lower() for word in PATH_FIELD_WORDS):
            reason = _paths_reason(value, cwd)
        else:
            reason = None
        if reason:
            return reason
    return None


def _paths_reason(value, cwd):
    for text in leaks.strings_in(value):
        for token in text.split():
            path = _secret_path(token, cwd)
            if path:
                return f'`{path}` is a credential file: this tool would send or read it'
    return None
