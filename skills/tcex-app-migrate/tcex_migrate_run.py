#!/usr/bin/env python3
"""Driver for the mechanical phase (steps 2-7) of a TcEx 2/3 -> 4 migration.

Runs, in order, the script suite and the two bare ``tcex`` CLI commands that make up the
unattended mechanical phase. It stops **before** the step-10 audit (the judgment work the
migration specialist hands back to the orchestrator for planning).

**Preview by default.** With no flags the driver only prints the commands it would run and
changes nothing; pass ``--apply`` to execute the phase (the driver then runs each step and
passes ``--apply`` to the mutating sub-scripts). This matches every mutating script in the
suite: preview is the default, ``--apply`` makes changes.

    Step 2  tcex_bootstrap_app_spec.py   ensure app_spec.yml exists
    Step 3  tcex_bump_versions.py        languageVersion/sdkVersion/programVersion + releaseNotes
    Step 4  tcex_regen_config.py         tcex spec-tool regenerate (in the tcex-app-configure skill)
    Step 5  tcex update ... --no-prompt   pull latest TcEx 4 template files
    Step 6  tcex migrate --apply --no-prompt   rewrite TcEx 2/3 -> 4 code patterns
            tcex_fix_decorator_imports.py      repair decorator imports tcex migrate can't (post-6)
    Step 7  tcex_cleanup_legacy.py --apply     remove legacy build artifacts

Safety / correctness:
* **Fail loudly** -- any non-zero step exit halts the driver immediately; no continuing into a
  later (destructive) step.
* **Syntax checkpoint** -- after step 6 and step 7 the driver runs
  ``<this-python> -m py_compile app.py`` and halts on failure, so a dangling legacy import left
  by ``tcex migrate`` (e.g. ``import app_lib`` / ``import args`` after those files are removed)
  surfaces here, not only at the step-10 audit. (Launch this driver with ``.venv/bin/python`` so
  the checkpoint uses the project interpreter; the enforce-venv hook blocks a bare ``python``.)
  The post-step-6 decorator-import fixup (``tcex_fix_decorator_imports.py``) runs **before** this
  checkpoint, so a top-level ``from tcex import <Decorator>`` is repaired rather than tripping it.
* **Template flags** -- the TcEx CLI reads ``template_name``/``template_type`` from ``tcex.json``
  and ignores the legacy single ``"template"`` key. The driver passes
  ``--template basic --type playbook`` to ``tcex update`` UNLESS those two model fields are
  already set (the CLI rejects the flags when they are). A TcEx 2/3 ``tcex.json`` lacks them, so
  the flags are passed.

The helper sub-scripts are invoked with ``--output plain`` so their output stays uniform plain
text in the migration log; the bare ``tcex update`` / ``tcex migrate`` subcommands do not accept
``--output`` and so are not given it.

Ordering invariant: ``requirements.lock`` (removed by ``tcex_bump_requirements.py`` in step 8)
must be gone before ``tcex deps`` (step 9) -- ``tcex deps`` prefers a lock over
``requirements.txt``. Steps 8 and 9 run **after this driver (2-7) and before the step-10 audit**,
so the audit grounds against a freshly built TcEx 4.x ``deps/tcex`` (tier 1). This driver itself
still covers only steps 2-7; the specialist runs the 8-9 pair next.

Usage:
    .venv/bin/python .claude/skills/tcex-app-migrate/tcex_migrate_run.py [OPTIONS]

This script imports the shared reporter from ``.claude/scripts/skill_io.py`` (do not delete it).
"""

from __future__ import annotations

# standard library
import json
import subprocess
import sys
from pathlib import Path
from typing import Annotated

import typer

# Shared helper lives in <repo>/.claude/scripts — see .claude/scripts/README.md (do not delete).
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from skill_io import OutputMode, Reporter

