#!/usr/bin/env python3
"""Regenerate the derived config files from ``app_spec.yml`` via ``tcex spec-tool``.

Owned by the ``tcex-app-configure`` skill (regeneration is a configuration concern). Used by the
configuration workflow (post-edit regenerate) and reused as **step 4** of the TcEx 2/3 -> 4
migration, where the ``tcex-app-migrate`` driver invokes it cross-skill.

Assembles the correct ``tcex spec-tool`` flag set and runs it:

* always: ``--overwrite --install-json --readme-md --tcex-json``
* ``--layout-json`` is added when the App has a layout / tc_action input
  (playbook/trigger apps), detected from ``app_spec.yml`` (or ``install.json`` as a fallback).

``--app-input`` is **intentionally never added**: ``tcex spec-tool --app-input`` emits
``app_input.py`` (singular), which both collides with this project's ``app_inputs.py`` (plural)
convention and would conflict with the hand-authored one-model-per-tc_action input file that the
migration specialist writes in step 8.

Usage:
    .venv/bin/python .claude/skills/tcex-app-configure/tcex_regen_config.py [OPTIONS]

This script imports the shared reporter from ``.claude/scripts/skill_io.py`` (do not delete it).
"""

from __future__ import annotations

# standard library
import subprocess
import sys
from pathlib import Path
from typing import Annotated

import typer

# Shared helper lives in <repo>/.claude/scripts — see .claude/scripts/README.md (do not delete).
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from skill_io import OutputMode, Reporter

APP_SPEC = 'app_spec.yml'
INSTALL_JSON = 'install.json'
LAYOUT_JSON = 'layout.json'


def _has_layout(app_dir: Path) -> bool:
    """True when the App is a playbook/trigger app needing layout.json.

    Heuristics (no YAML dependency): a tc_action param or a layout section in app_spec.yml,
    or an existing layout.json, or a Playbook/Trigger runtimeLevel in install.json.
    """
    if (app_dir / LAYOUT_JSON).is_file():
        return True
    spec = app_dir / APP_SPEC
    if spec.is_file():
        text = spec.read_text(encoding='utf-8')
        if 'tc_action' in text or '\nlayout:' in text or text.startswith('layout:'):
            return True
    install = app_dir / INSTALL_JSON
    if install.is_file():
        text = install.read_text(encoding='utf-8')
        if '"Playbook"' in text or '"TriggerService"' in text or '"WebhookTriggerService"' in text:
            return True
    return False


def regen(app_dir: Path, *, apply: bool, reporter: Reporter) -> tuple[int, list[str]]:
    """Regenerate the derived config files via ``tcex spec-tool``.

    Args:
        app_dir: Root directory of the app.
        apply: When True, run spec-tool; when False, preview the command (default).
        reporter: Reporter for human/progress output.

    Returns:
        A ``(exit_code, command)`` pair, where ``command`` is the assembled argv list.
    """
    spec = app_dir / APP_SPEC
    if not spec.is_file():
        reporter.error(f'{APP_SPEC} not found in {app_dir}; run tcex_bootstrap_app_spec.py first.')
        return 2, []

    cmd = ['tcex', 'spec-tool', '--overwrite', '--install-json', '--readme-md', '--tcex-json']
    if _has_layout(app_dir):
        cmd.append('--layout-json')

    reporter.step(f'would run: {" ".join(cmd)}')
    if not apply:
        reporter.info('preview only - pass --apply to run spec-tool.')
        return 0, cmd

    result = subprocess.run(cmd, cwd=app_dir, check=False)
    if result.returncode != 0:
        reporter.error(f'tcex spec-tool exited {result.returncode}')
    return result.returncode, cmd


app = typer.Typer(add_completion=False, help=__doc__)


@app.command()
def main(
    app_dir: Annotated[
        Path | None, typer.Option('--app-dir', help='Root directory of the app (default: cwd).')
    ] = None,
    apply: Annotated[
        bool, typer.Option('--apply', help='Run spec-tool (default: preview only).')
    ] = False,
    output: Annotated[
        OutputMode,
        typer.Option('--output', case_sensitive=False, help='Output mode for the report.'),
    ] = OutputMode.AUTO,
) -> None:
    """Regenerate install.json, layout.json, tcex.json, and README from app_spec.yml."""
    resolved = (app_dir or Path.cwd()).resolve()
    if not resolved.is_dir():
        typer.echo(f'Error: --app-dir {resolved} is not a directory.', err=True)
        raise typer.Exit(1)

    reporter = Reporter.from_mode(output)
    exit_code, command = regen(resolved, apply=apply, reporter=reporter)
    payload = {'app_dir': str(resolved), 'command': command, 'applied': apply}
    reporter.emit_result(payload, exit_code=exit_code)


if __name__ == '__main__':
    app()
