#!/usr/bin/env python3
"""Post-``tcex migrate`` fixup: repair TcEx decorator imports in ``app.py``.

Runs inside step 6 of the migration driver, **after** ``tcex migrate`` and **before** the
post-step-6 ``py_compile`` checkpoint. It exists because the third-party ``tcex migrate`` CLI only
rewrites the *module-path* import form (``from tcex.decorators`` -> ``from tcex.app.decorator``,
see ``tcex-cli.md``). A TcEx 2 app that imports decorators from the **top-level package** --
``from tcex import OnException, OnSuccess, ReadArg`` -- has no rule, so ``tcex migrate`` emits a
**truncated, syntactically-invalid** line (e.g. ``from tcex.app import``) that fails ``py_compile``
and dead-ends the driver with an unhelpful "dangling import" message.

What this script does (operating on ``app.py``):

* Recovers the decorators actually in use by scanning ``@Decorator`` usages (the truncated import
  line has already lost its names, so usages -- not the line -- are the source of truth).
* Partitions them against the **translatable** set that TcEx 4 still ships at
  ``tcex.app.decorator`` -- ``Benchmark, Debug, FailOnOutput, OnException, OnSuccess, Output``
  (hardcoded; see ``tcex/app/decorator/__init__.py`` -- we do NOT import ``tcex`` here because it
  may not be importable mid-migration).
* Rewrites the mangled ``from tcex[.app] import ...`` line to
  ``from tcex.app.decorator import <translatable, sorted>`` -- or removes it entirely when no
  translatable decorator remains (never leaves an empty ``from ... import``).
* **Flags the unmappable decorators** (``ReadArg`` and friends -- no TcEx 4 equivalent) in the
  report and the JSON payload, then **exits 0** so the driver continues. ``py_compile`` is a
  syntax-only gate, so the repaired (valid) import lets the mechanical phase finish; removing the
  unmappable decorators and re-expressing their behavior as Pydantic input access is **step-10**
  judgment work, surfaced by the step-10 audit. Halting here would strand every decorator-based app.

Idempotent: a second run finds a valid ``from tcex.app.decorator import ...`` that already covers
the translatable decorators in use and makes no change.

Scope: single-line ``from ... import`` statements in ``app.py`` (the only place decorators live in
practice). Parenthesized multi-line imports and decorators in other modules are out of scope; add
support if a real app needs it (this suite is meant to evolve).

SAFETY: preview by default; writes only with ``--apply``.

Usage:
    .venv/bin/python <plugin root>/skills/migrate-to-v4/tcex_fix_decorator_imports.py [OPTIONS]

This script imports the shared reporter from ``scripts/skill_io.py`` at the plugin root (do not delete it).
"""

from __future__ import annotations

# standard library
import re
import sys
from pathlib import Path
from typing import Annotated

import typer

# Shared helper lives in <plugin root>/scripts — see scripts/README.md (do not delete).
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from skill_io import OutputMode, Reporter

APP_PY = 'app.py'

# Decorators TcEx 4 still ships at tcex.app.decorator (source: tcex/app/decorator/__init__.py).
TRANSLATABLE: frozenset[str] = frozenset(
    {'Benchmark', 'Debug', 'FailOnOutput', 'OnException', 'OnSuccess', 'Output'}
)
# TcEx 2-only decorators with no TcEx 4 equivalent — removal + re-expression is step-10 work.
KNOWN_UNMAPPABLE: frozenset[str] = frozenset(
    {'ReadArg', 'IterateOnArg', 'OnAssign', 'WriteOutput', 'FailOnError', 'FailOnOutputArg'}
)
DECORATOR_UNIVERSE: frozenset[str] = TRANSLATABLE | KNOWN_UNMAPPABLE

# A mangled/decorator import from the top-level package: `from tcex import ...` or
# `from tcex.app import ...` (the form `tcex migrate` leaves, possibly with an empty list).
_IMPORT_RE = re.compile(r'^([ \t]*)from[ \t]+tcex(?:\.app)?[ \t]+import[ \t]*(.*)$')
# An already-correct decorator-module import.
_GOOD_IMPORT_RE = re.compile(r'^[ \t]*from[ \t]+tcex\.app\.decorator[ \t]+import[ \t]*(.*)$')
# A decorator usage line: `@Name` / `@Name(...)`, optionally indented.
_DECORATOR_USE_RE = re.compile(r'^[ \t]*@([A-Za-z_]\w*)', re.MULTILINE)


def _parse_names(clause: str) -> list[str]:
    """Split an import clause into names (handles surrounding parens and an empty clause)."""
    clause = clause.strip().strip('()').strip()
    if not clause:
        return []
    return [name.strip() for name in clause.split(',') if name.strip()]


class _Scan:
    """Result of scanning ``app.py`` lines for decorator imports."""

    def __init__(self) -> None:
        self.mangled_idx: list[int] = []  # indices of mangled `from tcex[.app] import` lines
        self.imported: set[str] = set()  # decorator names recovered from those lines
        self.good_idx: int | None = None  # index of an existing `from tcex.app.decorator import`
        self.good_names: list[str] = []  # names on that good line


