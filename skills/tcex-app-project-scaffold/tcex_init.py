#!/usr/bin/env python3
"""TcEx Project Init — idempotent scaffolding for the per-project files.

When the ``.claude`` template is dropped into a new or existing project, this scaffolds the
files that are project-specific (not part of the template). With one exception it creates each
file **only when it is missing** and never overwrites it. The exception is the project-root
``CLAUDE.md``, which is **kept in sync with** ``.claude/CLAUDE-default.md``: created when
missing and refreshed when it has drifted from the template (and left as-is when it already
matches). App-specific content belongs in ``CLAUDE.local.md`` — which is never overwritten — so
re-syncing a drifted ``CLAUDE.md`` is safe. The script is idempotent and safe to run every
session.

It reports ``scaffolded`` (bool): True when it created at least one file this run. The
orchestrator uses that only to decide whether to announce what was just scaffolded — no
persistent marker is stored. A ``CLAUDE.md`` refresh is reported with the ``updated`` status in
the ``results`` list (it does not by itself set ``scaffolded``).

Actions (each reported as created / updated / exists / skipped):
    1. CLAUDE.md                    — sync to .claude/CLAUDE-default.md (create if missing,
                                      refresh if drifted, leave as-is if identical)
    2. CLAUDE.local.md              — if missing, create an empty file
    3. .claude/settings.local.json  — if missing, create with ``{}``
    4. .claude/settings.json        — NEVER touched (it is a checked-in template)

This is a pre-virtualenv bootstrap script: it runs at session start before a .venv exists, so
it uses only the standard library plus the import-safe shared reporter from
.claude/scripts/skill_io.py (do not delete it). Launch it with a bare python3 interpreter:
"python3 .claude/skills/tcex-app-project-scaffold/tcex_init.py [OPTIONS]".

Options:
    --app-dir PATH   Root directory of the app (default: current directory)
    --output MODE    Output mode: auto | human | json | plain (default: auto)
    --json           Alias for --output json (machine-readable report)

Exit codes:
    0  completed (whether it created files or everything already existed)
    1  an unexpected IO error, or the project has no .claude directory
"""

from __future__ import annotations

# standard library
import argparse
import shutil
import sys
from pathlib import Path

# Shared helper lives in <repo>/.claude/scripts — see .claude/scripts/README.md (do not delete).
# Imported here too: skill_io is import-safe (stdlib only at load), so it is fine pre-venv.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from skill_io import OutputMode, Reporter

CREATED = 'created'
UPDATED = 'updated'
EXISTS = 'exists'
SKIPPED = 'skipped'
UNTOUCHED = 'untouched'

_ICON = {CREATED: '+', UPDATED: '~', EXISTS: '=', SKIPPED: '!', UNTOUCHED: '-'}


def _result(item: str, status: str, detail: str) -> dict[str, str]:
    """Build one scaffold-result record."""
    return {'item': item, 'status': status, 'detail': detail}


def scaffold_claude_md(app_dir: Path, claude_dir: Path) -> dict[str, str]:
    """Keep CLAUDE.md in sync with the template: create if missing, refresh if drifted."""
    target = app_dir / 'CLAUDE.md'
    default = claude_dir / 'CLAUDE-default.md'
    if not default.is_file():
        if target.exists():
            return _result('CLAUDE.md', EXISTS, 'present; template missing, left as-is')
        return _result('CLAUDE.md', SKIPPED, f'template not found: {default}')
    if not target.exists():
        shutil.copyfile(default, target)
        return _result('CLAUDE.md', CREATED, f'copied from {default.name}')
    if target.read_text(encoding='utf-8') == default.read_text(encoding='utf-8'):
        return _result('CLAUDE.md', EXISTS, 'already matches template')
    shutil.copyfile(default, target)
    return _result('CLAUDE.md', UPDATED, f'refreshed from {default.name} (was out of date)')


def scaffold_claude_local(app_dir: Path) -> dict[str, str]:
    """Create an empty CLAUDE.local.md when it is missing."""
    target = app_dir / 'CLAUDE.local.md'
    if target.exists():
        return _result('CLAUDE.local.md', EXISTS, 'already present; left as-is')
    target.touch()
    return _result('CLAUDE.local.md', CREATED, 'created empty file')


def scaffold_settings_local(claude_dir: Path) -> dict[str, str]:
    """Create .claude/settings.local.json with an empty object when it is missing."""
    target = claude_dir / 'settings.local.json'
    if target.exists():
        return _result('.claude/settings.local.json', EXISTS, 'already present; left as-is')
    target.write_text('{}\n', encoding='utf-8')
    return _result('.claude/settings.local.json', CREATED, 'created with {}')


def report_settings_template(claude_dir: Path) -> dict[str, str]:
    """Report the never-modified .claude/settings.json template file."""
    target = claude_dir / 'settings.json'
    detail = 'never modified (template)' if target.exists() else 'not present (template)'
    return _result('.claude/settings.json', UNTOUCHED, detail)


def run(app_dir: Path, *, output: OutputMode) -> None:
    """Scaffold the per-project files, render the report, and exit (0 ok, 1 on error)."""
    reporter = Reporter.from_mode(output)
    claude_dir = app_dir / '.claude'
    if not claude_dir.is_dir():
        message = f'no .claude directory in {app_dir}'
        reporter.error(message)
        reporter.emit_result({'app_dir': str(app_dir), 'error': message}, exit_code=1)

    results = [
        scaffold_claude_md(app_dir, claude_dir),
        scaffold_claude_local(app_dir),
        scaffold_settings_local(claude_dir),
        report_settings_template(claude_dir),
    ]
    created = [r['item'] for r in results if r['status'] == CREATED]
    updated = [r['item'] for r in results if r['status'] == UPDATED]
    scaffolded = bool(created)

    reporter.rule('TcEx Project Init')
    reporter.table(
        '',
        ['', 'Item', 'Status', 'Detail'],
        [[_ICON.get(r['status'], '?'), r['item'], r['status'], r['detail']] for r in results],
    )
    if created:
        message = 'scaffolded=true — created: ' + ', '.join(created)
        if updated:
            message += '; refreshed from template: ' + ', '.join(updated)
        reporter.success(message)
    elif updated:
        reporter.success('scaffolded=false — refreshed from template: ' + ', '.join(updated))
    else:
        reporter.info('scaffolded=false — project scaffold files already present.')

    reporter.emit_result(
        {'app_dir': str(app_dir), 'scaffolded': scaffolded, 'results': results}, exit_code=0
    )


def main() -> None:
    """Parse arguments and run the scaffolder."""
    parser = argparse.ArgumentParser(
        description='Idempotently scaffold per-project .claude files (create-if-missing).',
    )
    parser.add_argument(
        '--app-dir',
        type=Path,
        default=None,
        help='Root directory of the app (default: current directory)',
    )
    parser.add_argument(
        '--output',
        choices=OutputMode.choices(),
        default=OutputMode.AUTO.value,
        help='Output mode: auto | human | json | plain (default: auto)',
    )
    parser.add_argument(
        '--json',
        action='store_true',
        help='Alias for --output json (machine-readable report)',
    )
    args = parser.parse_args()

    app_dir = (args.app_dir or Path.cwd()).resolve()
    if not app_dir.is_dir():
        sys.stderr.write(f'Error: --app-dir {app_dir} is not a directory.\n')
        sys.exit(1)

    mode = OutputMode.JSON if args.json else OutputMode.parse(args.output)
    run(app_dir, output=mode)


if __name__ == '__main__':
    main()
