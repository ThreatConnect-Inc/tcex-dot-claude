"""Run pytest for an app and turn its JUnit XML into structured results.

IMPORTANT — DO NOT DELETE. Imported at runtime by ``skills/test-run/tcex_test_run.py`` and
``skills/test-migrate/tcex_test_migrate.py`` (each adds this directory to ``sys.path``). It is a
library, not a command, so it has no ``__main__`` block. See ``scripts/README.md``.

Standard library only. pytest runs in a subprocess with the same interpreter as the calling script
(the app's ``.venv/bin/python``), from the app root, with ``PYTHONPATH`` removed: the app's
``tests/conftest.py`` sets up ``sys.path`` itself, and a ``PYTHONPATH`` that names ``deps_tests``
would defeat the harness's isolation from ``.venv``.

Credentials never reach the caller: after pytest exits, every value from the app's ``.env`` is
masked as ``***<NAME>***`` in the JUnit XML and the console log on disk, before anything parses
them. Callers (and the agent reading their output or those files) see names, never values.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

PASSED = 'passed'
FAILED = 'failed'
ERROR = 'error'
SKIPPED = 'skipped'

_PARAM_ID = re.compile(r'\[(?P<id>.*)\]$')

# pytest exit codes (https://docs.pytest.org/en/stable/reference/exit-codes.html)
EXIT_MEANING = {
    0: 'all tests passed',
    1: 'some tests failed',
    2: 'interrupted',
    3: 'internal error',
    4: 'usage or collection error',
    5: 'no tests collected',
}


MIN_SECRET_LENGTH = 6  # shorter values (ports, flags) are too common to mask safely


def read_dotenv(env_file: Path) -> dict[str, str]:
    """KEY=VALUE pairs from an app .env (same rules as the harness's load_dotenv).

    The values are for passing to a child process and for masking only: never print them.
    """
    if not env_file.is_file():
        return {}
    values = {}
    for raw in env_file.read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        name, _, value = line.removeprefix('export ').partition('=')
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in '"\'':
            value = value[1:-1]
        if name.strip():
            values[name.strip()] = value
    return values


def redact(text: str, secrets: dict[str, str]) -> str:
    """Replace each secret value in text with ***<NAME>***, longest first."""
    for name, value in sorted(secrets.items(), key=lambda item: -len(item[1])):
        if len(value) >= MIN_SECRET_LENGTH:
            text = text.replace(value, f'***{name}***')
    return text


def _redact_file(path: Path, secrets: dict[str, str]) -> None:
    if not secrets or not path.is_file():
        return
    text = path.read_text(encoding='utf-8', errors='replace')
    masked = redact(text, secrets)
    if masked != text:
        path.write_text(masked, encoding='utf-8')


def run_pytest(
    app_dir: Path, args: list[str], junit: Path, log: Path, env: dict[str, str] | None = None
) -> int:
    """Run pytest in app_dir, writing JUnit XML to junit and the console output to log.

    Values from the app's .env (and any env passed in) are masked in both files afterwards.
    """
    junit.parent.mkdir(parents=True, exist_ok=True)
    log.parent.mkdir(parents=True, exist_ok=True)
    junit.unlink(missing_ok=True)
    child_env = dict(os.environ)
    child_env.pop('PYTHONPATH', None)
    child_env.update(env or {})
    command = [sys.executable, '-m', 'pytest', *args, f'--junitxml={junit}']
    with log.open('w', encoding='utf-8') as handle:
        handle.write('$ ' + ' '.join(command) + '\n')
        handle.flush()
        completed = subprocess.run(
            command,
            cwd=app_dir,
            env=child_env,
            stdout=handle,
            stderr=subprocess.STDOUT,
            check=False,
        )
    secrets = {**read_dotenv(app_dir / '.env'), **(env or {})}
    secrets.pop('PYTHONPATH', None)
    for path in (junit, log):
        _redact_file(path, secrets)
    return completed.returncode


def log_tail(log: Path, lines: int = 40) -> str:
    """Return the last lines of a pytest console log."""
    if not log.is_file():
        return ''
    return '\n'.join(log.read_text(encoding='utf-8', errors='replace').splitlines()[-lines:])


def _trim(text: str | None, lines: int) -> str:
    if not text:
        return ''
    parts = text.strip().splitlines()
    if len(parts) <= lines:
        return '\n'.join(parts)
    return '\n'.join([*parts[:lines], f'... ({len(parts) - lines} more lines)'])


def parse_junit(junit: Path, *, detail_lines: int = 120) -> list[dict[str, Any]]:
    """Return one record per test case in a pytest JUnit XML file.

    Each record: classname, name, case_id (the parametrize id, or None), outcome
    (passed / failed / error / skipped), message, and details (trimmed traceback text).
    """
    if not junit.is_file():
        return []
    records = []
    for case in ET.parse(junit).getroot().iter('testcase'):
        name = case.get('name', '')
        match = _PARAM_ID.search(name)
        outcome, message, details = PASSED, '', ''
        for tag, tag_outcome in (('failure', FAILED), ('error', ERROR), ('skipped', SKIPPED)):
            child = case.find(tag)
            if child is not None:
                outcome = tag_outcome
                message = child.get('message', '')
                details = _trim(child.text, detail_lines)
                break
        records.append(
            {
                'classname': case.get('classname', ''),
                'name': name,
                'case_id': match.group('id') if match else None,
                'outcome': outcome,
                'message': message,
                'details': details,
            }
        )
    return records


def summarize(records: list[dict[str, Any]]) -> dict[str, int]:
    """Count records by outcome."""
    counts = {PASSED: 0, FAILED: 0, ERROR: 0, SKIPPED: 0}
    for record in records:
        counts[record['outcome']] = counts.get(record['outcome'], 0) + 1
    counts['total'] = len(records)
    return counts
