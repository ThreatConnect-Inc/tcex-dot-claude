#!/usr/bin/env python3
"""TcEx Project Init — idempotent scaffolding for the per-project files.

The agents, skills, hooks, and templates ship with the ``tcex`` Claude Code plugin, which lives
outside the app's project tree. This script scaffolds the files that must exist **in the app's
own project** — the ones a plugin cannot provide (project memory, the default agent, permissions,
``env``, ``claudeMdExcludes``). With one exception it creates each file **only when it is
missing** and never overwrites it. The exception is the project-root ``CLAUDE.md``, which is
**kept in sync with** the plugin's ``templates/CLAUDE-default.md``: created when missing and
refreshed when it has drifted from the template (and left as-is when it already matches).
App-specific content belongs in ``CLAUDE.local.md`` — which is never overwritten — so re-syncing
a drifted ``CLAUDE.md`` is safe. The script is idempotent and safe to run every session.

It reports ``scaffolded`` (bool): True when it created at least one file this run. The
orchestrator uses that only to decide whether to announce what was just scaffolded — no
persistent marker is stored. A ``CLAUDE.md`` refresh is reported with the ``updated`` status in
the ``results`` list (it does not by itself set ``scaffolded``).

Actions (each reported as created / updated / exists / skipped):
    1. CLAUDE.md                    — sync to the plugin's templates/CLAUDE-default.md (create if
                                      missing, refresh if drifted, leave as-is if identical)
    2. CLAUDE.local.md              — if missing, create an empty file
    3. .claude/                     — if missing, create the directory
    4. .claude/settings.json        — if missing, create from the plugin's templates/settings.json;
                                      an existing file is NEVER overwritten or merged (the project
                                      owns it). When it exists but does not set
                                      ``"agent": "tcex:orchestrator"``, a warning is
                                      reported so the user knows the orchestrator is not the
                                      default agent.
    5. .claude/settings.local.json  — if missing, create with ``{}``

JSON report fields: ``app_dir``, ``plugin_root``, ``scaffolded``, ``settings_created`` (True when
this run created .claude/settings.json — a session restart is needed before its default agent
takes effect), ``orchestrator_default`` (True when .claude/settings.json sets the orchestrator
as the default agent), ``warnings`` (list of strings), and ``results``.

This is a pre-virtualenv bootstrap script: it runs at session start before a .venv exists, so
it uses only the standard library plus the import-safe shared reporter from the plugin's
scripts/skill_io.py (do not delete it). Launch it with a bare python3 interpreter from the app's
project root: "python3 <plugin root>/skills/project-init/tcex_init.py [OPTIONS]".

Options:
    --app-dir PATH   Root directory of the app (default: current directory)
    --output MODE    Output mode: auto | human | json | plain (default: auto)
    --json           Alias for --output json (machine-readable report)

Exit codes:
    0  completed (whether it created files or everything already existed)
    1  an unexpected IO error, or --app-dir is not a directory
"""

from __future__ import annotations

# standard library
import argparse
import json
import shutil
import sys
from pathlib import Path

# The plugin root is two levels above this script: <plugin root>/skills/<skill>/tcex_init.py.
PLUGIN_ROOT = Path(__file__).resolve().parents[2]
TEMPLATES_DIR = PLUGIN_ROOT / 'templates'

# Shared helper lives in <plugin root>/scripts — see scripts/README.md (do not delete).
# Imported here too: skill_io is import-safe (stdlib only at load), so it is fine pre-venv.
sys.path.insert(0, str(PLUGIN_ROOT / 'scripts'))
from skill_io import OutputMode, Reporter

CREATED = 'created'
UPDATED = 'updated'
EXISTS = 'exists'
SKIPPED = 'skipped'

_ICON = {CREATED: '+', UPDATED: '~', EXISTS: '=', SKIPPED: '!'}

ORCHESTRATOR_AGENT = 'tcex:orchestrator'
SCAFFOLD_SKILL = 'tcex:project-init'


def _result(item: str, status: str, detail: str) -> dict[str, str]:
    """Build one scaffold-result record."""
    return {'item': item, 'status': status, 'detail': detail}


def scaffold_claude_md(app_dir: Path) -> dict[str, str]:
    """Keep CLAUDE.md in sync with the template: create if missing, refresh if drifted."""
    target = app_dir / 'CLAUDE.md'
    default = TEMPLATES_DIR / 'CLAUDE-default.md'
    if not default.is_file():
        if target.exists():
            return _result('CLAUDE.md', EXISTS, 'present; template missing, left as-is')
        return _result('CLAUDE.md', SKIPPED, f'template not found: {default}')
    if not target.exists():
        shutil.copyfile(default, target)
        return _result('CLAUDE.md', CREATED, f'copied from templates/{default.name}')
    if target.read_text(encoding='utf-8') == default.read_text(encoding='utf-8'):
        return _result('CLAUDE.md', EXISTS, 'already matches template')
    shutil.copyfile(default, target)
    return _result(
        'CLAUDE.md', UPDATED, f'refreshed from templates/{default.name} (was out of date)'
    )


