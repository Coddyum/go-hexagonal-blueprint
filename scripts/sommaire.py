#!/usr/bin/env python3
"""sommaire.py — the // SOMMAIRE block of the Go files: read, checked, line numbers resynchronised.

Rule: .claude/rules/file-sommaire.md. One parser for every tool that reads the block, so the check, the
resynchronisation and the post-edit reminder always agree on what a row names.

    python3 scripts/sommaire.py check [file...]   every row names a real declaration, at its real line, in
                                                 file order, with a description; exit 2 on the first
                                                 problem file (hook-friendly). No file → every .go of the repo.
    python3 scripts/sommaire.py sync  [file...]   rewrites the « Ligne » column and the row order from the
                                                 declarations, matched BY NAME. A file whose rows and
                                                 declarations do not pair up one to one is left untouched
                                                 and reported (exit 1): a guessed number is worse than a
                                                 stale one.
    python3 scripts/sommaire.py postedit [--stderr]
                                                 the PostToolUse hook (payload on stdin): resyncs the edited
                                                 file's numbers and order, checks it (exit 2 with the
                                                 problems on stderr), and quotes the description of every
                                                 declaration the edit changed, so it is re-read and
                                                 rewritten if it no longer holds — as additional context
                                                 (JSON on stdout), or on stderr with --stderr (an earlier
                                                 step of the hook already failed).
    python3 scripts/sommaire.py postedit-patch   the same for Codex (.codex/hooks/verify-go-build.sh): the
                                                 payload is an apply_patch, every .go it adds or updates
                                                 is resynced, checked and its touched descriptions quoted.

A declaration is a line starting with `func ` or `type ` at column 0. A method is named `Type.Method`
(the receiver's type, never its variable). A `type (` group is one declaration; its row may name any
type of the group.
"""

from __future__ import annotations

import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

MARKER = "// SOMMAIRE (lire en premier, sauter directement au bon passage)"
HEADER = ("Élément", "Résumé", "Ligne")
# The bigger the declaration, the more its description may say: 80 characters up to 10 lines, 160 up
# to 30, 320 above. Measured on a real ~460-file Go back-end: half the declarations are 9 lines or
# fewer, 95 % under 33, and 99 % of the descriptions held in 80 characters.
DESCRIPTION_LIMITS = ((10, 80), (30, 160))  # (up to this many lines, at most this many characters)
LARGE_DESCRIPTION = 320

FUNC = re.compile(r"^func\s*(?:\(\s*(?:\w+\s+)?\*?\s*(\w+)(?:\[[^\]]*\])?\s*\)\s*)?(\w+)")
TYPE = re.compile(r"^type\s+(\w+)")
TYPE_GROUP = re.compile(r"^type\s*\(\s*$")
GROUP_MEMBER = re.compile(r"^\t(\w+)")
END = re.compile(r"^// ={3,}\s*$")
SEPARATOR = re.compile(r"^// \|[-:| ]+\|\s*$")
ROW = re.compile(r"^// \|")
PATCH_FILE = re.compile(r"^\*\*\* (Add|Update) File: (.+)$")  # Codex apply_patch

ROOT = Path(__file__).resolve().parent.parent
# Folders never walked when no file is given: not the project's own Go code.
SKIPPED_DIRS = frozenset({".git", "vendor", "node_modules", ".claude"})


@dataclass
class Decl:
    names: tuple[str, ...]  # one name, or every type of a `type (` group
    line: int  # 1-based
    end: int  # 1-based, last line of the declaration

    @property
    def name(self) -> str:
        return self.names[0]

    @property
    def size(self) -> int:
        return self.end - self.line + 1

    @property
    def description_limit(self) -> int:
        return next((chars for lines, chars in DESCRIPTION_LIMITS if self.size <= lines), LARGE_DESCRIPTION)


@dataclass
class Row:
    index: int  # 0-based line index in the file
    name: str
    description: str
    line: str


