#!/usr/bin/env python3
"""TcEx App Configuration Validator.

Validates ``app_spec.yml`` and any generated config files (``install.json``, ``layout.json``,
``tcex.json``) against their JSON Schemas in one consolidated pass, using ``check-jsonschema``
from the app's ``.venv`` (part of the dev toolchain the tcex:setup skill installs, pinned;
this script never installs packages itself).

Run with the project interpreter::

    .venv/bin/python <plugin root>/skills/spec-sync/tcex_validate.py [OPTIONS]

This script imports the shared reporter from ``scripts/skill_io.py`` at the plugin root (do not delete it).
"""

from __future__ import annotations

# standard library
import re
import subprocess
import sys
from pathlib import Path
from typing import Annotated

import typer
import yaml

# Shared helper lives in <plugin root>/scripts — see scripts/README.md (do not delete).
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from skill_io import OutputMode, Reporter

SKILL_DIR = Path(__file__).resolve().parent
SCHEMAS_DIR = SKILL_DIR / 'schemas'

# Files validated in order: (file_name, schema_name, generated).
# generated=True means the file is produced by spec-tool; skipped with --pre-spec-tool.
VALIDATIONS: list[tuple[str, str, bool]] = [
    ('app_spec.yml', 'app_spec_yml.schema.json', False),
    ('install.json', 'install_json.schema.json', True),
    ('layout.json', 'layout_json.schema.json', True),
    ('tcex.json', 'tcex_json.schema.json', True),
]

_STATUS_ICON = {'PASS': '✓', 'FAIL': '✗', 'SKIP': '-', 'ERROR': '!'}


def _ensure_check_jsonschema(app_dir: Path, reporter: Reporter) -> Path:
    """Return ``.venv/bin/check-jsonschema``; exit with a setup hint when it is missing."""
    existing = app_dir / '.venv' / 'bin' / 'check-jsonschema'
    if existing.is_file():
        return existing
    message = (
        'check-jsonschema is not installed in .venv, so the config files cannot be validated. '
        'It is part of the dev toolchain: run the tcex:setup skill (it installs the pinned '
        'version after you agree).'
    )
    reporter.error(message)
    reporter.emit_result(
        {'app_dir': str(app_dir), 'error': 'check-jsonschema missing', 'setup': 'tcex:setup'},
        exit_code=1,
    )
    return existing


