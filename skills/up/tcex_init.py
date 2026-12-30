#!/usr/bin/env python3
"""TcEx up — bring an app's plugin-managed project files up (first run) or up to date.

The agents, skills, hooks, and templates ship with the ``tcex`` Claude Code plugin, which lives
outside the app's project tree. This script scaffolds the files that must exist **in the app's
own project** — the ones a plugin cannot provide (project memory, the default agent, permissions,
``env``, ``claudeMdExcludes``). The script is idempotent and safe to run every session.

Two files are **plugin-owned** and follow the plugin's templates:

* The project-root ``CLAUDE.md`` is **kept in sync with** ``templates/CLAUDE-default.md``:
  created when missing and refreshed when it has drifted. App-specific content belongs in
  ``CLAUDE.local.md``, which is never overwritten, so the refresh is safe.
* ``.claude/settings.json`` is created from ``templates/settings.json`` when missing. When it
  exists and the template has moved on, a plain run only **previews** a three-way merge
  (status ``drift``); ``--sync-settings`` applies it. Developers put their own settings in
  ``.claude/settings.local.json``, but an edit made to ``settings.json`` is merged, never
  silently discarded. The merge rules are in the plugin's ``scripts/settings_merge.py``.

The packaged template files (``.gitignore``, ``.pre-commit-config.yaml``; see
``scripts/template_files.py``) are created when missing. A drifted one is only reported, with
its diff, until ``--sync-templates`` replaces it (.gitignore: merges, keeping the app's own
entries).

Every other file is created **only when it is missing** and never overwritten.

It reports ``scaffolded`` (bool): True when it created at least one file this run. The
orchestrator uses that only to decide whether to announce what was just scaffolded — no
persistent marker is stored. A ``CLAUDE.md`` refresh or a settings sync is reported with the
``updated`` status in the ``results`` list (neither sets ``scaffolded``).

Actions (each reported as created / updated / exists / drift / skipped):
    1. CLAUDE.md                    — sync to the plugin's templates/CLAUDE-default.md (create if
                                      missing, refresh if drifted, leave as-is if identical)
    2. CLAUDE.local.md              — if missing, create an empty file
    3. .claude/                     — if missing, create the directory
    4. .claude/settings.json        — if missing, create from the plugin's templates/settings.json
                                      and record that template as the baseline,
                                      .claude/tcex-settings-base.json. If present and different
                                      from what a merge of the template would give: report
                                      ``drift`` and the change list, and change nothing. With
                                      --sync-settings: save the old file as
                                      .claude/settings.json.bak, write the merge, and refresh the
                                      baseline. A file that is not valid JSON is never modified.
    5. .claude/settings.local.json  — if missing, create with ``{}``

It also **reports**, read-only, how the app's tests/ stands against the plugin's test harness:
``drift`` when tests/_tcex.py differs from the plugin's templates/tests/_tcex.py, and any test
leftovers (deps_tests/, tests/requirements.*, tcex-app-testing files with no profiles,
placeholder tests). It never changes tests/: the tcex:test-setup skill does that.

JSON report fields: ``app_dir``, ``plugin_root``, ``scaffolded``, ``settings_created`` (True when
this run created .claude/settings.json — a session restart is needed before its default agent
takes effect), ``orchestrator_default`` (True when .claude/settings.json sets the orchestrator
as the default agent), ``settings_drift`` (True when a sync would change settings.json; False
after a sync), ``settings_changes`` (list of ``{path, kind, old, new, note}``; kind is add /
update / remove / conflict / kept), ``settings_conflicts`` (count of conflicts),
``settings_baseline`` (present / missing / invalid, as found at the start of the run;
present after a fresh create),
``settings_synced`` (True when this run rewrote settings.json from a merge — restart needed),
``settings_baseline_written`` (True when this run wrote the baseline), ``settings_backup``
(path of the .bak written this run, else null), ``settings_error`` (why settings.json could not
be parsed, else null), ``settings_template`` (the template file used), ``harness`` (missing /
current / drift / legacy / no-template), ``test_leftovers`` (list of ``{path, reason}``:
deps_tests/, tests/requirements.*, tcex-app-testing files with no profiles, placeholder tests
that never run the app — reported when tests/ holds no profiles; removed by tcex:test-setup),
``test_setup_needed`` (True when the harness drifted or leftovers exist), ``harness_app_version``
and ``harness_plugin_version`` (HARNESS_VERSION of the app's copy and of the plugin's, or null),
``warnings`` (list of
strings), and ``results``.

This is a pre-virtualenv bootstrap script: it runs at session start before a .venv exists, so
it uses only the standard library plus the import-safe shared helpers from the plugin's
scripts/ directory (skill_io.py, settings_merge.py, test_scaffold.py — do not delete them).
Launch it with a bare python3 interpreter from the app's project root:
"python3 <plugin root>/skills/up/tcex_init.py [OPTIONS]".

Options:
    --app-dir PATH    Root directory of the app (default: current directory)
    --check           Write nothing; print why the app needs tcex:up (used by the SessionStart hook)
    --sync-settings   Apply the previewed merge to .claude/settings.json (default: preview only)
    --sync-templates [FILE ...]
                      Update drifted template files, keeping a backup (default: report only)
    --sync-gitignore  Append missing plugin entries (.claude/plans/, ...) to .gitignore
    --output MODE     Output mode: auto | human | json | plain (default: auto)
    --json            Alias for --output json (machine-readable report)

Environment:
    TCEX_SETTINGS_TEMPLATE   Testing aid: a settings template to use instead of the plugin's
                             templates/settings.json.

Exit codes:
    0  completed (whether it created files or everything already existed; drift, and a
       settings.json that is not valid JSON, are reported but are not errors)
    1  an unexpected IO error, or --app-dir is not a directory
"""