@dataclass
class Block:
    start: int  # 0-based index of the marker
    end: int | None  # 0-based index of the `// ====` line
    rows: list[Row] = field(default_factory=list)
    malformed: list[str] = field(default_factory=list)


def is_excluded(path: Path) -> bool:
    text = str(path)
    if "internal/database/" in text or path.name.endswith("_test.go"):
        return True
    try:
        head = path.read_text(encoding="utf-8").splitlines()[:3]
    except (OSError, UnicodeDecodeError):
        return True
    return any("Code generated" in line and "DO NOT EDIT" in line for line in head)


def declaration_end(lines: list[str], start: int) -> int:
    """Last 1-based line of the declaration opening at 0-based index `start`."""
    first = lines[start]
    opened = first.count("{") > first.count("}")
    if TYPE_GROUP.match(first):
        closer = ")"
    elif opened or (first.startswith("func ") and "{" not in first):  # a body, or a signature on several lines
        closer = "}"
    else:
        return start + 1  # `type X int`, `type X struct{}`, a one-line func
    for i in range(start + 1, len(lines)):
        if lines[i].startswith(closer):
            return i + 1
    return len(lines)


def declarations(lines: list[str]) -> list[Decl]:
    found = []
    for i, line in enumerate(lines):
        if TYPE_GROUP.match(line):
            end = declaration_end(lines, i)
            members = tuple(
                m.group(1) for m in (GROUP_MEMBER.match(x) for x in lines[i + 1 : end - 1]) if m
            )
            found.append(Decl(members or ("(",), i + 1, end))
            continue
        match = FUNC.match(line)
        if match:
            receiver, name = match.groups()
            found.append(Decl((f"{receiver}.{name}" if receiver else name,), i + 1, declaration_end(lines, i)))
            continue
        match = TYPE.match(line)
        if match:
            found.append(Decl((match.group(1),), i + 1, declaration_end(lines, i)))
    return found


def parse_block(lines: list[str]) -> Block | None:
    if MARKER not in lines:
        return None
    start = lines.index(MARKER)
    end = next((i for i in range(start + 1, len(lines)) if END.match(lines[i])), None)
    block = Block(start, end)
    for i in range(start + 1, end if end is not None else len(lines)):
        line = lines[i]
        if not ROW.match(line) or SEPARATOR.match(line):
            continue
        body = line[3:].strip()
        if not body.endswith("|"):
            block.malformed.append(line)
            continue
        cells = [c.strip() for c in body[1:-1].split("|")]
        if cells[0] == HEADER[0]:
            continue
        if len(cells) != 3:
            block.malformed.append(line)
            continue
        block.rows.append(Row(i, cells[0].strip("`"), cells[1], cells[2]))
    return block


def problems(path: Path) -> list[str]:
    """Everything wrong with one file's block, as messages a reader can act on without the code."""
    lines = path.read_text(encoding="utf-8").splitlines()
    decls = declarations(lines)
    block = parse_block(lines)
    if block is None:
        return [f"SOMMAIRE manquant ({len(decls)} déclarations)"] if len(decls) >= 2 else []
    if len(decls) < 2:
        return [f"SOMMAIRE en trop ({len(decls)} déclaration) : retirer le bloc"]

    found = []
    package = next((i for i, line in enumerate(lines) if line.startswith("package ")), -1)
    if any(line.strip() for line in lines[package + 1 : block.start]):
        found.append("le bloc doit suivre directement la ligne `package`")
    if block.end is None:
        found.append("fin du bloc introuvable (ligne `// ====…`)")
    for line in block.malformed:
        found.append(f"ligne mal formée, il faut trois cellules (élément, résumé, ligne) : {line.strip()}")
    if not has_header(lines, block):
        found.append("le tableau doit commencer par son en-tête (Élément, Résumé, Ligne) et sa ligne de tirets")

    by_name = {name: decl for decl in decls for name in decl.names}
    seen: dict[int, str] = {}
    previous = 0
    for row in block.rows:
        decl = by_name.get(row.name)
        if decl is None:
            found.append(f"« {row.name} » ne nomme aucune déclaration du fichier (une méthode s'écrit Type.Méthode)")
            continue
        if decl.line in seen:
            found.append(f"« {row.name} » a deux lignes (déjà décrit par « {seen[decl.line]} »)")
            continue
        seen[decl.line] = row.name
        if row.line != str(decl.line):
            found.append(f"« {row.name} » : le sommaire dit ligne {row.line}, la déclaration est ligne {decl.line}")
        if decl.line < previous:
            found.append(f"« {row.name} » (ligne {decl.line}) est rangé après une déclaration plus bas : l'ordre du tableau suit le fichier")
        previous = max(previous, decl.line)
        if not row.description or row.description == row.name:
            found.append(f"« {row.name} » : description vide")
        elif len(row.description) > decl.description_limit:
            found.append(
                f"« {row.name} » : description de {len(row.description)} caractères "
                f"(au plus {decl.description_limit} pour une déclaration de {decl.size} lignes)"
            )
    for decl in decls:
        if decl.line not in seen:
            found.append(f"« {decl.name} » (ligne {decl.line}) n'a pas de ligne dans le sommaire")
    return found


