"""Shell text read the way a guard needs it: here-document bodies set aside, statements, words with
their quoting, brace expansion, the program a statement really runs.

Not a shell parser. Where it is unsure it splits more, never less: `(` and backticks end a statement, so
the body of `$( … )` comes out as a statement of its own and is held to every rule.
"""

import codecs
import os
import re

HEREDOC = re.compile(r"(?<!<)<<-?\s*(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\1")
ANSI_C = re.compile(r"\$'((?:[^'\\]|\\.)*)'")
ASSIGNMENT = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*=')
GLOB_CHARS = frozenset('*?[')
# Words that only lead to the real program: `sudo cat x` runs cat.
WRAPPERS = frozenset(['sudo', 'doas', 'command', 'builtin', 'exec', 'nohup', 'time', 'nice', 'caffeinate',
                      'stdbuf', 'unbuffer', 'chronic', 'noglob', '{', '}', '!', 'then', 'do', 'else', 'elif',
                      'if', 'while', 'until'])
WRAPPER_VALUE_FLAGS = frozenset(['-u', '-g', '-C', '-D', '-h', '-p', '-r', '-t', '-U', '-n'])
ENV_VALUE_FLAGS = frozenset(['-u', '--unset', '-C', '--chdir', '-S', '--split-string', '-P'])


class Word:
    """One shell word with its quotes removed. `glob` is True when an unquoted * ? [ took part."""
    __slots__ = ('text', 'glob')

    def __init__(self, text, glob):
        self.text = text
        self.glob = glob


class Statement:
    """One simple command. `pipeline` groups statements joined by `|`; `substitution` marks one that
    holds a `$( … )` or backticks; `redirect` one with < or >."""
    __slots__ = ('words', 'pipeline', 'redirect', 'substitution')

    def __init__(self, pipeline):
        self.words = []
        self.pipeline = pipeline
        self.redirect = False
        self.substitution = False


def decode_ansi_c(text):
    """`$'\\x2eenv'` becomes `'.env'`: the shell decodes it before any program sees it."""
    def decoded(match):
        try:
            value = codecs.decode(match.group(1), 'unicode_escape')
        except (UnicodeDecodeError, ValueError):
            value = match.group(1)
        return "'" + value.replace("'", '') + "'"
    return ANSI_C.sub(decoded, text)


def split_heredocs(text):
    """(text without here-document bodies, [(line that opened it, body)]). A body is data for the
    program reading it, so it is judged by what that program is, not as shell text."""
    kept, bodies, pending, current = [], [], [], None
    for line in text.split('\n'):
        if current is not None:
            delimiter, dash, opener, body = current
            if (line.lstrip('\t') if dash else line).strip() == delimiter:
                bodies.append((opener, '\n'.join(body)))
                current = pending.pop(0) if pending else None
            else:
                body.append(line)
            continue
        kept.append(line)
        for match in HEREDOC.finditer(line):
            pending.append((match.group(2), match.group(0).startswith('<<-'), line, []))
        if pending:
            current = pending.pop(0)
    if current is not None:
        bodies.append((current[2], '\n'.join(current[3])))
    return '\n'.join(kept), bodies


class _Reader:
    """The character walk behind `statements`."""

    def __init__(self, text):
        self.text, self.index, self.quote = text, 0, None
        self.buffer, self.glob, self.in_word = [], False, False
        self.pipeline = 0
        self.current = Statement(0)
        self.done = []

    def close_word(self):
        if self.in_word:
            self.current.words.append(Word(''.join(self.buffer), self.glob))
        self.buffer, self.glob, self.in_word = [], False, False

    def close_statement(self, same_pipeline):
        self.close_word()
        if self.current.words:
            self.done.append(self.current)
        if not same_pipeline:
            self.pipeline += 1
        self.current = Statement(self.pipeline)

    def add(self, char):
        self.buffer.append(char)
        self.in_word = True


def statements(text):
    """Split shell text (here-document bodies already removed) into statements of words."""
    reader = _Reader(text)
    while reader.index < len(text):
        _step(reader)
    reader.close_statement(False)
    return reader.done


def _step(reader):
    text, i = reader.text, reader.index
    char = text[i]
    if reader.quote:
        reader.index = _in_quotes(reader, char, i)
        return
    if char == '\\':
        if i + 1 < len(text) and text[i + 1] != '\n':
            reader.add(text[i + 1])
        reader.index = i + 2
        return
    if char in '\'"':
        reader.quote, reader.in_word, reader.index = char, True, i + 1
        return
    reader.index = _outside_quotes(reader, char, i)