from __future__ import annotations

# standard library
import argparse
import os
import shutil
import sys
from pathlib import Path

# The plugin root is two levels above this script: <plugin root>/skills/<skill>/tcex_init.py.
PLUGIN_ROOT = Path(__file__).resolve().parents[2]
TEMPLATES_DIR = PLUGIN_ROOT / 'templates'

# Shared helpers live in <plugin root>/scripts — see scripts/README.md (do not delete).
# Both are import-safe (stdlib only at load), so they are fine pre-venv.
sys.path.insert(0, str(PLUGIN_ROOT / 'scripts'))
import client_scaffold
import gitignore_check
import plugin_version
import settings_merge
import template_files
import test_scaffold
from skill_io import OutputMode, Reporter

CREATED = 'created'
UPDATED = 'updated'
EXISTS = 'exists'
DRIFT = 'drift'
LEFTOVER = test_scaffold.LEFTOVER
SKIPPED = 'skipped'

_ICON = {CREATED: '+', UPDATED: '~', EXISTS: '=', DRIFT: '*', SKIPPED: '!', LEFTOVER: '!'}

SETTINGS_ITEM = '.claude/settings.json'
BASELINE_ITEM = f'.claude/{settings_merge.BASELINE_NAME}'
BACKUP_ITEM = f'.claude/{settings_merge.BACKUP_NAME}'
LOCAL_ITEM = '.claude/settings.local.json'

ORCHESTRATOR_AGENT = 'tcex:orchestrator'
SCAFFOLD_SKILL = 'tcex:up'
TEST_SETUP_SKILL = 'tcex:test-setup'
API_CLIENT_SETUP_SKILL = 'tcex:api-client-setup'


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


def _write_text(path: Path, text: str) -> None:
    """Write a file through a sibling temp file, so a failed write never truncates it."""
    temp = path.with_name(path.name + '.tmp')
    temp.write_text(text, encoding='utf-8')
    os.replace(temp, path)