def _validate_file(check_jsonschema: Path, target: Path, schema: Path) -> tuple[bool, str]:
    """Run ``check-jsonschema`` on one file. Returns ``(passed, combined_output)``."""
    result = subprocess.run(
        [str(check_jsonschema), '--schemafile', str(schema), str(target)],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode == 0, (result.stdout + result.stderr).strip()


def _collect_results(
    app_dir: Path, *, pre_spec_tool: bool, reporter: Reporter
) -> list[dict[str, str]]:
    """Validate every applicable file and return one result record per file."""
    check_jsonschema = _ensure_check_jsonschema(app_dir, reporter)
    results: list[dict[str, str]] = []
    for file_name, schema_name, generated in VALIDATIONS:
        if pre_spec_tool and generated:
            continue
        target = app_dir / file_name
        schema = SCHEMAS_DIR / schema_name
        if not target.exists():
            results.append({'file': file_name, 'status': 'SKIP', 'detail': 'file not found'})
        elif not schema.exists():
            results.append(
                {'file': file_name, 'status': 'ERROR', 'detail': f'schema not found: {schema}'}
            )
        else:
            passed, output = _validate_file(check_jsonschema, target, schema)
            results.append(
                {
                    'file': file_name,
                    'status': 'PASS' if passed else 'FAIL',
                    'detail': '' if passed else output,
                }
            )
    return results


def _evaluate_deprecates(data: dict) -> tuple[str, str]:
    """Apply the deprecatesApps-per-major rule to parsed app_spec data. Returns (status, detail)."""
    program_version = str(data.get('programVersion', '')).strip()
    package_name = str(data.get('packageName', '')).strip()
    deprecates = data.get('deprecatesApps') or []

    version_match = re.match(r'^(\d+)\.', program_version)
    if not version_match:
        return 'ERROR', f'unparseable programVersion: {program_version!r}'
    major = int(version_match.group(1))
    if major <= 1:
        return 'PASS', f'major version {major} - rule not applicable'
    if not package_name:
        return 'ERROR', 'packageName missing; cannot derive entries'

    base_name = package_name.replace('_', ' ')
    required = [f'{base_name} v{prior}' for prior in range(1, major)]
    missing = [entry for entry in required if entry not in deprecates]
    if missing:
        listed = ', '.join(repr(entry) for entry in missing)
        return 'FAIL', f'deprecatesApps missing required entries: {listed}'
    return 'PASS', f'all {len(required)} prior-version entries present'


def _check_deprecates_apps(app_dir: Path) -> dict[str, str]:
    """Verify ``deprecatesApps`` lists each prior major version when programVersion major > 1.

    The expected entry name is derived from ``packageName``: underscores become spaces and
    ``' v<major>'`` is appended (e.g. ``TCPB_-_Vault`` -> ``'TCPB - Vault v1'``). For a
    programVersion with major ``M``, ``deprecatesApps`` must contain an entry for every prior
    major ``1 .. M-1`` (extra entries are allowed). Major 1 is not applicable.
    """
    name = 'app_spec.yml:deprecatesApps'
    spec = app_dir / 'app_spec.yml'
    if not spec.is_file():
        return {'file': name, 'status': 'SKIP', 'detail': 'app_spec.yml not found'}

    try:
        data = yaml.safe_load(spec.read_text(encoding='utf-8')) or {}
    except yaml.YAMLError as exc:
        return {'file': name, 'status': 'ERROR', 'detail': f'could not parse app_spec.yml: {exc}'}

    status, detail = _evaluate_deprecates(data)
    return {'file': name, 'status': status, 'detail': detail}


def _tc_action_values(data: dict) -> list[str] | None:
    """Return the ``tc_action`` param's ``validValues``, or ``None`` if there is no such param.

    Params live under ``sections[].params[]``; the action-selector param is the one named
    ``tc_action`` (a Choice whose validValues are the action names).
    """
    for section in data.get('sections') or []:
        if not isinstance(section, dict):
            continue
        for param in section.get('params') or []:
            if isinstance(param, dict) and param.get('name') == 'tc_action':
                return [str(v) for v in (param.get('validValues') or [])]
    return None


def _evaluate_note_per_action(data: dict) -> tuple[str, str]:
    """Apply the notePerAction-completeness rule to parsed app_spec data. Returns (status, detail).

    Only applies when a ``tc_action`` Choice param is present. Every one of its ``validValues``
    must have a ``notePerAction`` entry whose ``action`` matches **exactly** (capitalisation and
    spacing), and there must be no stale entries for actions that are not in ``validValues``.
    This is the deterministic structural check; whether each ``note`` is a meaningful sentence is
    a judgment call left to the reviewer (see the SKILL.md checklist), not enforced here.
    """
    actions = _tc_action_values(data)
    if actions is None:
        return 'PASS', 'no tc_action param - rule not applicable'

    notes = data.get('notePerAction') or []
    note_actions = [str(n.get('action', '')) for n in notes if isinstance(n, dict)]
    action_set, note_set = set(actions), set(note_actions)

    missing = [a for a in actions if a not in note_set]
    orphan = [a for a in note_actions if a not in action_set]

    problems = []
    if missing:
        problems.append(f'missing notePerAction entries for: {", ".join(repr(a) for a in missing)}')
    if orphan:
        problems.append(
            f'stale notePerAction entries (no matching action): {", ".join(repr(a) for a in orphan)}'
        )
    if problems:
        return 'FAIL', '; '.join(problems)
    return 'PASS', f'all {len(actions)} tc_action value(s) have a matching notePerAction entry'


def _check_note_per_action(app_dir: Path) -> dict[str, str]:
    """Verify ``notePerAction`` is complete against the ``tc_action`` ``validValues``.

    The app_spec schema marks ``notePerAction`` optional, so schema validation passes even when it
    is missing. This cross-field rule catches that: when a ``tc_action`` param exists, every action
    must have a matching ``notePerAction`` entry (and no stale entries).
    """
    name = 'app_spec.yml:notePerAction'
    spec = app_dir / 'app_spec.yml'
    if not spec.is_file():
        return {'file': name, 'status': 'SKIP', 'detail': 'app_spec.yml not found'}

    try:
        data = yaml.safe_load(spec.read_text(encoding='utf-8')) or {}
    except yaml.YAMLError as exc:
        return {'file': name, 'status': 'ERROR', 'detail': f'could not parse app_spec.yml: {exc}'}

    status, detail = _evaluate_note_per_action(data)
    return {'file': name, 'status': status, 'detail': detail}


def _evaluate_app_spec_rules(data: dict) -> list[tuple[str, str, str]]:
    """Deterministic ``app_spec.yml`` value checks. Returns one ``(rule, status, detail)`` per rule.

    These are structural/value rules the JSON schema does not enforce — the script half of the
    configuration semantic checklist. Whether a note/label is *meaningful*, and cross-file checks
    against ``app.py``/``app_inputs.py``, remain the reviewer's judgment.
    """
    out: list[tuple[str, str, str]] = []

    # labels — at least one entry (empty `labels: []` is treated as missing).
    labels = data.get('labels')
    if isinstance(labels, list) and labels:
        out.append(('labels', 'PASS', f'{len(labels)} label(s) present'))
    else:
        out.append(('labels', 'FAIL', 'labels is empty/missing — at least one label is required'))

    # NOTE: "features must not list auto-managed defaults" is intentionally NOT checked here.
    # spec-tool *writes those defaults back into app_spec.yml* on regeneration, so their presence
    # is normal post-spec-tool and indistinguishable from a hand-add — checking it false-positives
    # on every regenerated app. It stays an authoring guideline in SKILL.md, not a scripted rule.

    # appId — present and not a nil/placeholder UUID (schema checks format, not placeholder-ness).
    app_id = str(data.get('appId', '')).strip()
    if not app_id:
        out.append(('appId', 'FAIL', 'appId is missing'))
    elif set(app_id) <= {'0', '-'}:
        out.append(('appId', 'FAIL', f'appId is a nil/placeholder UUID: {app_id!r}'))
    else:
        out.append(('appId', 'PASS', 'appId is set (non-placeholder)'))

    # releaseNotes — an entry must exist for the current programVersion. (Note *quality* is judgment.)
    program_version = str(data.get('programVersion', '')).strip()
    notes = data.get('releaseNotes') or []
    versions = [
        str(e.get('version', '')).strip().split()[0]  # version may be "2.1.0 (2026-06-19)"
        for e in (notes if isinstance(notes, list) else [])
        if isinstance(e, dict) and e.get('version')
    ]
    if not program_version:
        out.append(('releaseNotes', 'ERROR', 'programVersion missing; cannot check releaseNotes'))
    elif program_version in versions:
        out.append(('releaseNotes', 'PASS', f'releaseNotes has an entry for {program_version}'))
    else:
        have = ', '.join(versions) or 'none'
        out.append(
            (
                'releaseNotes',
                'FAIL',
                f'no releaseNotes entry for programVersion {program_version} (have: {have})',
            )
        )
    return out


def _check_app_spec_rules(app_dir: Path) -> list[dict[str, str]]:
    """Run the deterministic app_spec.yml value rules; one result record per rule."""
    spec = app_dir / 'app_spec.yml'
    if not spec.is_file():
        return [
            {'file': 'app_spec.yml:rules', 'status': 'SKIP', 'detail': 'app_spec.yml not found'}
        ]
    try:
        data = yaml.safe_load(spec.read_text(encoding='utf-8')) or {}
    except yaml.YAMLError as exc:
        return [
            {
                'file': 'app_spec.yml:rules',
                'status': 'ERROR',
                'detail': f'could not parse app_spec.yml: {exc}',
            }
        ]
    return [
        {'file': f'app_spec.yml:{rule}', 'status': status, 'detail': detail}
        for rule, status, detail in _evaluate_app_spec_rules(data)
    ]


# The platform (Feed Deployer) reserves the variable `owner` for the ThreatConnect owner a job
# writes to. These spellings, compared without case and underscores, are mistakes for it.
OWNER_PARAM = 'owner'
OWNER_LOOKALIKES = frozenset({'tcowner', 'tcownername', 'ownername'})


def _read_mapping(path: Path) -> dict:
    """Parse a YAML or JSON file, returning {} when it is missing or not a mapping."""
    try:
        data = yaml.safe_load(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        return {}  # unreadable files are reported by the schema checks
    return data if isinstance(data, dict) else {}


def _dicts(value: object) -> list[dict]:
    """Return the mappings in a list, ignoring anything else."""
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _misnamed_owners(params: list[dict], source_names: set[str]) -> list[str]:
    """Return the names of params that should be called `owner`."""
    names = [str(p.get('name', '')) for p in params]
    if OWNER_PARAM in names:
        return []
    return [
        name
        for name, param in zip(names, params)
        if name.replace('_', '').lower() in OWNER_LOOKALIKES
        or str(param.get('default')) in source_names
    ]


def _check_job_owner(app_dir: Path, *, pre_spec_tool: bool) -> dict[str, str]:
    """Check that a job (Organization) app names its owner variable `owner`."""
    record = {'file': 'job-owner-variable', 'status': 'SKIP', 'detail': 'not a job app'}
    spec = _read_mapping(app_dir / 'app_spec.yml')
    install = _read_mapping(app_dir / 'install.json')
    level = str(spec.get('runtimeLevel') or install.get('runtimeLevel') or '')
    if level.lower() != 'organization':
        return record

    organization = spec.get('organization')
    feeds = _dicts(organization.get('feeds')) if isinstance(organization, dict) else []
    source_names = {str(f['sourceName']) for f in feeds if f.get('sourceName')}

    # (where, params) for every place a job variable is declared
    declared = [
        ('app_spec.yml inputs', [p for s in _dicts(spec.get('sections')) for p in _dicts(s.get('params'))])
    ]
    for feed in feeds:
        job = feed.get('job')
        if isinstance(job, dict):
            declared.append((f'app_spec.yml {feed.get("jobFile", "feed job")}', _dicts(job.get('params'))))
    if not pre_spec_tool:
        declared.append(('install.json', _dicts(install.get('params'))))
        for path in sorted(app_dir.glob('*job.json')):
            declared.append((path.name, _dicts(_read_mapping(path).get('params'))))

    problems = [
        f'{where}: rename "{name}" to "{OWNER_PARAM}"'
        for where, params in declared
        for name in _misnamed_owners(params, source_names)
    ]
    if not problems:
        record.update(status='PASS', detail='no misnamed owner variable')
        return record
    record.update(
        status='FAIL',
        detail='\n'.join(problems)
        + f'\nThe platform reserves the variable "{OWNER_PARAM}" for the ThreatConnect owner '
        'of a job (Feed Deployer relies on it). Rename it in app_spec.yml and in the app code, '
        'then regenerate. Jobs already configured with the old name need to be set up again.',
    )
    return record


def _render(app_dir: Path, results: list[dict[str, str]], reporter: Reporter) -> None:
    """Render the human-facing summary table and any failure detail."""
    reporter.rule(f'TcEx Configuration Validator — {app_dir}')
    rows = [[_STATUS_ICON.get(r['status'], '?'), r['file'], r['status']] for r in results]
    reporter.table('', ['', 'File', 'Status'], rows)
    for record in results:
        if record['status'] in ('FAIL', 'ERROR') and record['detail']:
            reporter.error(f'{record["file"]}:\n{record["detail"]}')


def run(app_dir: Path, *, pre_spec_tool: bool, output: OutputMode) -> None:
    """Validate the app's config files and emit the result, then exit with 0 (pass) or 1 (fail)."""
    reporter = Reporter.from_mode(output)
    results = _collect_results(app_dir, pre_spec_tool=pre_spec_tool, reporter=reporter)
    results.append(_check_deprecates_apps(app_dir))
    results.append(_check_note_per_action(app_dir))
    results.extend(_check_app_spec_rules(app_dir))
    results.append(_check_job_owner(app_dir, pre_spec_tool=pre_spec_tool))
    any_failed = any(r['status'] in ('FAIL', 'ERROR') for r in results)

    _render(app_dir, results, reporter)
    if any_failed:
        failed = ', '.join(r['file'] for r in results if r['status'] in ('FAIL', 'ERROR'))
        reporter.error(f'Validation failed for: {failed}. Fix the errors above before proceeding.')
    else:
        reporter.success('All present files passed schema validation.')

    payload = {
        'app_dir': str(app_dir),
        'pre_spec_tool': pre_spec_tool,
        'results': results,
        'passed': not any_failed,
    }
    reporter.emit_result(payload, exit_code=1 if any_failed else 0)


app = typer.Typer(add_completion=False, help=__doc__)


@app.command()
def main(
    app_dir: Annotated[
        Path | None, typer.Option('--app-dir', help='Root directory of the app (default: cwd).')
    ] = None,
    pre_spec_tool: Annotated[
        bool,
        typer.Option('--pre-spec-tool', help='Only validate app_spec.yml; skip generated files.'),
    ] = False,
    output: Annotated[
        OutputMode,
        typer.Option('--output', case_sensitive=False, help='Output mode for the report.'),
    ] = OutputMode.AUTO,
) -> None:
    """Validate TcEx app config files against their JSON Schemas."""
    resolved = (app_dir or Path.cwd()).resolve()
    if not resolved.is_dir():
        typer.echo(f'Error: --app-dir {resolved} is not a directory.', err=True)
        raise typer.Exit(1)
    run(resolved, pre_spec_tool=pre_spec_tool, output=output)


if __name__ == '__main__':
    app()
