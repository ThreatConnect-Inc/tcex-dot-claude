#!/usr/bin/env python3
"""Step 9 of the TcEx 2/3 -> 4 migration: prepare ``requirements.txt`` for ``tcex deps``.

Two edits, both run right before ``tcex deps`` (step 10) so it resolves the TcEx 4 versions:

* Pin the bare ``tcex`` requirement to ``tcex>=4.0.0,<4.1.0`` (a legacy app pins the old SDK,
  e.g. ``tcex>=2.0.0,<2.1.0``; a stale constraint would vendor TcEx 2.x into ``deps/``). Only the
  ``tcex`` line is touched; all other requirements are left untouched.
* Remove ``requirements.lock`` if present. ``tcex deps`` prefers a lock over ``requirements.txt``
  when one exists, so a surviving lock would pin the old versions. (This is not legacy cleanup --
  it is a dependency-resolution concern, which is why it lives next to ``tcex deps`` rather than
  in ``tcex_cleanup_legacy.py``.)

Idempotent. Preview by default; both edits happen only under ``--apply``.

Usage:
    .venv/bin/python <plugin root>/skills/migrate-to-v4/tcex_bump_requirements.py [OPTIONS]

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

REQUIREMENTS = 'requirements.txt'
LOCK_FILE = 'requirements.lock'
TARGET_PIN = 'tcex>=4.0.0,<4.1.0'
# match a bare "tcex" requirement line (not tcex-something), with any version spec/comment
TCEX_LINE_RE = re.compile(r'^\s*tcex(?![\w-])\s*[^\n#]*(#.*)?$', re.IGNORECASE)


def _plan_pin(req: Path, reporter: Reporter) -> tuple[str | None, list[str]]:
    """Plan the ``tcex`` pin rewrite of ``requirements.txt``.

    Returns ``(new_text, changes)`` where ``new_text`` is the rewritten file content, or None
    when the pin is already correct (nothing to write).
    """
    lines = req.read_text(encoding='utf-8').splitlines(keepends=True)
    new_lines: list[str] = []
    changes: list[str] = []
    found = False
    for line in lines:
        if TCEX_LINE_RE.match(line) and not line.lstrip().lower().startswith('tcex-'):
            found = True
            newline = '\n' if line.endswith('\n') else ''
            replacement = TARGET_PIN + newline
            if line != replacement:
                reporter.info(f'  - {line.rstrip()}')
                reporter.info(f'  + {TARGET_PIN}')
                changes.append(f'{line.rstrip()} -> {TARGET_PIN}')
            new_lines.append(replacement)
        else:
            new_lines.append(line)

    if not found:
        reporter.warning(
            f'no bare "tcex" requirement found in {REQUIREMENTS}; appending {TARGET_PIN}.'
        )
        if new_lines and not new_lines[-1].endswith('\n'):
            new_lines[-1] += '\n'
        new_lines.append(TARGET_PIN + '\n')
        changes.append(f'appended {TARGET_PIN}')

    return (''.join(new_lines) if changes else None), changes


def bump(app_dir: Path, *, apply: bool, reporter: Reporter) -> tuple[int, list[str]]:
    """Pin ``tcex`` to 4.x and remove a stale ``requirements.lock`` so ``tcex deps`` resolves fresh.

    Args:
        app_dir: Root directory of the app.
        apply: When True, make the changes; when False, preview them (default).
        reporter: Reporter for human/progress output.

    Returns:
        A ``(exit_code, changes)`` pair.
    """
    req = app_dir / REQUIREMENTS
    if not req.is_file():
        reporter.error(f'{REQUIREMENTS} not found in {app_dir}.')
        return 2, []

    new_text, changes = _plan_pin(req, reporter)

    lock = app_dir / LOCK_FILE
    remove_lock = lock.is_file()
    if remove_lock:
        reporter.info(f'  remove {LOCK_FILE} (so tcex deps resolves fresh)')
        changes.append(f'remove {LOCK_FILE}')

    if not changes:
        reporter.info(f'{REQUIREMENTS} already pins {TARGET_PIN}; no {LOCK_FILE} to remove.')
        return 0, []

    if not apply:
        reporter.info('preview only - pass --apply to make the changes.')
        return 0, changes

    if new_text is not None:
        req.write_text(new_text, encoding='utf-8')
        reporter.success(f'written {REQUIREMENTS}')
    if remove_lock:
        lock.unlink()
        reporter.success(f'removed {LOCK_FILE}')
    return 0, changes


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
    """Pin the tcex requirement to 4.x in requirements.txt for the TcEx 4 migration."""
    resolved = (app_dir or Path.cwd()).resolve()
    if not resolved.is_dir():
        typer.echo(f'Error: --app-dir {resolved} is not a directory.', err=True)
        raise typer.Exit(1)

    reporter = Reporter.from_mode(output)
    exit_code, changes = bump(resolved, apply=apply, reporter=reporter)
    payload = {'app_dir': str(resolved), 'changes': changes, 'applied': apply}
    reporter.emit_result(payload, exit_code=exit_code)


if __name__ == '__main__':
    app()