def _agent_of(settings: dict | None) -> str | None:
    """Return the default ``agent`` a parsed settings object sets, if it is a string."""
    agent = settings.get('agent') if settings else None
    return agent if isinstance(agent, str) else None


def _agent_warning(reason: str, fix: str) -> str:
    return (
        f'{SETTINGS_ITEM} exists but {reason}, so the orchestrator is not the default agent in '
        f'this project. The file was not changed. {fix}'
    )


def _baseline_note(state: dict) -> str:
    """Describe a baseline that is missing, unreadable, or older than the template."""
    if state['baseline'] == settings_merge.BASELINE_MISSING:
        return f'baseline {BASELINE_ITEM} is missing'
    if state['baseline'] == settings_merge.BASELINE_INVALID:
        return f'baseline {BASELINE_ITEM} is not valid JSON'
    if not state['baseline_current']:
        return f'baseline {BASELINE_ITEM} is older than the template'
    return ''


def scaffold_settings(claude_dir: Path, *, sync: bool) -> dict:
    """Create .claude/settings.json when missing; preview or apply a template merge otherwise.

    Returns a dict: ``result`` (the scaffold-result record), ``orchestrator_default``,
    ``warnings``, ``notes`` (informational lines), ``changes``, ``drift``, ``baseline``,
    ``synced``, ``baseline_written``, ``backup``, ``error`` and ``template``.
    """
    target = claude_dir / settings_merge.SETTINGS_NAME
    baseline = claude_dir / settings_merge.BASELINE_NAME
    template_file = settings_merge.template_path(PLUGIN_ROOT)
    state = settings_merge.evaluate(claude_dir, template_file)
    template = state['template']
    out: dict = {
        'result': None,
        'orchestrator_default': False,
        'warnings': [],
        'notes': [],
        'changes': [],
        'drift': False,
        'baseline': state['baseline'],
        'synced': False,
        'baseline_written': False,
        'backup': None,
        'error': None,
        'template': str(template_file),
    }
    if os.environ.get(settings_merge.TEMPLATE_ENV):
        out['notes'].append(
            f'{settings_merge.TEMPLATE_ENV} is set: using the settings template {template_file} '
            f"instead of the plugin's."
        )

    # -- missing: create from the template, and record the template as the baseline ----------
    if not state['present']:
        if not template_file.is_file():
            out['warnings'].append(
                f'{SETTINGS_ITEM} is missing and its template was not found ({template_file}), '
                f'so the orchestrator is not the default agent in this project.'
            )
            out['result'] = _result(SETTINGS_ITEM, SKIPPED, f'template not found: {template_file}')
            return out
        shutil.copyfile(template_file, target)
        detail = 'copied from templates/settings.json; restart the session to apply it'
        if template is None:
            out['warnings'].append(
                f'The settings template {state["template_problem"]}, so no baseline '
                f'({BASELINE_ITEM}) was written.'
            )
        else:
            _write_text(baseline, settings_merge.dump(template))
            out['baseline_written'] = True
            out['baseline'] = settings_merge.BASELINE_PRESENT
            detail += f' (baseline recorded in {BASELINE_ITEM})'
        out['orchestrator_default'] = _agent_of(template) == ORCHESTRATOR_AGENT
        out['result'] = _result(SETTINGS_ITEM, CREATED, detail)
        return out

    # -- present but unreadable: never modify it ------------------------------------------
    if state['project'] is None:
        out['error'] = f'{SETTINGS_ITEM} {state["project_problem"]}'
        out['warnings'].append(
            _agent_warning(
                f'it {state["project_problem"]}',
                'Fix the JSON by hand; the settings merge is skipped until the file parses.',
            )
        )
        out['result'] = _result(
            SETTINGS_ITEM, EXISTS, 'present but not a valid JSON object; left untouched'
        )
        return out

    agent = _agent_of(state['project'])
    out['orchestrator_default'] = agent == ORCHESTRATOR_AGENT
    reason = f'its "agent" is "{agent}"' if agent else 'it does not set "agent"'

    # -- present, but no usable template: cannot compare ------------------------------------
    if template is None:
        if not out['orchestrator_default']:
            out['warnings'].append(
                _agent_warning(reason, f'Add "agent": "{ORCHESTRATOR_AGENT}" to it.')
            )
        out['result'] = _result(
            SETTINGS_ITEM,
            EXISTS,
            f'already present; drift not checked (template {state["template_problem"]})',
        )
        return out

    out['changes'] = settings_merge.sort_changes(state['changes'])
    out['drift'] = state['drift']
    baseline_note = _baseline_note(state)

    # -- present, nothing to merge ----------------------------------------------------------
    if not state['drift']:
        detail = 'already present; no drift from the template'
        if baseline_note and sync:
            _write_text(baseline, settings_merge.dump(template))
            out['baseline_written'] = True
            out['changes'] = []
            detail += f'; baseline recorded in {BASELINE_ITEM}'
        elif baseline_note:
            detail += f'; {baseline_note}'
            out['notes'].append(
                f'{baseline_note[0].upper()}{baseline_note[1:]}. It is written by the next '
                f'settings sync (--sync-settings); nothing was written this run.'
            )
        if not out['orchestrator_default']:
            out['warnings'].append(
                _agent_warning(reason, f'Add "agent": "{ORCHESTRATOR_AGENT}" to it.')
            )
        out['result'] = _result(SETTINGS_ITEM, EXISTS, detail)
        return out

    summary = settings_merge.summarize(state['changes'])
    merged_default = _agent_of(state['merged']) == ORCHESTRATOR_AGENT

    # -- present with drift: preview only ---------------------------------------------------
    if not sync:
        if not out['orchestrator_default']:
            fix = (
                f'Syncing the settings (the {SCAFFOLD_SKILL} skill, or --sync-settings) restores '
                f'"agent": "{ORCHESTRATOR_AGENT}"; to keep a different default agent, set '
                f'"agent" in {LOCAL_ITEM} instead.'
                if merged_default
                else f'Add "agent": "{ORCHESTRATOR_AGENT}" to it.'
            )
            out['warnings'].append(_agent_warning(reason, fix))
        out['result'] = _result(
            SETTINGS_ITEM,
            DRIFT,
            f'differs from the template ({summary}); not changed — preview only',
        )
        return out

    # -- present with drift: apply the merge -------------------------------------------------
    backup = claude_dir / settings_merge.BACKUP_NAME
    shutil.copyfile(target, backup)
    _write_text(target, settings_merge.dump(state['merged']))
    _write_text(baseline, settings_merge.dump(template))
    out['synced'] = True
    out['baseline_written'] = True
    out['backup'] = str(backup)
    out['drift'] = False
    out['orchestrator_default'] = merged_default
    out['result'] = _result(
        SETTINGS_ITEM,
        UPDATED,
        f'merged from the template ({summary}); previous file saved as {BACKUP_ITEM}; '
        f'restart the session to apply it',
    )
    return out


