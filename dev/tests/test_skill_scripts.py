"""Tests for the checks in the skill scripts: up --check, release detection, and the app gates."""

import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(ROOT / part)
    for part in ('scripts', 'skills/up', 'skills/release-check', 'skills/spec-sync')
]

import tcex_check_release
import tcex_init
import tcex_validate


def write(app: Path, name: str, content: str | dict = '') -> None:
    path = app / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content if isinstance(content, str) else json.dumps(content), encoding='utf-8')


def git(app: Path, *args: str) -> None:
    identity = ['-c', 'user.name=t', '-c', 'user.email=t@example.invalid']
    subprocess.run(['git', *identity, *args], cwd=app, check=True, capture_output=True)


def snapshot(app: Path) -> dict:
    return {str(p): p.read_bytes() if p.is_file() else None for p in app.rglob('*')}


# -- up --check ------------------------------------------------------------------------------


def test_check_reports_a_fresh_app_and_writes_nothing(tmp_path):
    write(tmp_path, 'install.json', {})
    before = snapshot(tmp_path)
    reasons = tcex_init.check(tmp_path)
    assert any(r.startswith('project files missing') for r in reasons)
    assert 'there is no .venv' in reasons
    assert snapshot(tmp_path) == before


def test_check_is_silent_after_up(tmp_path):
    write(tmp_path, 'install.json', {})
    with pytest.raises(SystemExit):
        tcex_init.run(tmp_path, output=tcex_init.OutputMode.PLAIN, sync_gitignore=True)
    (tmp_path / '.venv').mkdir()
    assert tcex_init.check(tmp_path) == []


# -- release detection -----------------------------------------------------------------------


@pytest.mark.parametrize('branch', ['main', 'master'])
def test_release_is_a_version_change_from_the_main_branch(tmp_path, branch):
    assert tcex_check_release.detect_release(tmp_path)['release'] is None
    git(tmp_path, 'init', '-q', '-b', branch)
    write(tmp_path, 'app_spec.yml', 'programVersion: 1.0.0\n')
    git(tmp_path, 'add', '-A')
    git(tmp_path, 'commit', '-qm', 'initial')
    assert tcex_check_release.detect_release(tmp_path)['release'] is False
    write(tmp_path, 'app_spec.yml', 'programVersion: 1.1.0\n')
    assert tcex_check_release.detect_release(tmp_path)['release'] is True


# -- package contents ------------------------------------------------------------------------


def test_package_contents_fails_until_claude_files_are_excluded(tmp_path):
    write(tmp_path, 'CLAUDE.local.md')
    write(tmp_path, '.claude/settings.local.json', {})
    write(tmp_path, 'tcex.json', {'package': {'excludes': ['CLAUDE.local.md']}})
    result = tcex_check_release.check_package_contents(tmp_path)
    assert (result['status'], result['findings']) == (tcex_check_release.FAIL, ['.claude'])
    write(tmp_path, 'tcex.json', {'package': {'excludes': ['.claude', 'CLAUDE.local.md']}})
    assert tcex_check_release.check_package_contents(tmp_path)['status'] == tcex_check_release.PASS


# -- job owner variable ----------------------------------------------------------------------


def owner_status(app: Path, level: str, *params: dict) -> str:
    write(app, 'install.json', {'runtimeLevel': level, 'params': list(params)})
    return tcex_validate._check_job_owner(app, pre_spec_tool=False)['status']


@pytest.mark.parametrize(
    ('level', 'names', 'expected'),
    [
        ('Organization', ['owner'], 'PASS'),
        ('Organization', ['tc_owner'], 'FAIL'),
        ('Organization', ['tcOwner'], 'FAIL'),
        ('Organization', ['owner', 'tc_owner'], 'PASS'),
        ('Organization', ['api_key'], 'PASS'),
        ('Playbook', ['tc_owner'], 'SKIP'),
    ],
)
def test_job_owner_name(tmp_path, level, names, expected):
    assert owner_status(tmp_path, level, *({'name': name} for name in names)) == expected


def test_job_owner_is_recognized_by_its_source_name_default(tmp_path):
    write(
        tmp_path,
        'app_spec.yml',
        'runtimeLevel: Organization\n'
        'organization:\n'
        '  feeds:\n'
        '  - sourceName: Acme Alerts\n'
        '    jobFile: acme.job.json\n'
        '    job:\n'
        '      params:\n'
        '      - {name: destination, default: Acme Alerts}\n',
    )
    result = tcex_validate._check_job_owner(tmp_path, pre_spec_tool=True)
    assert result['status'] == 'FAIL'
    assert 'rename "destination" to "owner"' in result['detail']


# -- package archive -------------------------------------------------------------------------


def build_package(app: Path, *names: str) -> None:
    (app / 'target').mkdir(exist_ok=True)
    with zipfile.ZipFile(app / 'target' / 'App_v1.tcx', 'w') as archive:
        for name in names:
            archive.writestr(f'App_v1/{name}', 'x')


@pytest.mark.parametrize(
    'name',
    ['.env', 'env.bak', 'prod.env', 'log/app.log', 'debug.log', 'key.pem', 'app.py.bak',
     '.claude/settings.local.json', 'CLAUDE.local.md'],
)
def test_package_archive_fails_on_files_that_must_not_ship(tmp_path, name):
    build_package(tmp_path, 'app.py', name)
    result = tcex_check_release.check_package_archive(tmp_path)
    assert result['status'] == tcex_check_release.FAIL
    assert [f['file'] for f in result['findings']] == [name]


def test_package_archive_ignores_vendored_files_and_warns_on_untracked(tmp_path):
    git(tmp_path, 'init', '-q', '-b', 'main')
    write(tmp_path, 'app.py', 'x')
    git(tmp_path, 'add', 'app.py')
    build_package(tmp_path, 'app.py', 'deps/certifi/cacert.pem', 'scratch.csv')
    result = tcex_check_release.check_package_archive(tmp_path)
    assert result['status'] == tcex_check_release.WARNING
    assert [(f['file'], f['reason']) for f in result['findings']] == [
        ('scratch.csv', 'not tracked by git')
    ]


def test_package_archive_is_skipped_without_a_package(tmp_path):
    result = tcex_check_release.check_package_archive(tmp_path)
    assert result['status'] == tcex_check_release.SKIP
