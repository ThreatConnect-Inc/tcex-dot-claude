#!/usr/bin/env python3
"""Step 2 of the TcEx 2/3 -> 4 migration: ensure ``app_spec.yml`` exists.

``app_spec.yml`` is the TcEx 4 single source of truth. This script guarantees it is present
before later steps edit it:

1. If ``app_spec.yml`` already exists  -> no-op (idempotent).
2. Else if a legacy ``app.yaml`` / ``app.yml`` exists -> rename it to ``app_spec.yml``.
3. Else if a usable ``install.json`` exists -> run ``tcex spec-tool --app-spec --overwrite``
   (reverse-generate the spec from install.json).
4. Else -> hard error (do NOT emit a silent/empty spec).

Run BEFORE ``tcex_bump_versions.py`` so the version edits land on a real file.

Usage:
    .venv/bin/python <plugin root>/skills/migrate-to-v4/tcex_bootstrap_app_spec.py [OPTIONS]

This script imports the shared reporter from ``scripts/skill_io.py`` at the plugin root (do not delete it).
"""

from __future__ import annotations

# standard library
import subprocess
import sys
from pathlib import Path
from typing import Annotated

import typer

# Shared helper lives in <plugin root>/scripts — see scripts/README.md (do not delete).
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from skill_io import OutputMode, Reporter

APP_SPEC = 'app_spec.yml'
LEGACY_YAML = ('app.yaml', 'app.yml')
INSTALL_JSON = 'install.json'


def bootstrap(app_dir: Path, *, apply: bool, reporter: Reporter) -> tuple[int, str]:
    """Ensure app_spec.yml exists.

    Args:
        app_dir: Root directory of the app.
        apply: When True, perform the action; when False, preview it (default).
        reporter: Reporter for human/progress output.

    Returns:
        A ``(exit_code, action)`` pair; ``exit_code`` is 0 on success, non-zero on hard error.
    """
    spec = app_dir / APP_SPEC
    if spec.is_file():
        reporter.info(f'{APP_SPEC} already exists -> nothing to do.')
        return 0, 'skip'

    for name in LEGACY_YAML:
        legacy = app_dir / name
        if legacy.is_file():
            reporter.step(f'would rename {name} -> {APP_SPEC}')
            if apply:
                legacy.rename(spec)
            else:
                reporter.info('preview only - pass --apply to perform the rename.')
            return 0, 'rename'

    install = app_dir / INSTALL_JSON
    if install.is_file():
        cmd = ['tcex', 'spec-tool', '--app-spec', '--overwrite']
        reporter.step(
            f'would run {" ".join(cmd)}  (reverse-generate {APP_SPEC} from {INSTALL_JSON})'
        )
        if not apply:
            reporter.info('preview only - pass --apply to run spec-tool.')
            return 0, 'spec-tool'
        result = subprocess.run(cmd, cwd=app_dir, check=False)
        if result.returncode != 0:
            reporter.error(f'tcex spec-tool --app-spec exited {result.returncode}')
        return result.returncode, 'spec-tool'

    reporter.error(
        f'cannot bootstrap {APP_SPEC}: no {APP_SPEC}, no legacy '
        f'{"/".join(LEGACY_YAML)}, and no {INSTALL_JSON} found in {app_dir}.'
    )
    return 2, 'error'


app = typer.Typer(add_completion=False, help=__doc__)


@app.command()
def main(
    app_dir: Annotated[
        Path | None, typer.Option('--app-dir', help='Root directory of the app (default: cwd).')
    ] = None,
    apply: Annotated[
        bool, typer.Option('--apply', help='Perform the action (default: preview only).')
    ] = False,
    output: Annotated[
        OutputMode,
        typer.Option('--output', case_sensitive=False, help='Output mode for the report.'),
    ] = OutputMode.AUTO,
) -> None:
    """Ensure app_spec.yml exists before later migration steps edit it."""
    resolved = (app_dir or Path.cwd()).resolve()
    if not resolved.is_dir():
        typer.echo(f'Error: --app-dir {resolved} is not a directory.', err=True)
        raise typer.Exit(1)

    reporter = Reporter.from_mode(output)
    exit_code, action = bootstrap(resolved, apply=apply, reporter=reporter)
    payload = {'app_dir': str(resolved), 'action': action, 'applied': apply}
    reporter.emit_result(payload, exit_code=exit_code)


if __name__ == '__main__':
    app()
