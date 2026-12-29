"""The harness empties log/tests/ only when tests are really going to run."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

TEMPLATES = Path(__file__).resolve().parents[2] / 'templates' / 'tests'


@pytest.fixture
def app(tmp_path):
    """A minimal app with the harness, one test, and a file left by another run."""
    (tmp_path / 'deps').mkdir()
    (tmp_path / 'tests').mkdir()
    for name in ('_tcex.py', 'conftest.py'):
        shutil.copyfile(TEMPLATES / name, tmp_path / 'tests' / name)
    (tmp_path / 'tests' / '__init__.py').touch()
    (tmp_path / 'tests' / 'test_one.py').write_text(
        'import pytest\n\n\n@pytest.mark.mocked\ndef test_one():\n    pass\n'
    )
    marker = tmp_path / 'log' / 'tests' / 'marker'
    marker.parent.mkdir(parents=True)
    marker.touch()
    return tmp_path


def run_pytest(app: Path, *args: str) -> None:
    env = {k: v for k, v in os.environ.items() if not k.startswith(('PYTEST_', 'PYTHON'))}
    env['PYTHONDONTWRITEBYTECODE'] = '1'
    result = subprocess.run(
        [sys.executable, '-m', 'pytest', '-p', 'no:cacheprovider', *args, 'tests'],
        cwd=app,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode in (0, 5), result.stdout + result.stderr


@pytest.mark.parametrize(
    'option',
    ['--collect-only', '--fixtures', '--fixtures-per-test', '--setup-plan', '--markers', '--help'],
)
def test_listing_keeps_a_running_sessions_files(app, option):
    run_pytest(app, option)
    assert (app / 'log' / 'tests' / 'marker').exists()


def test_a_real_run_starts_with_an_empty_log_folder(app):
    run_pytest(app)
    assert not (app / 'log' / 'tests' / 'marker').exists()