def render(rows: list[tuple[str, str, str]]) -> list[str]:
    widths = [max(len(HEADER[k]), *(len(r[k]) for r in rows)) for k in range(3)]

    def line(cells):
        return "// | " + " | ".join(c.ljust(w) for c, w in zip(cells, widths)) + " |"

    return [line(HEADER), "// |" + "|".join("-" * (w + 2) for w in widths) + "|", *(line(r) for r in rows)]


def table_lines(lines: list[str], block: Block) -> list[int]:
    end = block.end if block.end is not None else len(lines)
    return [i for i in range(block.start + 1, end) if ROW.match(lines[i])]


def has_header(lines: list[str], block: Block) -> bool:
    """The table opens on its header then its separator, and holds nothing but rows after them."""
    indexes = table_lines(lines, block)
    return (
        len(indexes) == len(block.rows) + len(block.malformed) + 2
        and indexes == list(range(indexes[0], indexes[0] + len(indexes)))
        and HEADER[0] in lines[indexes[0]]
        and bool(SEPARATOR.match(lines[indexes[1]]))
    )


def write_atomically(path: Path, text: str) -> None:
    """Never a half-written file: the checkpoint hook may `git add` it at the same moment."""
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(temporary, path.stat().st_mode & 0o777)
    os.replace(temporary, path)


def sync(path: Path) -> tuple[bool, str | None]:
    """Rewrites the line numbers and the row order. Returns (rewritten, problem message or None)."""
    lines = path.read_text(encoding="utf-8").splitlines()
    block = parse_block(lines)
    if block is None:
        return False, None
    if block.end is None or block.malformed or not block.rows or not has_header(lines, block):
        return False, "bloc mal formé, à corriger à la main"
    decls = declarations(lines)
    by_name = {name: decl for decl in decls for name in decl.names}
    unknown = [row.name for row in block.rows if row.name not in by_name]
    paired = {by_name[row.name].line for row in block.rows if row.name in by_name}
    orphans = [d.name for d in decls if d.line not in paired]
    if unknown or orphans or len(paired) != len(block.rows):
        detail = "; ".join(
            part
            for part in (
                unknown and "sans déclaration : " + ", ".join(unknown),
                orphans and "sans ligne : " + ", ".join(orphans),
                len(paired) != len(block.rows) and "une déclaration décrite deux fois",
            )
            if part
        )
        return False, f"lignes et déclarations ne se répondent pas une à une ({detail}) : rien écrit, à corriger à la main"

    # The block keeps its height (one row per declaration, before and after), so the numbers read
    # in the current file are the final ones.
    rows = sorted(block.rows, key=lambda row: by_name[row.name].line)
    wanted = [(row.name, row.description, str(by_name[row.name].line)) for row in rows]
    if wanted == [(row.name, row.description, row.line) for row in block.rows]:
        return False, None  # right already: its alignment is left as it is
    indexes = table_lines(lines, block)
    lines[indexes[0] : indexes[-1] + 1] = render(wanted)
    write_atomically(path, "\n".join(lines) + "\n")
    return True, None