def render_settings_changes(reporter: Reporter, settings: dict) -> None:
    """Print the settings change list (conflicts first) and what to do about it."""
    changes = settings['changes']
    if not changes:
        return
    applied = settings['synced']
    conflicts = sum(1 for change in changes if change['kind'] == settings_merge.CONFLICT)
    kept = sum(1 for change in changes if change['kind'] == settings_merge.KEPT)
    title = (
        f'{SETTINGS_ITEM} — changes applied from the template'
        if applied
        else f'{SETTINGS_ITEM} — changes a sync would make (preview)'
    )
    if not settings['drift'] and not applied:
        title = f'{SETTINGS_ITEM} — entries the plugin no longer manages (nothing to sync)'
    reporter.table(
        title,
        ['Kind', 'Location', 'Project value', 'Template value', 'Note'],
        [
            [
                change['kind'],
                change['path'],
                settings_merge.format_value(change['old']),
                '(kept)'
                if change['kind'] == settings_merge.KEPT
                else settings_merge.format_value(change['new']),
                change['note'],
            ]
            for change in changes
        ],
    )
    if conflicts:
        verb = 'replaced' if applied else 'would replace'
        reporter.warning(
            f'{conflicts} conflict(s): the template value {verb} a value that was changed in '
            f'this project, because the plugin owns {SETTINGS_ITEM}. To keep your own value, '
            f'put it in {LOCAL_ITEM}, which Claude Code layers on top.'
        )
    if kept:
        reporter.info(
            f'{kept} kept: the template dropped the key, but this project changed it, so it '
            f'stays and is no longer managed by the plugin.'
        )
    if settings['baseline'] != settings_merge.BASELINE_PRESENT:
        state = 'missing' if settings['baseline'] == settings_merge.BASELINE_MISSING else 'invalid'
        reporter.info(
            f'The baseline {BASELINE_ITEM} is {state}, so this is an additive merge: entries '
            f'the template removed cannot be detected, and nothing is removed.'
            + (' The baseline has now been written.' if applied else ' A sync writes it.')
        )
    if applied:
        reporter.success(
            f'{SETTINGS_ITEM} synced. The previous file is in {BACKUP_ITEM} (copy it back to '
            f'undo). Restart the session for the settings to take effect.'
        )
    elif settings['drift']:
        reporter.info('Nothing was changed. Run again with --sync-settings to apply the merge.')