SKILL_DIR = Path(__file__).resolve().parent
# Step 4's regenerate-config script lives in the tcex-app-configure skill (regeneration is a
# configuration concern that the config workflow and migration both use). Call it cross-skill.
CONFIG_SKILL_DIR = SKILL_DIR.parent / 'tcex-app-configure'
TEMPLATE_NAME = 'basic'
TEMPLATE_TYPE = 'playbook'


def _run(cmd: list[str], cwd: Path, *, apply: bool, reporter: Reporter) -> int:
    """Run a command, or print it in preview mode. Returns the exit code (0 in preview)."""
    printable = ' '.join(cmd)
    if not apply:
        reporter.info(f'  [preview] would run: {printable}')
        return 0
    reporter.info(f'  $ {printable}')
    return subprocess.run(cmd, cwd=cwd, check=False).returncode


def _script(name: str, *args: str, base: Path = SKILL_DIR) -> list[str]:
    """Build the argv for a helper sub-script, forcing its output to uniform plain text.

    ``base`` defaults to this skill's dir; step 4's regenerate-config script lives in the
    ``tcex-app-configure`` skill, so it passes ``base=CONFIG_SKILL_DIR``.
    """
    return [sys.executable, str(base / name), *args, '--output', 'plain']


def _needs_template_flags(app_dir: Path) -> bool:
    """True when tcex.json lacks template_name/template_type (so --template/--type are required)."""
    tj = app_dir / 'tcex.json'
    if not tj.is_file():
        return True
    try:
        data = json.loads(tj.read_text(encoding='utf-8'))
    except (json.JSONDecodeError, OSError):
        return True
    return not (data.get('template_name') and data.get('template_type'))


def _py_compile(app_dir: Path, *, apply: bool, reporter: Reporter) -> int:
    """Run ``py_compile`` on app.py as a syntax checkpoint. Returns the exit code."""
    app_py = app_dir / 'app.py'
    if not app_py.is_file():
        return 0
    cmd = [sys.executable, '-m', 'py_compile', 'app.py']
    if not apply:
        reporter.info(f'  [preview] would run: {" ".join(cmd)}')
        return 0
    reporter.info(f'  $ {" ".join(cmd)}')
    return subprocess.run(cmd, cwd=app_dir, check=False).returncode


def _build_steps(
    app_dir: Path, *, step_from: int, step_to: int
) -> list[tuple[int, str, list[str]]]:
    """Assemble the ``(number, label, argv)`` list for the active step range.

    Each mutating sub-script carries its own ``--apply`` (the driver's own ``--apply`` controls
    whether these commands are executed or only previewed), so a preview shows the real commands.
    """

    def active(n: int) -> bool:
        return step_from <= n <= step_to

    update_cmd = ['tcex', 'update', '--no-prompt']
    if _needs_template_flags(app_dir):
        update_cmd[2:2] = ['--template', TEMPLATE_NAME, '--type', TEMPLATE_TYPE]

    candidates: list[tuple[int, str, list[str]]] = [
        (2, 'bootstrap app_spec.yml', _script('tcex_bootstrap_app_spec.py', '--apply')),
        (3, 'bump versions + release notes', _script('tcex_bump_versions.py', '--apply')),
        (4, 'regenerate config (tcex spec-tool)',
         _script('tcex_regen_config.py', '--apply', base=CONFIG_SKILL_DIR)),
        (5, 'pull TcEx 4 template files (tcex update)', update_cmd),
        (6, 'rewrite code patterns (tcex migrate)', ['tcex', 'migrate', '--apply', '--no-prompt']),
        (7, 'remove legacy files', _script('tcex_cleanup_legacy.py', '--apply')),
    ]
    return [step for step in candidates if active(step[0])]


def _checkpoint(app_dir: Path, n: int, *, apply: bool, reporter: Reporter) -> int:
    """Run the post-step-6/7 py_compile checkpoint. Returns 0 when not applicable or passing."""
    if n not in (6, 7):
        return 0
    reporter.info(f'  syntax checkpoint after step {n}:')
    rc = _py_compile(app_dir, apply=apply, reporter=reporter)
    if rc != 0:
        reporter.error(
            f'[HALT] app.py failed py_compile after step {n} '
            f'(likely a dangling legacy import). Fix before continuing.'
        )
    return rc


