"""Shared helper: find and remove ``# pylint:`` comments in an app's Python files.

A library, not a command (no ``__main__``). Imported by ``skills/cleanup/tcex_cleanup.py``
(removes them) and ``skills/release-check/tcex_check_release.py`` (warns). Ruff does not use
these comments, so removing them does not change what it reports. Standard library only.
"""

from __future__ import annotations

import io
import os
import re
import tokenize
from fnmatch import fnmatch
from pathlib import Path

PRAGMA = re.compile(r'#\s*pylint\s*:')
#: folders that hold no hand-written app code (hidden folders are skipped too)
SKIP_DIRS = ('build', 'deps', 'deps_tests', 'lib_*', 'local-*', 'node_modules', 'target', 'venv')


def python_files(app_dir: Path) -> list[Path]:
    """Return the app's own Python files."""
    files = []
    for root, dirs, names in os.walk(app_dir):
        dirs[:] = [
            d for d in dirs if not d.startswith('.') and not any(fnmatch(d, p) for p in SKIP_DIRS)
        ]
        files += [Path(root) / name for name in names if name.endswith('.py')]
    return sorted(files)


def strip(source: str) -> tuple[str, list[int]]:
    """Return the source without pylint comments, and the line numbers that had one.

    Only real comments are touched, never text in a string. Another pragma on the same line
    (``# noqa``, ``# type:``) is kept. Raise SyntaxError or tokenize.TokenError when the source
    cannot be tokenized.
    """
    lines = io.StringIO(source, newline='').readlines()
    tokens = tokenize.generate_tokens(io.StringIO(source, newline='').readline)
    found = []
    for token in list(tokens):
        if token.type != tokenize.COMMENT or not PRAGMA.search(token.string):
            continue
        row, col = token.start
        line = lines[row - 1]
        ending = line[len(line.rstrip('\r\n')) :]
        parts = re.split(r'(?=#)', token.string)
        kept = ''.join(part for part in parts if not PRAGMA.match(part)).rstrip()
        code = line[:col]
        if kept:
            lines[row - 1] = code + kept + ending
        elif code.strip():
            lines[row - 1] = code.rstrip() + ending
        else:
            lines[row - 1] = ''
        found.append(row)
    return ''.join(lines), found


def clean(app_dir: Path, *, apply: bool = False) -> tuple[dict[str, list[int]], list[str]]:
    """Return ({file: line numbers}, [unreadable files]); remove the comments when ``apply``."""
    found: dict[str, list[int]] = {}
    skipped = []
    for path in python_files(app_dir):
        name = path.relative_to(app_dir).as_posix()
        try:
            source = path.read_bytes().decode('utf-8')
            if not PRAGMA.search(source):
                continue
            new, rows = strip(source)
        except (OSError, SyntaxError, UnicodeDecodeError, tokenize.TokenError):
            skipped.append(name)
            continue
        if rows:
            found[name] = rows
            if apply:
                path.write_bytes(new.encode('utf-8'))
    return found, skipped
