#!/usr/bin/env python3
"""TcEx App Release Check - mechanical release-readiness audit.

Runs the deterministic portion of a release review and prints a structured report
the tcex:release-reviewer agent reads to make BLOCKER / WARNING / PASS judgments.

It performs five categories of checks:
    A. Pre-commit         - runs the hook suite against all files
    B. Schema validation  - delegates to the tcex:spec-sync validator
    C. Version hygiene    - compares programVersion against the main branch
    D. Exception audit    - enumerates every exit/exception path and flags anti-patterns
    E. Package version    - warns on a package.app_version override in tcex.json (a legacy key)
    F. API client layout  - warns on a micro-SDK submodule or a drifted api_client/client_abc.py
    G. Git hygiene        - warns when .gitignore misses the plugin's working files or plans are
                            committed
    H. Lint tooling       - warns on legacy linter hooks in .pre-commit-config.yaml (ruff does it all)
    I. Package contents   - fails when tcex.json would ship .claude/ or CLAUDE*.md in the app
    J. Package archive    - opens the built .tcx in target/: fails on secrets, logs, and local
                            files; warns on untracked, large, or stale content

The script makes NO judgment about message quality - that is the agent's job. It only
surfaces the facts (every exit message, every except block) in a structured form.

Run with the project interpreter::

    .venv/bin/python <plugin root>/skills/release-check/tcex_check_release.py [OPTIONS]

Exit codes:
    0  all mechanical checks passed (warnings allowed)
    1  at least one mechanical check FAILED (pre-commit failure, schema failure,
       version not bumped, or a BLOCKER-level exception anti-pattern)

This script imports the shared reporter from ``scripts/skill_io.py`` at the plugin root (do not
delete it).
"""

from __future__ import annotations

# standard library
import ast
import json
import zipfile
from fnmatch import fnmatch
import re
import subprocess
import sys
from pathlib import Path
from typing import Annotated, Any

import typer

# Shared helper lives in <plugin root>/scripts - see scripts/README.md (do not delete).
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import gitignore_check
import pylint_comments
from skill_io import OutputMode, Reporter

SKILL_DIR = Path(__file__).resolve().parent
CONFIG_SKILL_DIR = SKILL_DIR.parent / 'spec-sync'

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
# owned by the plugin: the app cannot edit them, so their code is not the app's to fix
PLUGIN_MANAGED = ('api_client/client_abc.py',)

# Source patterns for the exception audit.
RE_ON_EXCEPTION = re.compile(r'@OnException\(\s*exit_msg\s*=\s*([\'"])(.*?)\1')
RE_ON_SUCCESS = re.compile(r'@OnSuccess\(\s*exit_msg\s*=\s*([\'"])(.*?)\1')
RE_EXIT_CALL = re.compile(r'self\.tcex\.exit\.exit\(\s*\d+\s*,\s*(.+?)\)\s*$')
RE_BARE_EXCEPT = re.compile(r'^\s*except\s*:\s*$')
RE_BROAD_EXCEPT = re.compile(r'^\s*except\s+(?:Exception|BaseException)\s*(?:as\s+\w+\s*)?:\s*$')
RE_EXCEPT_ANY = re.compile(r'^\s*except\b')

PASS = 'PASS'
WARNING = 'WARNING'
FAIL = 'FAIL'
SKIP = 'SKIP'

_ICON = {PASS: '✓', WARNING: '!', FAIL: '✗', SKIP: '-'}