def run(
    app_dir: Path, *, apply: bool, step_from: int, step_to: int, reporter: Reporter
) -> tuple[int, list[int], int | None]:
    """Drive steps 2-7 of the mechanical migration phase.

    Args:
        app_dir: Root directory of the app.
        apply: When True, execute the steps; when False, preview them and modify nothing (default).
        step_from: First step number to run.
        step_to: Last step number to run.
        reporter: Reporter for human/progress output.

    Returns:
        A ``(exit_code, completed_steps, halted_at)`` triple; ``halted_at`` is the step number
        that failed, or None when the phase completed.
    """
    steps = _build_steps(app_dir, step_from=step_from, step_to=step_to)
    mode_label = 'apply' if apply else 'preview'
    reporter.rule(
        f'TcEx migration mechanical phase ({mode_label}, steps {step_from}-{step_to})  '
        f'app-dir={app_dir}'
    )
    completed: list[int] = []
    for n, label, cmd in steps:
        reporter.step(f'Step {n}: {label}')
        rc = _run(cmd, app_dir, apply=apply, reporter=reporter)
        if rc != 0:
            reporter.error(f'[HALT] step {n} exited {rc}. Fix and re-run from --from {n}.')
            return rc, completed, n
        # After tcex migrate (step 6), repair decorator imports the CLI can't translate, BEFORE
        # the py_compile checkpoint -- so a top-level `from tcex import <Decorator>` no longer
        # dead-ends the driver with a truncated, invalid import. See tcex_fix_decorator_imports.py.
        if n == 6:
            reporter.info('  decorator-import fixup (post-migrate):')
            rc = _run(
                _script('tcex_fix_decorator_imports.py', '--apply'),
                app_dir,
                apply=apply,
                reporter=reporter,
            )
            if rc != 0:
                reporter.error(f'[HALT] decorator-import fixup failed after step {n} (exit {rc}).')
                return rc, completed, n
        rc = _checkpoint(app_dir, n, apply=apply, reporter=reporter)
        if rc != 0:
            return rc, completed, n
        completed.append(n)

    if apply:
        reporter.success(
            'Mechanical phase complete. Next: step-10 audit (specialist) -> orchestrator plan.'
        )
    else:
        reporter.info('preview only - pass --apply to run the mechanical phase.')
    return 0, completed, None


app = typer.Typer(add_completion=False, help=__doc__)


@app.command()
def main(
    app_dir: Annotated[
        Path | None, typer.Option('--app-dir', help='Root directory of the app (default: cwd).')
    ] = None,
    apply: Annotated[
        bool, typer.Option('--apply', help='Execute the steps (default: preview only).')
    ] = False,
    step_from: Annotated[int, typer.Option('--from', help='First step to run (default 2).')] = 2,
    step_to: Annotated[int, typer.Option('--to', help='Last step to run (default 7).')] = 7,
    output: Annotated[
        OutputMode,
        typer.Option('--output', case_sensitive=False, help='Output mode for the report.'),
    ] = OutputMode.AUTO,
) -> None:
    """Drive the mechanical phase (steps 2-7) of a TcEx 2/3 -> 4 migration."""
    resolved = (app_dir or Path.cwd()).resolve()
    if not resolved.is_dir():
        typer.echo(f'Error: --app-dir {resolved} is not a directory.', err=True)
        raise typer.Exit(1)

    reporter = Reporter.from_mode(output)
    exit_code, completed, halted_at = run(
        resolved, apply=apply, step_from=step_from, step_to=step_to, reporter=reporter
    )
    payload = {
        'app_dir': str(resolved),
        'steps': completed,
        'halted_at': halted_at,
        'applied': apply,
    }
    reporter.emit_result(payload, exit_code=exit_code)


if __name__ == '__main__':
    app()