def scaffold_claude_local(app_dir: Path) -> dict[str, str]:
    """Create an empty CLAUDE.local.md when it is missing."""
    target = app_dir / 'CLAUDE.local.md'
    if target.exists():
        return _result('CLAUDE.local.md', EXISTS, 'already present; left as-is')
    target.touch()
    return _result('CLAUDE.local.md', CREATED, 'created empty file')


def scaffold_claude_dir(claude_dir: Path) -> dict[str, str]:
    """Create the app's own .claude/ directory when it is missing."""
    if claude_dir.is_dir():
        return _result('.claude/', EXISTS, 'already present')
    claude_dir.mkdir(parents=True)
    return _result('.claude/', CREATED, 'created directory')


def settings_agent(settings: Path) -> tuple[str | None, str | None]:
    """Read the default ``agent`` from a settings file. Returns (agent, problem)."""
    try:
        data = json.loads(settings.read_text(encoding='utf-8'))
    except (OSError, ValueError) as ex:
        return None, f'could not be read as JSON ({ex})'
    if not isinstance(data, dict):
        return None, 'is not a JSON object'
    agent = data.get('agent')
    return (agent if isinstance(agent, str) else None), None


def scaffold_settings(claude_dir: Path) -> tuple[dict[str, str], bool, str | None]:
    """Create .claude/settings.json from the template when missing; never overwrite or merge.

    Returns (result, orchestrator_default, warning). ``warning`` is set when the project's
    settings do not make the orchestrator the default agent.
    """
    item = '.claude/settings.json'
    target = claude_dir / 'settings.json'
    template = TEMPLATES_DIR / 'settings.json'
    if not target.exists():
        if not template.is_file():
            warning = (
                f'{item} is missing and its template was not found ({template}), so the '
                f'orchestrator is not the default agent in this project.'
            )
            return _result(item, SKIPPED, f'template not found: {template}'), False, warning
        shutil.copyfile(template, target)
        detail = 'copied from templates/settings.json; restart the session to apply it'
        return _result(item, CREATED, detail), True, None

    agent, problem = settings_agent(target)
    if agent == ORCHESTRATOR_AGENT:
        return _result(item, EXISTS, 'already present; left as-is'), True, None
    if problem:
        reason = f'it {problem}'
    elif agent:
        reason = f'its "agent" is "{agent}"'
    else:
        reason = 'it does not set "agent"'
    warning = (
        f'{item} exists but {reason}, so the orchestrator is not the default agent in this '
        f'project. The file was left as-is (it is never overwritten or merged). To make the '
        f'orchestrator the default, add "agent": "{ORCHESTRATOR_AGENT}" to it — the '
        f'{SCAFFOLD_SKILL} skill writes the full template only when the file is missing.'
    )
    detail = f'already present; left as-is — "agent" is not "{ORCHESTRATOR_AGENT}"'
    return _result(item, EXISTS, detail), False, warning


def scaffold_settings_local(claude_dir: Path) -> dict[str, str]:
    """Create .claude/settings.local.json with an empty object when it is missing."""
    target = claude_dir / 'settings.local.json'
    if target.exists():
        return _result('.claude/settings.local.json', EXISTS, 'already present; left as-is')
    target.write_text('{}\n', encoding='utf-8')
    return _result('.claude/settings.local.json', CREATED, 'created with {}')


def run(app_dir: Path, *, output: OutputMode) -> None:
    """Scaffold the per-project files, render the report, and exit (0 ok, 1 on error)."""
    reporter = Reporter.from_mode(output)
    claude_dir = app_dir / '.claude'

    try:
        claude_md = scaffold_claude_md(app_dir)
        claude_local = scaffold_claude_local(app_dir)
        claude_dir_result = scaffold_claude_dir(claude_dir)
        settings, orchestrator_default, settings_warning = scaffold_settings(claude_dir)
        settings_local = scaffold_settings_local(claude_dir)
    except OSError as ex:
        message = f'could not scaffold {app_dir}: {ex}'
        reporter.error(message)
        reporter.emit_result({'app_dir': str(app_dir), 'error': message}, exit_code=1)

    results = [claude_md, claude_local, settings, settings_local]
    # The directory is reported only when this run created it; it is not a file, so it does not
    # count toward `scaffolded` on its own (a file created inside it always does).
    if claude_dir_result['status'] == CREATED:
        results.insert(2, claude_dir_result)

    created = [r['item'] for r in results if r['status'] == CREATED and r['item'] != '.claude/']
    updated = [r['item'] for r in results if r['status'] == UPDATED]
    scaffolded = bool(created)
    settings_created = settings['status'] == CREATED
    warnings = [settings_warning] if settings_warning else []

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
    if settings_created:
        reporter.info(
            f'.claude/settings.json was just created: restart the session so '
            f'{ORCHESTRATOR_AGENT} becomes the default agent.'
        )
    for warning in warnings:
        reporter.warning(warning)

    reporter.emit_result(
        {
            'app_dir': str(app_dir),
            'plugin_root': str(PLUGIN_ROOT),
            'scaffolded': scaffolded,
            'settings_created': settings_created,
            'orchestrator_default': orchestrator_default,
            'warnings': warnings,
            'results': results,
        },
        exit_code=0,
    )


def main() -> None:
    """Parse arguments and run the scaffolder."""
    parser = argparse.ArgumentParser(
        description='Idempotently scaffold the per-project files for the tcex plugin.',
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