def targets(argv: list[str]) -> list[Path]:
    if argv:
        return [Path(a) for a in argv if a.endswith(".go") and Path(a).is_file()]
    found: list[Path] = []
    for folder, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIPPED_DIRS]
        found += [Path(folder) / f for f in files if f.endswith(".go")]
    return sorted(found)


def display(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT))
    except ValueError:
        return str(path)


def report(path: Path, found: list[str], hint: str) -> list[str]:
    return [f"SOMMAIRE faux : {display(path)}", *(f"    - {message}" for message in found), f"    → {hint}"]


def cmd_check(argv: list[str]) -> int:
    status = 0
    for path in targets(argv):
        if is_excluded(path):
            continue
        found = problems(path)
        if found:
            status = 2
            hint = f"./scripts/sync-sommaire-lines.sh {display(path)} pour les numéros et l'ordre ; le reste à la main (skill sommaire)"
            print("\n".join(report(path, found, hint)))
    if status == 0:
        print("check-sommaire: OK")
    return status


def cmd_sync(argv: list[str]) -> int:
    failed = 0
    for path in targets(argv):
        if is_excluded(path):
            continue
        rewritten, problem = sync(path)
        if rewritten:
            print(f"sommaire resynchronisé : {display(path)}")
        if problem:
            failed = 1
            print(f"{display(path)} : {problem}", file=sys.stderr)
    return failed


def changed_lines(payload: dict, lines: list[str]) -> set[int]:
    """1-based lines of the edited file that the tool call wrote."""
    response = payload.get("tool_response")
    patch = response.get("structuredPatch") if isinstance(response, dict) else None
    touched: set[int] = set()
    if patch:
        for hunk in patch:
            new_line = hunk.get("newStart", 1)
            for text in hunk.get("lines", []):
                if text.startswith("+"):
                    touched.add(new_line)
                    new_line += 1
                elif text.startswith("-"):
                    touched.add(new_line)  # a deletion touches the line now standing in its place
                else:
                    new_line += 1
        if touched:
            return touched
    new = (payload.get("tool_input") or {}).get("new_string")
    if new:
        text = "\n".join(lines)
        at = text.find(new)
        while at != -1:
            first = text.count("\n", 0, at) + 1
            touched.update(range(first, first + new.count("\n") + 1))
            at = text.find(new, at + max(len(new), 1))
    return touched


def reminders(payload: dict, path: Path, touched: set[int] | None = None) -> list[str]:
    """The description of each declaration the edit changed, unless the same edit rewrote its row."""
    response = payload.get("tool_response")
    if isinstance(response, dict) and response.get("type") == "create":
        return []  # a new file is written with its block, in the same call
    lines = path.read_text(encoding="utf-8").splitlines()
    block = parse_block(lines)
    if block is None or block.end is None:
        return []
    if touched is None:
        touched = changed_lines(payload, lines)
    rewritten = {row.name for row in block.rows if row.index + 1 in touched}
    described = {row.name: row for row in block.rows}
    found = []
    for decl in declarations(lines):
        if not any(decl.line <= n <= decl.end for n in touched):
            continue
        row = next((described[n] for n in decl.names if n in described), None)
        if row is not None and row.name not in rewritten:
            found.append(f"- « {row.name} » (ligne {decl.line}, au plus {decl.description_limit} caractères) : « {row.description} »")
    if not found:
        return []
    return [
        f"SOMMAIRE de {display(path)} : tu viens de modifier ces déclarations. Relis leur description contre le code ;",
        "si elle n'est plus exacte mot pour mot, réécris-la maintenant (file-sommaire.md).",
        *found,
    ]


