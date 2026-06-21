#!/usr/bin/env python3
"""TcEx App Release Check - mechanical release-readiness audit.

Runs the deterministic portion of a release review and prints a structured report
the release-review-specialist agent reads to make BLOCKER / WARNING / PASS judgments.

It performs four categories of checks:
    A. Pre-commit         - runs the hook suite against all files
    B. Schema validation  - delegates to the tcex-app-configuration validator
    C. Version hygiene    - compares programVersion against the main branch
    D. Exception audit    - enumerates every exit/exception path and flags anti-patterns

The script makes NO judgment about message quality - that is the agent's job. It only
surfaces the facts (every exit message, every except block) in a structured form.

Run with the project interpreter::

    .venv/bin/python .claude/skills/tcex-app-release-check/tcex_release_check.py [OPTIONS]

Exit codes:
    0  all mechanical checks passed (warnings allowed)
    1  at least one mechanical check FAILED (pre-commit failure, schema failure,
       version not bumped, or a BLOCKER-level exception anti-pattern)

This script imports the shared reporter from ``.claude/scripts/skill_io.py`` (do not delete it).
"""

from __future__ import annotations

# standard library
import re
import subprocess
import sys
from pathlib import Path
from typing import Annotated, Any

import typer

# Shared helper lives in <repo>/.claude/scripts - see .claude/scripts/README.md (do not delete).
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from skill_io import OutputMode, Reporter

SKILL_DIR = Path(__file__).resolve().parent
CONFIG_SKILL_DIR = SKILL_DIR.parent / 'tcex-app-configuration'

# Directories never scanned for source-level checks.
SKIP_DIRS: set[str] = {
    '.claude',
    '.git',
    '.history',
    '.venv',
    'deps',
    'deps_tests',
    'target',
    'tests',
}
SKIP_FILES: set[str] = {'__init__.py'}

# Source patterns for the exception audit.
RE_ON_EXCEPTION = re.compile(r'@OnException\(\s*exit_msg\s*=\s*([\'"])(.*?)\1')
RE_ON_SUCCESS = re.compile(r'@OnSuccess\(\s*exit_msg\s*=\s*([\'"])(.*?)\1')
RE_EXIT_CALL = re.compile(r'self\.tcex\.exit\.exit\(\s*\d+\s*,\s*(.+?)\)\s*$')
RE_BARE_EXCEPT = re.compile(r'^\s*except\s*:\s*$')
RE_BROAD_EXCEPT = re.compile(r'^\s*except\s+(?:Exception|BaseException)\s*(?:as\s+\w+\s*)?:\s*$')
RE_EXCEPT_ANY = re.compile(r'^\s*except\b')
RE_LOG_ERROR_WARN = re.compile(r'\.(log|logger)\.(error|warning|debug)\(')

PASS = 'PASS'
WARNING = 'WARNING'
FAIL = 'FAIL'
SKIP = 'SKIP'

_ICON = {PASS: '✓', WARNING: '!', FAIL: '✗', SKIP: '-'}

# The finding buckets every audited file contributes to (kept in a fixed order).
AUDIT_KEYS = ('on_exception', 'on_success', 'exit_calls', 'blockers', 'warnings')


def _venv_python(app_dir: Path) -> Path | None:
    """Return the app's ``.venv`` python if present, else ``None``."""
    candidate = app_dir / '.venv' / 'bin' / 'python'
    return candidate if candidate.is_file() else None


def _file_should_skip(file_path: Path, app_dir: Path) -> bool:
    """Return ``True`` if ``file_path`` is in a skipped directory or is a skipped file."""
    if file_path.name in SKIP_FILES:
        return True
    rel = file_path.relative_to(app_dir)
    parents = list(rel.parents)
    if len(parents) > 1:
        top_dir = parents[-2].name
        if top_dir in SKIP_DIRS:
            return True
    return False