def scaffold_settings_local(claude_dir: Path) -> dict[str, str]:
    """Create .claude/settings.local.json with an empty object when it is missing."""
    target = claude_dir / 'settings.local.json'
    if target.exists():
        return _result('.claude/settings.local.json', EXISTS, 'already present; left as-is')
    target.write_text('{}\n', encoding='utf-8')
    return _result('.claude/settings.local.json', CREATED, 'created with {}')


def check(app_dir: Path) -> list[str]:
    """Return why the app needs tcex:up, one line per reason. Writes nothing."""
    claude_dir = app_dir / '.claude'
    reasons: list[str] = []

    expected = ['CLAUDE.md', 'CLAUDE.local.md', SETTINGS_ITEM, LOCAL_ITEM]
    missing = [item for item in expected if not (app_dir / item).exists()]
    if missing:
        reasons.append('project files missing: ' + ', '.join(missing))

    target = app_dir / 'CLAUDE.md'
    default = TEMPLATES_DIR / 'CLAUDE-default.md'
    if target.is_file() and default.is_file() and target.read_bytes() != default.read_bytes():
        reasons.append('CLAUDE.md is out of date')

    state = settings_merge.evaluate(claude_dir, settings_merge.template_path(PLUGIN_ROOT))
    if state['present']:
        if state['project'] is None:
            reasons.append(f'{SETTINGS_ITEM} is not valid JSON')
        elif state['template'] is not None and state['drift']:
            reasons.append(f'{SETTINGS_ITEM} differs from the plugin template')

    states = {t.item: t.state for t in template_files.report(app_dir)}
    missing = [item for item, state in states.items() if state == template_files.MISSING]
    if missing:
        reasons.append('template files missing: ' + ', '.join(missing))
    drifted = [item for item, state in states.items() if state == template_files.DRIFT]
    if drifted:
        reasons.append('differs from the plugin template: ' + ', '.join(drifted))

    harness = test_scaffold.report(app_dir)
    if harness['state'] == test_scaffold.DRIFT or harness['leftovers']:
        reasons.append('the test harness is out of date or old test files remain')
    if client_scaffold.report(app_dir)['state'] == client_scaffold.DRIFT:
        reasons.append('the API client base class is out of date')
    if gitignore_check.missing(app_dir):
        reasons.append('.gitignore is missing plugin entries')
    if not (app_dir / '.venv').is_dir():
        reasons.append('there is no .venv')

    return reasons