def _scan_import_lines(lines: list[str]) -> _Scan:
    """Locate the decorator-import lines (mangled and already-correct) in ``lines``."""
    scan = _Scan()
    for i, line in enumerate(lines):
        good = _GOOD_IMPORT_RE.match(line)
        if good is not None:
            scan.good_idx = i
            scan.good_names = _parse_names(good.group(1))
            continue
        match = _IMPORT_RE.match(line)
        if match is None:
            continue
        names = _parse_names(match.group(2))
        # Only touch a top-level tcex import whose names are all decorators (or an empty/truncated
        # list). A line like `from tcex import TcEx` is left untouched.
        if names and not set(names) <= DECORATOR_UNIVERSE:
            continue
        scan.mangled_idx.append(i)
        scan.imported |= set(names)
    return scan


def analyze(text: str) -> tuple[str, list[str], list[str]]:
    """Repair decorator imports in ``text``.

    Returns ``(new_text, translatable_used, unmappable_used)``. ``new_text == text`` when there is
    nothing to repair.
    """
    lines = text.split('\n')
    used = {m.group(1) for m in _DECORATOR_USE_RE.finditer(text)} & DECORATOR_UNIVERSE

    scan = _scan_import_lines(lines)
    mangled_idx, imported = scan.mangled_idx, scan.imported
    good_idx, good_names = scan.good_idx, scan.good_names

    all_decorators = used | (imported & DECORATOR_UNIVERSE)
    translatable_used = sorted(all_decorators & TRANSLATABLE)
    unmappable_used = sorted(all_decorators - TRANSLATABLE)

    repaired = (
        f'from tcex.app.decorator import {", ".join(translatable_used)}'
        if translatable_used
        else None
    )
    insert_at = mangled_idx[0] if mangled_idx else None
    drop = set(mangled_idx)

    replacement_for_good: str | None = None
    if good_idx is not None:
        merged = sorted(set(good_names) | set(translatable_used))
        replacement_for_good = (
            f'from tcex.app.decorator import {", ".join(merged)}' if merged else None
        )

    out: list[str] = []
    for i, line in enumerate(lines):
        if i in drop:
            # The mangled line is removed; when there is no existing good import, the repaired
            # line takes the place of the first mangled line.
            if i == insert_at and good_idx is None and repaired is not None:
                out.append(repaired)
            continue
        if i == good_idx:
            if replacement_for_good is not None:
                out.append(replacement_for_good)
            continue
        out.append(line)

    return '\n'.join(out), translatable_used, unmappable_used


def fix(app_dir: Path, *, apply: bool, reporter: Reporter) -> tuple[int, dict]:
    """Repair decorator imports in ``app.py``.

    Args:
        app_dir: Root directory of the app.
        apply: When True, write the change; when False, preview it (default).
        reporter: Reporter for human/progress output.

    Returns:
        A ``(exit_code, summary)`` pair; ``summary`` records the repair and any flagged decorators.
    """
    app_py = app_dir / APP_PY
    summary: dict = {'repaired': False, 'translatable': [], 'unmappable': []}
    if not app_py.is_file():
        reporter.info(f'{APP_PY} not found in {app_dir}; nothing to fix.')
        return 0, summary

    original = app_py.read_text(encoding='utf-8')
    new_text, translatable_used, unmappable_used = analyze(original)
    summary['translatable'] = translatable_used
    summary['unmappable'] = unmappable_used

    if unmappable_used:
        reporter.warning(
            'Decorator(s) with no TcEx 4 equivalent remain (remove + re-express in step-10): '
            f'{", ".join(unmappable_used)}.'
        )

    if new_text == original:
        reporter.info('decorator imports already correct -- no change.')
        return 0, summary

    summary['repaired'] = True
    verb = 'Repaired' if apply else 'Would repair'
    if translatable_used:
        reporter.step(f'{verb} decorator import:')
        reporter.info(f'  from tcex.app.decorator import {", ".join(translatable_used)}')
    else:
        reporter.step(f'{verb} decorator import: removed (no translatable decorator in use).')

    if not apply:
        reporter.info('preview only - pass --apply to write the change.')
        return 0, summary

    app_py.write_text(new_text, encoding='utf-8')
    reporter.success(f'written {APP_PY}')
    return 0, summary


app = typer.Typer(add_completion=False, help=__doc__)


@app.command()
def main(
    app_dir: Annotated[
        Path | None, typer.Option('--app-dir', help='Root directory of the app (default: cwd).')
    ] = None,
    apply: Annotated[
        bool, typer.Option('--apply', help='Write the change (default: preview only).')
    ] = False,
    output: Annotated[
        OutputMode,
        typer.Option('--output', case_sensitive=False, help='Output mode for the report.'),
    ] = OutputMode.AUTO,
) -> None:
    """Repair TcEx decorator imports in app.py after tcex migrate (preview unless --apply)."""
    resolved = (app_dir or Path.cwd()).resolve()
    if not resolved.is_dir():
        typer.echo(f'Error: --app-dir {resolved} is not a directory.', err=True)
        raise typer.Exit(1)

    reporter = Reporter.from_mode(output)
    exit_code, summary = fix(resolved, apply=apply, reporter=reporter)
    payload = {'app_dir': str(resolved), 'applied': apply, **summary}
    reporter.emit_result(payload, exit_code=exit_code)


if __name__ == '__main__':
    app()
