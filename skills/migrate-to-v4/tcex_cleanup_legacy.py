#!/usr/bin/env python3
"""Step 7 of the TcEx 2/3 -> 4 migration: remove legacy build artifacts and files.

TcEx 4 no longer uses these files; leaving them confuses ``tcex deps``, packaging, and the
``run.py`` bootstrap. The delete set is **frozen**:

Loose files (app root):
    __main__.py, app_lib.py, JIRA.md, jira.md, README.html,
    requirements_dev.txt, setup.cfg

Directories (app root, top-level only):
    tcex.d/         -- legacy template-state dir
    lib_*           -- legacy dependency dirs (e.g. lib_latest, lib_3.6.15); directories only,
                       anchored at the app root, never files or nested paths.

NOT deleted: ``args.py`` -- a leftover TcEx 2/3 Args module is harmless dead code in TcEx 4 and
is surfaced by the step-10 audit for manual review rather than silently removed.

NOT handled here: ``requirements.lock`` is a dependency-resolution concern, not a legacy
artifact. It is removed by ``tcex_bump_requirements.py`` (step 8), right before ``tcex deps``,
so the new TcEx 4 versions are picked up.

SAFETY: this script is **preview by default**. It deletes only when given ``--apply``.

Usage:
    .venv/bin/python <plugin root>/skills/migrate-to-v4/tcex_cleanup_legacy.py [OPTIONS]

This script imports the shared reporter from ``scripts/skill_io.py`` at the plugin root (do not delete it).
"""

from __future__ import annotations

# standard library
import re
import shutil
import sys
from pathlib import Path
from typing import Annotated

import typer

# Shared helper lives in <plugin root>/scripts — see scripts/README.md (do not delete).
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from skill_io import OutputMode, Reporter

LEGACY_FILES: tuple[str, ...] = (
    '__main__.py',
    'app_lib.py',
    'JIRA.md',
    'jira.md',
    'README.html',
    'requirements_dev.txt',
    'setup.cfg',
)
LEGACY_DIRS: tuple[str, ...] = ('tcex.d',)
# lib_<something> at the app root: lib_latest, lib_3.6.15, etc.
LIB_DIR_RE = re.compile(r'^lib_.+$')


def _collect_targets(app_dir: Path) -> list[tuple[str, Path]]:
    """Return the ``(display_name, path)`` pairs in the frozen delete set that currently exist."""
    targets: list[tuple[str, Path]] = []

    # loose files
    for name in LEGACY_FILES:
        target = app_dir / name
        if target.is_file():
            targets.append((name, target))

    # explicit legacy dirs
    for name in LEGACY_DIRS:
        target = app_dir / name
        if target.is_dir():
            targets.append((f'{name}/', target))

    # lib_* directories at the app root only (top-level, directories only)
    for child in sorted(app_dir.iterdir()):
        if child.is_dir() and LIB_DIR_RE.match(child.name):
            targets.append((f'{child.name}/', child))

    return targets


def cleanup(app_dir: Path, *, apply: bool, reporter: Reporter) -> list[str]:
    """Remove (or list, when not applying) the frozen legacy file/directory set.

    Args:
        app_dir: Root directory of the app.
        apply: When True, delete the items; when False, only list them (dry-run).
        reporter: Reporter for human/progress output.

    Returns:
        The list of removed item names (with a trailing ``/`` for directories).
    """
    targets = _collect_targets(app_dir)
    removed: list[str] = []
    for display, path in targets:
        removed.append(display)
        if apply:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()

    verb = 'Removed' if apply else 'Would remove'
    if removed:
        for name in removed:
            reporter.info(f'  {verb}: {name}')
        reporter.success(f'{verb.lower().capitalize()} {len(removed)} legacy item(s).')
    else:
        reporter.info('No legacy files/dirs found -- nothing to remove.')

    if not apply and removed:
        reporter.info('[dry-run] re-run with --apply to delete.')
    return removed


app = typer.Typer(add_completion=False, help=__doc__)


@app.command()
def main(
    app_dir: Annotated[
        Path | None, typer.Option('--app-dir', help='Root directory of the app (default: cwd).')
    ] = None,
    apply: Annotated[
        bool, typer.Option('--apply', help='Actually delete (default is dry-run).')
    ] = False,
    output: Annotated[
        OutputMode,
        typer.Option('--output', case_sensitive=False, help='Output mode for the report.'),
    ] = OutputMode.AUTO,
) -> None:
    """Remove the frozen set of legacy TcEx 2/3 build artifacts (dry-run unless --apply)."""
    resolved = (app_dir or Path.cwd()).resolve()
    if not resolved.is_dir():
        typer.echo(f'Error: --app-dir {resolved} is not a directory.', err=True)
        raise typer.Exit(1)

    reporter = Reporter.from_mode(output)
    removed = cleanup(resolved, apply=apply, reporter=reporter)
    payload = {'app_dir': str(resolved), 'removed': removed, 'applied': apply}
    reporter.emit_result(payload, exit_code=0)


if __name__ == '__main__':
    app()