# The finding buckets every audited file contributes to (kept in a fixed order).
CHECK_KEYS = (
    'pre_commit',
    'schema',
    'version',
    'exceptions',
    'package_version',
    'api_client_layout',
    'git_hygiene',
    'lint_tooling',
    'package_contents',
    'package_archive',
)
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
    if rel.as_posix() in PLUGIN_MANAGED:
        return True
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
    # A `language: system` hook whose program is not in .venv is an environment gap, not a code
    # failure: say so, so it is fixed with tcex:setup (or the hook replaced), not worked around.
    missing = sorted(set(re.findall(r'Executable `([^`]+)` not found', output)))

    status = PASS if result.returncode == 0 else FAIL
    detail = 'all hooks passed' if status == PASS else f'{len(failed)} hook(s) failed'
    if missing:
        detail += (
            f'; environment gap: {", ".join(missing)} not installed in .venv (a local hook needs '
            'it; install it with tcex:setup, or replace the hook with ruff)'
        )
    return {
        'status': status,
        'detail': detail,
        'findings': failed,
        'missing_executables': missing,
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


# Where the released version is read from, first match wins.
MAIN_REFS = ('main', 'origin/main', 'master', 'origin/master')


def _read_program_version(text: str) -> str | None:
    """Extract the ``programVersion`` value from app_spec.yml text, or ``None``."""
    match = re.search(r'^programVersion:\s*["\']?([^"\'\s]+)', text, re.MULTILINE)
    return match.group(1) if match else None


def detect_release(app_dir: Path) -> dict[str, Any]:
    """Is this change a release: does programVersion differ from the main branch?

    ``release`` is None when the two versions cannot be compared.
    """
    spec = app_dir / 'app_spec.yml'
    local = _read_program_version(spec.read_text(encoding='utf-8')) if spec.is_file() else None
    main_version = _main_program_version(app_dir)
    release = local != main_version if local and main_version else None
    return {'release': release, 'local_version': local, 'main_version': main_version}


def _main_program_version(app_dir: Path) -> str | None:
    """programVersion of app_spec.yml on main (else origin/main), or None when unreadable."""
    for ref in MAIN_REFS:
        result = subprocess.run(
            ['git', 'show', f'{ref}:app_spec.yml'],
            cwd=str(app_dir),
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode == 0:
            return _read_program_version(result.stdout)
    return None


def _major(version: str | None) -> str | None:
    return version.split('.')[0] if version else None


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
    for ref in MAIN_REFS:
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


def check_package_version(app_dir: Path) -> dict[str, Any]:
    """Strong WARNING when tcex.json sets package.app_version.

    `tcex package` names the app folder inside the zip ``<app_name>_<version>``; that name is the
    app's unique key in ThreatConnect (the ATIP database). By default the version is
    ``v<major>`` from programVersion (e.g. ``v2``); ``package.app_version`` overrides it (and the
    ``programName`` spec-tool writes to job.json). It exists for legacy apps released under a
    non-standard key such as ``v2.0``, and spec-tool keeps it when it regenerates tcex.json.

    Once released, the key must not change on a minor or patch release; a major release gets a
    new key anyway. So: on a major bump the override should be removed (the new key becomes
    ``v<major>``); on a minor/patch release it must stay until the next major.
    """
    tcex_json = app_dir / 'tcex.json'
    if not tcex_json.is_file():
        return {'status': SKIP, 'detail': 'tcex.json not found', 'findings': []}
    try:
        data = json.loads(tcex_json.read_text(encoding='utf-8'))
    except ValueError as ex:
        return {'status': FAIL, 'detail': f'tcex.json is not valid JSON: {ex}', 'findings': []}
    package = data.get('package') if isinstance(data, dict) else None
    override = package.get('app_version') if isinstance(package, dict) else None
    if override in (None, ''):
        return {
            'status': PASS,
            'detail': 'no package.app_version override; the package uses v<major>',
            'findings': [],
        }

    spec = app_dir / 'app_spec.yml'
    local = _read_program_version(spec.read_text(encoding='utf-8')) if spec.is_file() else None
    main = _main_program_version(app_dir)
    default = f'v{_major(local)}' if local else 'v<major>'
    name = package.get('app_name') or '<app_name>'
    major_bump = bool(local and main and _major(local) != _major(main))
    if major_bump:
        action = 'remove'
        detail = (
            f'tcex.json sets package.app_version = "{override}" on a MAJOR release '
            f'({main} -> {local}). The app key changes anyway: remove the override so the '
            f'package is {name}_{default}, not {name}_{override}.'
        )
    else:
        action = 'keep'
        known = f' ({main} -> {local})' if main and local else ''
        detail = (
            f'tcex.json sets package.app_version = "{override}": the package key stays '
            f'{name}_{override}. Do NOT remove it on this minor/patch release{known}: the key is '
            f"the app's identity in ThreatConnect and must not change until the next major "
            f'release, when it should be removed (key {name}_v<next major>).'
        )
    return {
        'status': WARNING,
        'detail': detail,
        'findings': [
            {
                'file': 'tcex.json',
                'key': 'package.app_version',
                'value': override,
                'default': default,
                'major_bump': major_bump,
                'main_version': main,
                'local_version': local,
                'action': action,
            }
        ],
    }


def check_api_client_layout(app_dir: Path) -> dict[str, Any]:
    """WARNING for a micro-SDK git submodule (migrate it) or a drifted managed client_abc.py."""
    findings: list[dict[str, Any]] = []
    gitmodules = app_dir / '.gitmodules'
    if gitmodules.is_file():
        paths = re.findall(r'^\s*path\s*=\s*(\S+)', gitmodules.read_text(encoding='utf-8'), re.M)
        findings += [{'kind': 'submodule', 'path': path} for path in paths]
    template = Path(__file__).resolve().parents[2] / 'templates' / 'api_client' / 'client_abc.py'
    app_abc = app_dir / 'api_client' / 'client_abc.py'
    if app_abc.is_file() and template.is_file() and app_abc.read_bytes() != template.read_bytes():
        findings.append({'kind': 'client_abc drift', 'path': 'api_client/client_abc.py'})
    if not findings:
        has_sdk = (app_dir / 'api_client' / 'client.py').is_file()
        detail = 'standard api_client/ layout' if has_sdk else 'no micro-SDK submodule'
        return {'status': PASS, 'detail': detail, 'findings': []}
    parts = []
    subs = [f['path'] for f in findings if f['kind'] == 'submodule']
    if subs:
        listed = ', '.join(subs)
        parts.append(f'git submodule(s) {listed}: migrate with tcex:api-client-migrate')
    if any(f['kind'] == 'client_abc drift' for f in findings):
        parts.append(
            'api_client/client_abc.py differs from the plugin: refresh with '
            'tcex:api-client-setup --sync'
        )
    return {'status': WARNING, 'detail': '; '.join(parts), 'findings': findings}


LEGACY_LINTERS = {'pylint', 'black', 'isort', 'pydocstyle', 'flake8', 'autopep8', 'yapf'}


# Files of the Claude workflow that `tcex package` ships unless tcex.json excludes them.
COMMIT_MESSAGE = 'commit-message.txt'
UNSHIPPABLE = ('.claude', 'CLAUDE.md', 'CLAUDE.local.md', COMMIT_MESSAGE)


def check_package_contents(app_dir: Path) -> dict[str, Any]:
    """FAIL when the package would ship Claude files (notes, settings, plans) to customers."""
    try:
        data = json.loads((app_dir / 'tcex.json').read_text(encoding='utf-8'))
        excludes = set(data['package']['excludes'])
    except (OSError, ValueError, KeyError, TypeError):
        excludes = set()
    present = [name for name in UNSHIPPABLE if (app_dir / name).exists()]
    if (app_dir / '.claude').is_dir():
        present.append(COMMIT_MESSAGE)  # tcex:wrap-up writes it after this check has run
    shipped = [name for name in dict.fromkeys(present) if name not in excludes]
    if not shipped:
        return {'status': PASS, 'detail': 'no Claude files would be packaged', 'findings': []}
    return {
        'status': FAIL,
        'detail': (
            f'the package would include {", ".join(shipped)}: add them to package.excludes '
            'in tcex.json'
        ),
        'findings': shipped,
    }


# Name patterns (matched without case against each path part) that must never be in a package.
FORBIDDEN_PARTS = {
    'secrets or credentials': (
        '.env*', '*.env', 'env.bak*', 'env.local', 'env.old', '.netrc', '.pypirc', '*.key', '*.pem',
        '*.p12', '*.pfx', 'id_rsa*', 'id_ed25519*', 'credentials*.json', 'secrets.*',
    ),
    'log file': ('*.log', '*.log.*', 'log', 'logs', '*.har'),
    'backup or editor file': ('*.bak', '*.bak.*', '*.orig', '*.swp', '*~', '*.old', '*-old'),
    'Claude or git files': ('.claude', 'claude.md', 'claude.local.md', '.git'),
}
SUSPECT_PARTS = ('.*', 'notes*.md', 'todo*', '*.tcx', '*.pbxz', '*.tar', '*.gz', '*.dump')
# Vendored dependencies: built by `tcex deps`, so their contents are not judged by name.
VENDORED_PARTS = ('deps', 'lib_*')
LARGE_FILE = 1024 * 1024  # bytes, outside the vendored folders


def _package_path(app_dir: Path) -> Path | None:
    """The most recently built .tcx in the app's output folder."""
    try:
        data = json.loads((app_dir / 'tcex.json').read_text(encoding='utf-8'))
        output_dir = data['package'].get('output_dir') or 'target'
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        output_dir = 'target'
    packages = list((app_dir / output_dir).glob('*.tcx'))
    return max(packages, key=lambda p: p.stat().st_mtime) if packages else None


def _tracked_files(app_dir: Path) -> set[str] | None:
    """Files git tracks under the app, or None when that cannot be known."""
    result = subprocess.run(
        ['git', 'ls-files', '-z'], cwd=str(app_dir), capture_output=True, text=True, check=False
    )
    if result.returncode != 0:
        return None
    return {name for name in result.stdout.split('\0') if name} or None


def _judge_entry(path: str, size: int, tracked: set[str] | None) -> tuple[str, str] | None:
    """Return (FAIL or WARNING, reason) for one packaged file, or None when it is expected."""
    parts = path.lower().split('/')
    for reason, patterns in FORBIDDEN_PARTS.items():
        if any(fnmatch(part, pattern) for part in parts for pattern in patterns):
            return FAIL, reason
    reasons = []
    if any(fnmatch(part, pattern) for part in parts for pattern in SUSPECT_PARTS):
        reasons.append('local or tooling file')
    if tracked is not None and path not in tracked:
        reasons.append('not tracked by git')
    if size > LARGE_FILE:
        reasons.append(f'large ({size / LARGE_FILE:.1f} MB)')
    return (WARNING, ', '.join(reasons)) if reasons else None


def _summarize(findings: list[dict[str, str]]) -> list[str]:
    """One line per file, or per top folder when it holds several findings of the same level."""
    groups: dict[tuple[str, str], list[dict[str, str]]] = {}
    for finding in findings:
        top, slash, _ = finding['file'].partition('/')
        groups.setdefault((finding['level'], top + slash), []).append(finding)
    lines = []
    for (level, top), group in groups.items():
        if len(group) > 3 and top.endswith('/'):
            reasons = sorted({f['reason'] for f in group})[:3]
            lines.append(f'{level}  {top}  ({len(group)} files: {"; ".join(reasons)})')
        else:
            lines += [f'{level}  {f["file"]}  ({f["reason"]})' for f in group]
    return lines


def check_package_archive(app_dir: Path) -> dict[str, Any]:
    """Open the built package and report files that should not ship. Reads names, not contents."""
    package = _package_path(app_dir)
    if package is None:
        return {
            'status': SKIP,
            'detail': 'no .tcx package found: run `tcex package`, then run this check again',
            'findings': [],
        }
    try:
        with zipfile.ZipFile(package) as archive:
            entries = [(i.filename, i.file_size) for i in archive.infolist() if not i.is_dir()]
    except (OSError, zipfile.BadZipFile) as ex:
        return {'status': FAIL, 'detail': f'cannot read {package.name}: {ex}', 'findings': []}

    tracked = _tracked_files(app_dir)
    built = package.stat().st_mtime
    findings = []
    stale = False
    for name, size in entries:
        path = name.partition('/')[2]  # drop the <app_name>_<version> folder
        if not path or any(fnmatch(path.split('/')[0], p) for p in VENDORED_PARTS):
            continue
        source = app_dir / path
        stale = stale or (source.is_file() and source.stat().st_mtime > built)
        judged = _judge_entry(path, size, tracked)
        if judged:
            findings.append({'file': path, 'level': judged[0], 'reason': judged[1]})
    findings.sort(key=lambda f: (f['level'] != FAIL, f['file']))

    blocked = sum(f['level'] == FAIL for f in findings)
    notes = [f'{package.name} ({package.stat().st_size / LARGE_FILE:.1f} MB)']
    if blocked:
        notes.append(f'{blocked} file(s) must not ship')
    if len(findings) > blocked:
        notes.append(f'{len(findings) - blocked} to review')
    if stale:
        notes.append('older than the source: rebuild with `tcex package`')
    status = FAIL if blocked else WARNING if findings or stale else PASS
    lines = _summarize(findings)
    if len(lines) > 50:
        lines = [*lines[:50], f'... and {len(lines) - 50} more lines (see --json)']
    return {
        'status': status,
        'detail': '; '.join(notes),
        'findings': findings,
        'raw': '\n'.join(lines),
    }


def check_git_hygiene(app_dir: Path) -> dict[str, Any]:
    """WARNING when .gitignore misses the plugin's working files, or plans are committed."""
    missing = gitignore_check.missing(app_dir)
    tracked = gitignore_check.tracked_plans(app_dir)
    if not missing and not tracked:
        return {'status': PASS, 'detail': 'plugin working files are git-ignored', 'findings': []}
    parts = []
    if missing:
        parts.append(f'.gitignore misses {", ".join(missing)} (tcex:up --sync-gitignore adds them)')
    if tracked:
        parts.append(
            f'{len(tracked)} plan file(s) committed (untrack: git rm -r --cached .claude/plans)'
        )
    findings = [{'missing': missing, 'tracked_plans': tracked}]
    return {'status': WARNING, 'detail': '; '.join(parts), 'findings': findings}


def check_lint_hooks(app_dir: Path) -> dict[str, Any]:
    """WARNING when .pre-commit-config.yaml still runs linters/formatters that ruff replaces."""
    config = app_dir / '.pre-commit-config.yaml'
    if not config.is_file():
        return {'status': SKIP, 'detail': 'no .pre-commit-config.yaml', 'findings': []}
    text = config.read_text(encoding='utf-8')
    hook_ids = set(re.findall(r'^\s*-\s*id:\s*([\w.-]+)', text, re.MULTILINE))
    legacy = sorted(hook_ids & LEGACY_LINTERS)
    if not legacy:
        return {'status': PASS, 'detail': 'linting and formatting by ruff', 'findings': []}
    return {
        'status': WARNING,
        'detail': (
            f'.pre-commit-config.yaml runs {", ".join(legacy)}: replace with the ruff and '
            'ruff-format hooks (tcex:up --sync-templates has the current file) and drop the old '
            'config'
        ),
        'findings': legacy,
    }


def check_lint_tooling(app_dir: Path) -> dict[str, Any]:
    """WARNING for legacy linter hooks, or for ``# pylint:`` comments left in the code."""
    result = check_lint_hooks(app_dir)
    found, _ = pylint_comments.clean(app_dir)
    if not found:
        return result
    total = sum(len(rows) for rows in found.values())
    detail = f'{total} "# pylint:" comment(s) in {len(found)} file(s): tcex:cleanup removes them'
    if result['status'] == WARNING:
        detail = f'{result["detail"]}; {detail}'
    return {'status': WARNING, 'detail': detail, 'findings': [*result['findings'], *found]}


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


def _scan_except_logging(rel: str, source: str) -> list[dict[str, Any]]:
    """Find except blocks whose logging loses the traceback.

    TcEx sends only the message to the platform and masks secrets only in the message, so the
    traceback belongs in it (``traceback.format_exc()``); ``log.exception`` does neither.
    """
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return []
    traced = {
        target.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign) and _formats_traceback(node.value)
        for target in node.targets
        if isinstance(target, ast.Name)
    }
    lines = source.splitlines()
    warnings: dict[int, str] = {}
    for handler in (n for n in ast.walk(tree) if isinstance(n, ast.ExceptHandler)):
        calls = [n for stmt in handler.body for n in ast.walk(stmt) if _log_method(n)]
        for call in calls:
            if _log_method(call) == 'exception':
                warnings[call.lineno] = 'log-exception'
        carried = any(
            _formats_traceback(arg) or (isinstance(arg, ast.Name) and arg.id in traced)
            for call in calls
            for value in call.args
            for arg in ast.walk(value)
        )
        if calls and not carried:
            for call in calls:
                warnings.setdefault(call.lineno, 'log-without-traceback')
    return [
        {'file': rel, 'line': line, 'kind': kind, 'text': lines[line - 1].strip()}
        for line, kind in sorted(warnings.items())
    ]


def _log_method(node: ast.AST) -> str:
    """Return the method of a ``log.x()`` / ``self.tcex.logger.x()`` call, else ''."""
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
        return ''
    owner = node.func.value
    name = getattr(owner, 'attr', getattr(owner, 'id', ''))
    methods = ('critical', 'debug', 'error', 'exception', 'warning')
    return node.func.attr if name in ('log', 'logger') and node.func.attr in methods else ''


def _formats_traceback(node: ast.AST) -> bool:
    """Return True when the expression calls ``format_exc``."""
    return any(
        isinstance(n, ast.Call)
        and getattr(n.func, 'attr', getattr(n.func, 'id', '')) == 'format_exc'
        for n in ast.walk(node)
    )


def _audit_file(file_path: Path, app_dir: Path) -> dict[str, list[dict[str, Any]]]:
    """Enumerate exit paths and anti-patterns in one source file."""
    rel = str(file_path.relative_to(app_dir))
    source = file_path.read_text(encoding='utf-8')

    found = _scan_lines(rel, source.splitlines())
    found['warnings'].extend(_scan_except_logging(rel, source))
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
        ('E', 'Package version (tcex.json)', results['package_version']),
        ('F', 'API client layout', results['api_client_layout']),
        ('G', 'Git hygiene', results['git_hygiene']),
        ('H', 'Lint tooling', results['lint_tooling']),
        ('I', 'Package contents', results['package_contents']),
        ('J', 'Package archive', results['package_archive']),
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
    statuses = [results[k]['status'] for k in CHECK_KEYS]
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
        'package_version': check_package_version(app_dir),
        'api_client_layout': check_api_client_layout(app_dir),
        'git_hygiene': check_git_hygiene(app_dir),
        'lint_tooling': check_lint_tooling(app_dir),
        'package_contents': check_package_contents(app_dir),
        'package_archive': check_package_archive(app_dir),
    }

    _render(results, reporter)

    statuses = [results[k]['status'] for k in CHECK_KEYS]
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
    version_only: Annotated[
        bool,
        typer.Option('--version-only', help='Only report whether programVersion differs from main.'),
    ] = False,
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
    if version_only:
        reporter = Reporter.from_mode(output)
        found = detect_release(resolved)
        reporter.info(
            f'release={found["release"]} (app {found["local_version"]}, '
            f'main {found["main_version"]})'
        )
        reporter.emit_result(found, exit_code=0)
    run(resolved, output=output)


if __name__ == '__main__':
    app()