def _in_quotes(reader, char, i):
    text = reader.text
    if char == reader.quote:
        reader.quote = None
    elif reader.quote == '"' and char == '\\' and i + 1 < len(text) and text[i + 1] in '"\\$`':
        reader.add(text[i + 1])
        return i + 2
    elif reader.quote == '"' and char == '`':
        reader.current.substitution = True
        reader.add(char)
    else:
        reader.add(char)
    return i + 1


def _outside_quotes(reader, char, i):
    text = reader.text
    if char in ' \t\r':
        reader.close_word()
        return i + 1
    if char in '<>':
        reader.close_word()
        reader.current.redirect = True
        i += 1
        while i < len(text) and text[i] in '<>&|':
            i += 1
        return i
    if char in '()`':
        if char in '(`' and (char == '`' or (i > 0 and text[i - 1] == '$')):
            reader.current.substitution = True
        reader.close_statement(False)
        return i + 1
    if char in ';&|\n':
        operator = text[i:i + 2] if text[i:i + 2] in ('&&', '||', '|&', ';;') else char
        if operator == '&' and text[i + 1:i + 2] == '>':
            reader.close_word()
            reader.current.redirect = True
            return i + 2
        reader.close_statement(operator in ('|', '|&'))
        return i + len(operator)
    if char in GLOB_CHARS:
        reader.glob = True
    reader.add(char)
    return i + 1


def expand_braces(word, limit=64):
    """`core/{.env,x}` → ['core/.env', 'core/x']: the shell expands braces before the program runs."""
    group = _first_brace_group(word)
    if group is None:
        return [word]
    start, end, options = group
    out = []
    for option in options:
        for variant in expand_braces(word[:start] + option + word[end + 1:], limit):
            out.append(variant)
            if len(out) >= limit:
                return out
    return out


def _first_brace_group(word):
    depth, start = 0, -1
    for position, char in enumerate(word):
        if char == '{':
            if depth == 0:
                start = position
            depth += 1
        elif char == '}' and depth:
            depth -= 1
            if depth == 0:
                options = _split_top_level(word[start + 1:position])
                if len(options) > 1:
                    return start, position, options
    return None


def _split_top_level(inner):
    parts, depth, current = [], 0, []
    for char in inner:
        if char == ',' and depth == 0:
            parts.append(''.join(current))
            current = []
            continue
        depth += char == '{'
        depth -= char == '}' and depth > 0
        current.append(char)
    parts.append(''.join(current))
    return parts


def command_index(words):
    """Index of the program a statement runs, past assignments and wrappers (sudo, env, timeout…).
    A bare `env` is its own program: it prints the environment. None when nothing runs."""
    i = 0
    while i < len(words):
        word = words[i].text
        name = os.path.basename(word)
        if ASSIGNMENT.match(word):
            i += 1
        elif name == 'command' and i + 1 < len(words) and words[i + 1].text in ('-v', '-V'):
            return None
        elif name in WRAPPERS:
            i = _skip_options(words, i + 1, WRAPPER_VALUE_FLAGS)
        elif name in ('timeout', 'gtimeout'):
            i = _skip_options(words, i + 1, frozenset(['-s', '--signal', '-k', '--kill-after'])) + 1
        elif name == 'env':
            following = _skip_env(words, i + 1)
            if following >= len(words):
                return i
            i = following
        else:
            return i
    return None


def _skip_options(words, i, value_flags):
    while i < len(words) and words[i].text.startswith('-'):
        i += 2 if words[i].text in value_flags else 1
    return i


def _skip_env(words, i):
    while i < len(words):
        text = words[i].text
        if text in ENV_VALUE_FLAGS:
            i += 2
        elif text.startswith('-') or ASSIGNMENT.match(text):
            i += 1
        else:
            break
    return i


def head_and_args(statement):
    """(program name, the words after it) — ('', []) when the statement runs nothing."""
    index = command_index(statement.words)
    if index is None:
        return '', []
    return os.path.basename(statement.words[index].text), statement.words[index + 1:]


def verb_path(args, length=4):
    """The leading words that are not flags: `item view x -o json` → 'item view x'."""
    out = []
    for word in args:
        if word.text.startswith('-') or len(out) >= length:
            break
        out.append(word.text)
    return ' '.join(out)