def cmd_postedit(argv: list[str]) -> int:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    file_path = (payload.get("tool_input") or {}).get("file_path", "") if isinstance(payload, dict) else ""
    path = Path(file_path)
    if not file_path.endswith(".go") or not path.is_file() or is_excluded(path):
        return 0
    # Read before the resync: it may reorder the rows, and the edit's lines point at the file as written.
    notes = reminders(payload, path)
    # Line numbers and order are bookkeeping, fixed here by name; what needs judgement blocks below.
    rewritten, _ = sync(path)
    if rewritten:
        notes.insert(0, f"Numéros de ligne et ordre du SOMMAIRE de {display(path)} recalés d'office : relis le fichier avant ta prochaine Edit.")
    found = problems(path)
    if found:
        hint = "à corriger à la main (skill sommaire) ; numéros et ordre se recalent d'office à l'édition suivante"
        print("\n".join(report(path, found, hint) + notes), file=sys.stderr)
        return 2
    if not notes:
        return 0
    message = "\n".join(notes)
    if "--stderr" in argv:
        print(message, file=sys.stderr)
    else:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": message}}, ensure_ascii=False))
    return 0


def patch_files(patch: str) -> list[tuple[str, str, list[str]]]:
    """(kind, path, added chunks) of each file a Codex apply_patch adds or updates. A chunk is a run of
    consecutive « + » lines, joined: what Claude's Edit calls new_string."""
    files: list[tuple[str, str, list[str]]] = []
    chunk: list[str] = []

    def close_chunk() -> None:
        if chunk and files:
            files[-1][2].append("\n".join(chunk))
        chunk.clear()

    for line in patch.splitlines():
        header = PATCH_FILE.match(line)
        if header or line.startswith("*** "):
            close_chunk()
            if header:
                files.append((header.group(1), header.group(2).strip(), []))
            elif line.startswith("*** Move to: ") and files:
                kind, _, chunks = files[-1]
                files[-1] = (kind, line.removeprefix("*** Move to: ").strip(), chunks)
        elif line.startswith("+"):
            chunk.append(line[1:])
        else:
            close_chunk()
    close_chunk()
    return files


def cmd_postedit_patch(argv: list[str]) -> int:
    """Codex's PostToolUse on apply_patch: the same as postedit, for every .go file the patch adds or updates."""
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    if not isinstance(payload, dict):
        return 0
    patch = (payload.get("tool_input") or {}).get("command", "")
    base = Path(payload.get("cwd") or ROOT)
    found_lines: list[str] = []
    notes: list[str] = []
    for kind, name, chunks in patch_files(patch if isinstance(patch, str) else ""):
        path = Path(name) if Path(name).is_absolute() else base / name
        if not name.endswith(".go") or not path.is_file() or is_excluded(path):
            continue
        if kind == "Update":
            lines = path.read_text(encoding="utf-8").splitlines()
            touched = set().union(*(changed_lines({"tool_input": {"new_string": c}}, lines) for c in chunks))
            notes += reminders({}, path, touched)
        if sync(path)[0]:
            notes.insert(0, f"Numéros de ligne et ordre du SOMMAIRE de {display(path)} recalés d'office : relis le fichier.")
        found = problems(path)
        if found:
            found_lines += report(path, found, "à corriger à la main (skill sommaire)")
    if found_lines:
        print("\n".join(found_lines + notes), file=sys.stderr)
        return 2
    if notes:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "\n".join(notes)}}, ensure_ascii=False))
    return 0


def main() -> int:
    commands = {"check": cmd_check, "sync": cmd_sync, "postedit": cmd_postedit, "postedit-patch": cmd_postedit_patch}
    if len(sys.argv) < 2 or sys.argv[1] not in commands:
        print(__doc__, file=sys.stderr)
        return 64
    return commands[sys.argv[1]](sys.argv[2:])


if __name__ == "__main__":
    sys.exit(main())
