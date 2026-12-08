"""The values of the project's env files, held in memory to recognise one inside text: a command, a
file being written, what a tool sent back. Only the KEY and its file ever leave this module.
"""

import os
import urllib.parse

from .secretfiles import key_is_secret, parse_env, project_env_files, read_text

MIN_LENGTH = 8
MIN_PASSWORD_LENGTH = 6


def known_values(root):
    """[(needle, KEY, file relative to root)] for every secret-looking KEY of the project's env files."""
    found = []
    for path in project_env_files(root):
        try:
            text = read_text(path)
        except OSError:
            continue
        relative = os.path.relpath(path, root)
        for key, value in parse_env(text):
            if key_is_secret(key):
                found.extend((needle, key, relative) for needle in _needles(value))
    return found


def _needles(value):
    """The value, and for a connection string its password alone: tools often print the URL with the
    user and host but the password is what matters."""
    needles = [value] if len(value) >= MIN_LENGTH else []
    if '://' in value:
        try:
            password = urllib.parse.urlsplit(value).password
        except ValueError:
            password = None
        if password and len(password) >= MIN_PASSWORD_LENGTH:
            needles.extend({password, urllib.parse.unquote(password)})
    return needles


def leaked_keys(texts, values):
    """[(KEY, file)] whose value appears in any of `texts`. Never the value itself."""
    hits = []
    for text in texts:
        for needle, key, path in values:
            if needle in text and (key, path) not in hits:
                hits.append((key, path))
    return hits


def strings_in(value, depth=0):
    """Every string inside a tool input or output, whatever its shape."""
    if depth > 8:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [text for key, item in value.items() for text in strings_in(key, depth + 1) + strings_in(item, depth + 1)]
    if isinstance(value, (list, tuple)):
        return [text for item in value for text in strings_in(item, depth + 1)]
    return []


def describe(hits):
    return ', '.join(f'{key} ({path})' for key, path in hits)