def run(
    app_dir: Path,
    *,
    output: OutputMode,
    sync_settings: bool = False,
    sync_gitignore: bool = False,
    sync_templates: list[str] | None = None,
) -> None:
    """Scaffold the per-project files, render the report, and exit (0 ok, 1 on error)."""
    reporter = Reporter.from_mode(output)
    claude_dir = app_dir / '.claude'

    try:
        claude_md = scaffold_claude_md(app_dir)
        claude_local = scaffold_claude_local(app_dir)
        claude_dir_result = scaffold_claude_dir(claude_dir)
        settings_info = scaffold_settings(claude_dir, sync=sync_settings)
        settings_local = scaffold_settings_local(claude_dir)
        templates, template_rows = template_files.scaffold(app_dir, sync=sync_templates)
        harness = test_scaffold.report(app_dir)
        api_client = client_scaffold.report(app_dir)
        ignore_missing = gitignore_check.missing(app_dir)
        gitignore_synced = False
        if sync_gitignore and ignore_missing:
            gitignore_check.append(app_dir, ignore_missing)
            gitignore_synced = True
            ignore_missing = gitignore_check.missing(app_dir)
        plans_tracked = gitignore_check.tracked_plans(app_dir)
    except OSError as ex:
        message = f'could not scaffold {app_dir}: {ex}'
        reporter.error(message)
        reporter.emit_result({'app_dir': str(app_dir), 'error': message}, exit_code=1)

    settings = settings_info['result']
    orchestrator_default = settings_info['orchestrator_default']
    results = [
        claude_md,
        claude_local,
        settings,
        settings_local,
        *template_rows,
        *harness['results'],
        *api_client['results'],
    ]
    # The directory is reported only when this run created it; it is not a file, so it does not
    # count toward `scaffolded` on its own (a file created inside it always does).
    if claude_dir_result['status'] == CREATED:
        results.insert(2, claude_dir_result)

    created = [r['item'] for r in results if r['status'] == CREATED and r['item'] != '.claude/']
    updated = [r['item'] for r in results if r['status'] == UPDATED]
    scaffolded = bool(created)
    settings_created = settings['status'] == CREATED
    warnings = list(settings_info['warnings']) + harness['warnings']
    changes = settings_info['changes']

    reporter.rule(f'TcEx up (tcex plugin {plugin_version.running()})')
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
    render_settings_changes(reporter, settings_info)
    template_drift = [r['item'] for r in template_rows if r['status'] == 'drift']
    if template_drift:
        reporter.info(
            f'{", ".join(template_drift)} differs from the plugin template. Nothing was changed; '
            '--sync-templates updates it (the previous file is kept under .claude/cache/).'
        )
    if sync_settings and not settings_info['synced'] and settings_info['error'] is None:
        reporter.info(f'--sync-settings: {SETTINGS_ITEM} needed no changes.')
    if harness['state'] == test_scaffold.DRIFT:
        reporter.info(
            f'{test_scaffold.HARNESS_ITEM} differs from the plugin harness (app '
            f'{harness["app_version"]}, plugin {harness["plugin_version"]}). Nothing was changed; '
            f'the {TEST_SETUP_SKILL} skill refreshes it.'
        )
    if api_client['state'] == client_scaffold.DRIFT:
        reporter.info(
            f'{client_scaffold.ABC_ITEM} differs from the plugin API client base (app '
            f'{api_client["app_version"]}, plugin {api_client["plugin_version"]}). Nothing was '
            f'changed; the {API_CLIENT_SETUP_SKILL} skill refreshes it.'
        )
    if harness['leftovers']:
        reporter.info(
            f'{len(harness["leftovers"])} test leftover(s) listed above are not needed by the '
            f'harness. Nothing was removed; the {TEST_SETUP_SKILL} skill removes them.'
        )
    if gitignore_synced:
        reporter.success(
            ".gitignore: added the plugin's working-file entries (.claude/plans/, ...)."
        )
    if ignore_missing:
        reporter.warning(
            '.gitignore does not ignore '
            + ', '.join(ignore_missing)
            + ' — plans, caches and local '
            'settings are working files that must not be committed. Nothing was changed; '
            '--sync-gitignore adds them.'
        )
    if plans_tracked:
        reporter.warning(
            f'{len(plans_tracked)} file(s) under .claude/plans/ are committed. Untrack them (they '
            'stay on disk): git rm -r --cached .claude/plans'
        )
    for note in settings_info['notes']:
        reporter.info(note)
    for warning in warnings:
        reporter.warning(warning)

    reporter.emit_result(
        {
            'app_dir': str(app_dir),
            'plugin_root': str(PLUGIN_ROOT),
            'plugin_version': plugin_version.running(),
            'scaffolded': scaffolded,
            'settings_created': settings_created,
            'orchestrator_default': orchestrator_default,
            'settings_drift': settings_info['drift'],
            'settings_changes': changes,
            'settings_conflicts': sum(
                1 for change in changes if change['kind'] == settings_merge.CONFLICT
            ),
            'settings_baseline': settings_info['baseline'],
            'settings_synced': settings_info['synced'],
            'settings_baseline_written': settings_info['baseline_written'],
            'settings_backup': settings_info['backup'],
            'settings_error': settings_info['error'],
            'settings_template': settings_info['template'],
            'template_drift': template_drift,
            'template_diffs': {t.item: t.diff for t in templates if t.item in template_drift},
            'harness': harness['state'],
            'test_setup_needed': harness['state'] == test_scaffold.DRIFT
            or bool(harness['leftovers']),
            'gitignore_missing': ignore_missing,
            'gitignore_synced': gitignore_synced,
            'plans_tracked': plans_tracked,
            'api_client': api_client['state'],
            'api_client_setup_needed': api_client['state'] == client_scaffold.DRIFT,
            'api_client_app_version': api_client['app_version'],
            'api_client_plugin_version': api_client['plugin_version'],
            'harness_app_version': harness['app_version'],
            'harness_plugin_version': harness['plugin_version'],
            'test_leftovers': harness['leftovers'],
            'warnings': warnings,
            'results': results,
        },
        exit_code=0,
    )


