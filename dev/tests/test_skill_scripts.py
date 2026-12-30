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
    for part in ('scripts', 'skills/up', 'skills/release-check', 'skills/spec-sync', 'skills/cleanup')
]

import tcex_check_release
import tcex_cleanup
import gitignore_check
import tcex_init
import tcex_package_excludes
import template_files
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
    assert (result['status'], result['findings']) == (
        tcex_check_release.FAIL,
        ['.claude', 'commit-message.txt'],
    )
    write(tmp_path, 'tcex.json', {'package': {'excludes': ['.claude', 'CLAUDE.local.md', 'commit-message.txt']}})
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


# -- package excludes ------------------------------------------------------------------------


def test_package_excludes_previews_then_changes_only_that_list(tmp_path):
    config = {'package': {'app_name': 'App', 'excludes': ['local-*']}, 'template_name': 'basic'}
    write(tmp_path, 'tcex.json', config)
    args = ['--app-dir', str(tmp_path), '--add', 'env.bak', '.claude']
    assert tcex_package_excludes.main(args) == 0
    assert json.loads((tmp_path / 'tcex.json').read_text()) == config
    assert tcex_package_excludes.main([*args, '--apply']) == 0
    config['package']['excludes'] = ['.claude', 'env.bak', 'local-*']
    assert json.loads((tmp_path / 'tcex.json').read_text()) == config


@pytest.mark.parametrize('pattern', ['*', 'app.py', 'requirements.txt'])
def test_package_excludes_refuses_to_drop_the_app(tmp_path, pattern):
    write(tmp_path, 'tcex.json', {'package': {'excludes': []}})
    assert tcex_package_excludes.main(['--app-dir', str(tmp_path), '--add', pattern]) == 1


# -- packaged template files -----------------------------------------------------------------


def test_template_file_is_created_then_left_alone_until_synced(tmp_path):
    item = '.pre-commit-config.yaml'
    write(tmp_path, '.gitignore', 'mine/\n')
    _, rows = template_files.scaffold(tmp_path)
    assert rows[1]['status'] == 'created'
    write(tmp_path, item, 'repos: []\n')
    found, rows = template_files.scaffold(tmp_path)
    assert rows[1]['status'] == 'drift' and '-repos: []' in found[1].diff
    assert (tmp_path / item).read_text() == 'repos: []\n'
    _, rows = template_files.scaffold(tmp_path, sync=[item])
    assert rows[1]['status'] == 'updated'
    assert (tmp_path / '.claude/cache/templates/pre-commit-config.yaml.bak').read_text() == 'repos: []\n'
    assert template_files.report(tmp_path)[1].state == template_files.CURRENT


def test_gitignore_merge_keeps_the_apps_entries_and_unhides_claude(tmp_path):
    write(tmp_path, '.gitignore', '# old\n.claude\ndeps/\nmine\n\n# Custom Exclusion (per App)\n#***\n# notes\n!keep.log\n')
    template_files.scaffold(tmp_path, sync=['.gitignore'])
    merged = (tmp_path / '.gitignore').read_text()
    assert merged.endswith('#*************************************************\nmine\n# notes\n!keep.log\n')
    assert '.claude' not in merged.splitlines()
    assert template_files.report(tmp_path)[0].state == template_files.CURRENT
    assert gitignore_check.missing(tmp_path) == []


# -- cleanup ---------------------------------------------------------------------------------


def test_cleanup_removes_only_real_pylint_comments(tmp_path):
    source = (
        '# pylint: disable=no-member\r\n'
        'x = 1  # pylint: disable=invalid-name\r\n'
        "y = '# pylint: keep'  # noqa: Q000  #pylint:disable=all\r\n"
        'z = 2  # pylint: disable=x  # type: ignore\r\n'
    )
    (tmp_path / 'app.py').write_bytes(source.encode())
    write(tmp_path, 'deps/vendored.py', '# pylint: skip-file\n')
    assert tcex_cleanup.main(['--app-dir', str(tmp_path)]) == 0
    assert (tmp_path / 'app.py').read_bytes() == source.encode()
    assert tcex_cleanup.main(['--app-dir', str(tmp_path), '--apply']) == 0
    assert (tmp_path / 'app.py').read_bytes() == (
        b"x = 1\r\ny = '# pylint: keep'  # noqa: Q000\r\nz = 2  # type: ignore\r\n"
    )
    assert (tmp_path / 'deps/vendored.py').read_text() == '# pylint: skip-file\n'


# -- exception audit -------------------------------------------------------------------------


def test_audit_wants_the_traceback_in_the_message_and_skips_managed_files(tmp_path):
    def block(call):
        return f'try:\n    pass\nexcept ValueError:\n    {call}\n'

    write(tmp_path, 'good.py', block("self.log.error(\n        f'x {traceback.format_exc()}'\n    )"))
    write(tmp_path, 'exc.py', block("self.log.exception('x')"))
    write(tmp_path, 'bare.py', block("self.log.error('x')"))
    write(tmp_path, 'api_client/client_abc.py', block('pass'))
    result = tcex_check_release.check_exceptions(tmp_path)
    found = {(f['file'], f['kind']) for f in result['findings']['warnings']}
    assert found == {('exc.py', 'log-exception'), ('bare.py', 'log-without-traceback')}
    assert result['findings']['blockers'] == []


def test_optional_template_is_used_only_when_packaged(tmp_path, monkeypatch):
    templates = tmp_path / 'templates'
    app = tmp_path / 'app'
    app.mkdir()
    for name in ('gitignore', 'pre-commit-config.yaml'):
        write(templates, name, 'x\n')
    monkeypatch.setattr(template_files, 'TEMPLATES_DIR', templates)
    assert '.gitlab-ci.yml' not in [t.item for t in template_files.report(app)]
    write(templates, 'gitlab-ci.yml', 'stages: []\n')
    template_files.scaffold(app)
    assert (app / '.gitlab-ci.yml').read_text() == 'stages: []\n'
    write(app, '.gitlab-ci.yml', 'mine\n')
    template_files.scaffold(app)
    assert (app / '.gitlab-ci.yml').read_text() == 'mine\n'
    template_files.scaffold(app, sync=['.gitlab-ci.yml'])
    assert (app / '.gitlab-ci.yml').read_text() == 'stages: []\n'