def check_pre_commit(app_dir: Path) -> dict[str, Any]:
    """Run pre-commit against all files. Returns a result dict."""
    pre_commit = app_dir / '.venv' / 'bin' / 'pre-commit'
    if not pre_commit.is_file():
        return {
            'status': SKIP,
            'detail': 'pre-commit not installed in .venv',
            'findings': [],
        }

    result = subprocess.run(
        [str(pre_commit), 'run', '--all-files'],
        cwd=str(app_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    output = (result.stdout + result.stderr).strip()

    # Each hook prints a line ending in Passed / Failed / Skipped.
    failed = [
        line.strip() for line in output.splitlines() if re.search(r'\.\.\.*\s*(Failed)\s*$', line)
    ]

    status = PASS if result.returncode == 0 else FAIL
    return {
        'status': status,
        'detail': 'all hooks passed' if status == PASS else f'{len(failed)} hook(s) failed',
        'findings': failed,
        'raw': output if status != PASS else '',
    }


def check_schema(app_dir: Path) -> dict[str, Any]:
    """Run the configuration skill's validator over all present config files."""
    validator = CONFIG_SKILL_DIR / 'tcex_validate.py'
    if not validator.is_file():
        return {
            'status': SKIP,
            'detail': f'validator not found: {validator}',
            'findings': [],
        }

    python = _venv_python(app_dir) or Path(sys.executable)
    result = subprocess.run(
        [str(python), str(validator), '--app-dir', str(app_dir)],
        capture_output=True,
        text=True,
        check=False,
    )
    output = (result.stdout + result.stderr).strip()
    status = PASS if result.returncode == 0 else FAIL
    detail = (
        'all config files passed schema validation'
        if status == PASS
        else 'schema validation failed'
    )
    return {
        'status': status,
        'detail': detail,
        'findings': [],
        'raw': output if status != PASS else '',
    }


def _read_program_version(text: str) -> str | None:
    """Extract the ``programVersion`` value from app_spec.yml text, or ``None``."""
    match = re.search(r'^programVersion:\s*["\']?([^"\'\s]+)', text, re.MULTILINE)
    return match.group(1) if match else None


def check_version(app_dir: Path) -> dict[str, Any]:
    """Compare local app_spec.yml programVersion against the main branch."""
    spec = app_dir / 'app_spec.yml'
    if not spec.is_file():
        return {'status': SKIP, 'detail': 'app_spec.yml not found', 'findings': []}

    local_version = _read_program_version(spec.read_text(encoding='utf-8'))
    if local_version is None:
        return {
            'status': FAIL,
            'detail': 'programVersion not found in app_spec.yml',
            'findings': [],
        }

    # Try main, then origin/main.
    main_text = None
    for ref in ('main', 'origin/main'):
        result = subprocess.run(
            ['git', 'show', f'{ref}:app_spec.yml'],
            cwd=str(app_dir),
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode == 0:
            main_text = result.stdout
            break

    if main_text is None:
        return {
            'status': WARNING,
            'detail': (
                f'could not read app_spec.yml from main/origin-main; '
                f'local version is {local_version}'
            ),
            'findings': [],
        }

    main_version = _read_program_version(main_text)
    if main_version is None:
        return {
            'status': WARNING,
            'detail': f'main branch app_spec.yml has no programVersion; local is {local_version}',
            'findings': [],
        }

    if local_version == main_version:
        return {
            'status': FAIL,
            'detail': f'programVersion not bumped: still {local_version} (matches main)',
            'findings': [],
        }

    return {
        'status': PASS,
        'detail': f'programVersion bumped: {main_version} (main) -> {local_version} (local)',
        'findings': [],
    }


def _scan_lines(rel: str, lines: list[str]) -> dict[str, list[dict[str, Any]]]:
    """Scan each line for exit paths and single-line anti-patterns."""
    found: dict[str, list[dict[str, Any]]] = {key: [] for key in AUDIT_KEYS}
    for i, line in enumerate(lines, start=1):
        if m := RE_ON_EXCEPTION.search(line):
            found['on_exception'].append({'file': rel, 'line': i, 'msg': m.group(2)})
        if m := RE_ON_SUCCESS.search(line):
            found['on_success'].append({'file': rel, 'line': i, 'msg': m.group(2)})
        if m := RE_EXIT_CALL.search(line):
            found['exit_calls'].append({'file': rel, 'line': i, 'arg': m.group(1).strip()})

        if RE_BARE_EXCEPT.match(line):
            found['blockers'].append(
                {'file': rel, 'line': i, 'kind': 'bare-except', 'text': line.strip()}
            )
        elif RE_BROAD_EXCEPT.match(line):
            found['warnings'].append(
                {'file': rel, 'line': i, 'kind': 'broad-except', 'text': line.strip()}
            )

        # except followed immediately by a lone `pass` => silent suppression
        if RE_EXCEPT_ANY.match(line):
            nxt = lines[i].strip() if i < len(lines) else ''
            if nxt == 'pass':
                found['blockers'].append(
                    {'file': rel, 'line': i, 'kind': 'except-pass', 'text': line.strip()}
                )
    return found


def _scan_except_logging(rel: str, lines: list[str]) -> list[dict[str, Any]]:
    """Find log.error/warning/debug inside an except block (should be log.exception)."""
    warnings: list[dict[str, Any]] = []
    in_except = False
    except_indent = 0
    for i, line in enumerate(lines, start=1):
        stripped = line.lstrip()
        indent = len(line) - len(stripped)
        if RE_EXCEPT_ANY.match(line):
            in_except = True
            except_indent = indent
            continue
        if in_except:
            if stripped and indent <= except_indent:
                in_except = False
            elif RE_LOG_ERROR_WARN.search(line):
                warnings.append(
                    {'file': rel, 'line': i, 'kind': 'log-not-exception', 'text': stripped}
                )
    return warnings


def _audit_file(file_path: Path, app_dir: Path) -> dict[str, list[dict[str, Any]]]:
    """Enumerate exit paths and anti-patterns in one source file."""
    rel = str(file_path.relative_to(app_dir))
    lines = file_path.read_text(encoding='utf-8').splitlines()

    found = _scan_lines(rel, lines)
    found['warnings'].extend(_scan_except_logging(rel, lines))
    return found


def check_exceptions(app_dir: Path) -> dict[str, Any]:
    """Walk source files and aggregate the exception audit."""
    agg: dict[str, list[dict[str, Any]]] = {key: [] for key in AUDIT_KEYS}
    for py_file in sorted(app_dir.rglob('*.py')):
        if _file_should_skip(py_file, app_dir):
            continue
        file_result = _audit_file(py_file, app_dir)
        for key in AUDIT_KEYS:
            agg[key].extend(file_result[key])

    if agg['blockers']:
        status = FAIL
        detail = f'{len(agg["blockers"])} blocker(s), {len(agg["warnings"])} warning(s)'
    elif agg['warnings']:
        status = WARNING
        detail = f'{len(agg["warnings"])} warning(s); review exit-message quality'
    else:
        status = PASS
        detail = 'no exception anti-patterns found; review exit-message quality'

    return {'status': status, 'detail': detail, 'findings': agg}


def _render_exception_inventory(exc: dict[str, list[dict[str, Any]]], reporter: Reporter) -> None:
    """Render the exception/exit inventory (always shown - the agent judges the messages)."""
    reporter.rule('Exception / exit inventory (agent reviews message quality)')

    reporter.info(f'@OnException decorators ({len(exc["on_exception"])}):')
    for e in exc['on_exception']:
        reporter.info(f'  {e["file"]}:{e["line"]}  exit_msg={e["msg"]!r}')

    reporter.info(f'@OnSuccess decorators ({len(exc["on_success"])}):')
    for e in exc['on_success']:
        reporter.info(f'  {e["file"]}:{e["line"]}  exit_msg={e["msg"]!r}')

    reporter.info(f'self.tcex.exit.exit() calls ({len(exc["exit_calls"])}):')
    for e in exc['exit_calls']:
        reporter.info(f'  {e["file"]}:{e["line"]}  arg={e["arg"]}')

    if exc['blockers']:
        reporter.error(f'BLOCKER anti-patterns ({len(exc["blockers"])}):')
        for b in exc['blockers']:
            reporter.error(f'  {b["file"]}:{b["line"]}  [{b["kind"]}]  {b["text"]}')

    if exc['warnings']:
        reporter.warning(f'WARNING anti-patterns ({len(exc["warnings"])}):')
        for w in exc['warnings']:
            reporter.warning(f'  {w["file"]}:{w["line"]}  [{w["kind"]}]  {w["text"]}')


def _render(results: dict[str, Any], reporter: Reporter) -> None:
    """Render the human-facing release-check report through the reporter."""
    reporter.rule('TcEx App Release Check')

    order = [
        ('A', 'Pre-commit', results['pre_commit']),
        ('B', 'Schema validation', results['schema']),
        ('C', 'Version hygiene', results['version']),
        ('D', 'Exception / exit audit', results['exceptions']),
    ]
    rows = [
        [_ICON.get(res['status'], '?'), key, title, res['status'], res['detail']]
        for key, title, res in order
    ]
    reporter.table('', ['', '#', 'Check', 'Status', 'Detail'], rows)

    # Detail blocks for failures and raw output.
    for _, title, res in order:
        raw = res.get('raw')
        if raw:
            reporter.error(f'{title} output:\n{raw}')

    _render_exception_inventory(results['exceptions']['findings'], reporter)

    reporter.rule()
    statuses = [results[k]['status'] for k in ('pre_commit', 'schema', 'version', 'exceptions')]
    if FAIL in statuses:
        reporter.error('Mechanical checks FAILED. Resolve blockers before release.')
    elif WARNING in statuses:
        reporter.warning('Mechanical checks passed with WARNINGS. Agent must review each warning.')
    else:
        reporter.success('All mechanical checks passed. Agent applies the judgment checklist next.')


def run(app_dir: Path, *, output: OutputMode) -> None:
    """Run all mechanical checks, render the report, emit the result, then exit."""
    reporter = Reporter.from_mode(output)
    results: dict[str, Any] = {
        'app_dir': str(app_dir),
        'pre_commit': check_pre_commit(app_dir),
        'schema': check_schema(app_dir),
        'version': check_version(app_dir),
        'exceptions': check_exceptions(app_dir),
    }

    _render(results, reporter)

    statuses = [results[k]['status'] for k in ('pre_commit', 'schema', 'version', 'exceptions')]
    exit_code = 1 if FAIL in statuses else 0
    reporter.emit_result(results, exit_code=exit_code)


app = typer.Typer(add_completion=False, help=__doc__)


@app.command()
def main(
    app_dir: Annotated[
        Path | None, typer.Option('--app-dir', help='Root directory of the app (default: cwd).')
    ] = None,
    output: Annotated[
        OutputMode,
        typer.Option('--output', case_sensitive=False, help='Output mode for the report.'),
    ] = OutputMode.AUTO,
    json_alias: Annotated[
        bool,
        typer.Option('--json', help='Alias for --output json (machine-readable JSON report).'),
    ] = False,
) -> None:
    """Run mechanical release-readiness checks for a TcEx app."""
    resolved = (app_dir or Path.cwd()).resolve()
    if not resolved.is_dir():
        typer.echo(f'Error: --app-dir {resolved} is not a directory.', err=True)
        raise typer.Exit(1)
    if json_alias:
        output = OutputMode.JSON
    run(resolved, output=output)


if __name__ == '__main__':
    app()