def main() -> None:
    """Parse arguments and run the scaffolder."""
    parser = argparse.ArgumentParser(
        description='Bring the plugin-managed project files up, or up to date (tcex:up).',
    )
    parser.add_argument(
        '--app-dir',
        type=Path,
        default=None,
        help='Root directory of the app (default: current directory)',
    )
    parser.add_argument(
        '--check',
        action='store_true',
        help='Write nothing; print why the app needs tcex:up, or nothing when it does not',
    )
    parser.add_argument(
        '--sync-settings',
        action='store_true',
        help=(
            'Apply the previewed template merge to .claude/settings.json (saves the previous '
            'file as .claude/settings.json.bak). Default: preview only'
        ),
    )
    parser.add_argument(
        '--sync-templates',
        nargs='*',
        choices=[*template_files.FILES, []],
        metavar='FILE',
        help=(
            'Update drifted template files (all, or those named): .pre-commit-config.yaml is '
            'replaced, .gitignore is merged. Default: report only'
        ),
    )
    parser.add_argument(
        '--sync-gitignore',
        action='store_true',
        help="Append the plugin's working-file entries (.claude/plans/, ...) to .gitignore",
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

    if args.check:
        for reason in check(app_dir):
            sys.stdout.write(f'- {reason}\n')
        return

    mode = OutputMode.JSON if args.json else OutputMode.parse(args.output)
    run(
        app_dir,
        output=mode,
        sync_settings=args.sync_settings,
        sync_gitignore=args.sync_gitignore,
        sync_templates=args.sync_templates,
    )


if __name__ == '__main__':
    main()
