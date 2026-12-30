#!/usr/bin/env python3
"""TcEx Project Status — current-project status snapshot.

Gathers the facts the TcEx Orchestrator reports at the start of a session and prints a
structured dashboard:

    0. Virtualenv     — whether a local .venv exists (the project is set up to expect one)
    0b. uv            — whether the uv package/venv manager is available
    0c. Toolchain     — which dev tools (tcex-cli, ruff, bandit, pre-commit, pyupgrade, pytest,
                        pytest-xdist, responses, pytest-cov, coverage, check-jsonschema, ty) are present
    0d. Plugin        — the tcex plugin root this script is running from (informational)
    0e. Project settings — whether <app>/.claude/settings.json exists and sets the orchestrator
                        as the default agent (WARN when not), and whether it has drifted from
                        the plugin's settings template (INFO — reported, never a blocker)
    1. App version    — programVersion (+ displayName) from the app config
    2. Python version — the .venv interpreter, the declared languageVersion, system python3
    2b. Python parity — the .venv Python major.minor vs install.json languageVersion (WARN on
                        mismatch; skipped without a .venv or a languageVersion)
    3. TcEx version   — the version installed in .venv, else the requirements.txt pin
    3c. deps vs lock  — pins in requirements.lock (else requirements.txt ==) vs deps/*.dist-info
                        (WARN on mismatch, INFO when deps/ is not built)
    3d. deps platform — INFO when deps/ holds wheels built for another OS (never packaged from
                        a laptop; CI builds the shipped copy on Linux)
    4. Git sync       — current branch, whether it is `develop` (policy), ahead/behind
                        origin/<branch>, and any divergence between `develop` and `main`

The script discovers the app config from `app_spec.yml` (TcEx 4) or `app.yaml`
(TcEx 2/3), falling back to `install.json`, so it works across TcEx generations.

This status check is informational: it never switches branches or pushes, and it fetches
(read-only) only when --fetch is passed. Branch
policy deviations and out-of-sync conditions are surfaced as WARN lines, not failures.

This is a pre-virtualenv bootstrap script: it runs at session start before a .venv exists, so
it uses only the standard library plus the import-safe shared helpers from the plugin's
scripts/ directory (skill_io.py and settings_merge.py — do not delete them). Launch it from the app's project root with `.venv/bin/python` when a .venv exists, else (first
run) with a bare python3: "<python> <plugin root>/skills/checkup/tcex_status.py [OPTIONS]".

Options:
    --app-dir PATH   Root directory of the app (default: current directory)
    --dev-branch B   Branch all development should happen on (default: develop)
    --fetch          Refresh remotes first (network) for accurate ahead/behind numbers
    --output MODE    Output mode: auto | human | json | plain (default: auto)
    --json           Alias for --output json (machine-readable report)

Exit codes:
    0  always (this is an informational status check)
"""

# standard library
import argparse
import importlib.metadata as ilm
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

# The plugin root is two levels above this script: <plugin root>/skills/<skill>/tcex_status.py.
PLUGIN_ROOT = Path(__file__).resolve().parents[2]

# Shared helpers live in <plugin root>/scripts — see scripts/README.md (do not delete).
# Both are import-safe (stdlib only at load), so they are fine pre-venv.
sys.path.insert(0, str(PLUGIN_ROOT / 'scripts'))
import plugin_version
import settings_merge
from skill_io import OutputMode, Reporter

# ---------------------------------------------------------------------------
# Status helpers
# ---------------------------------------------------------------------------

OK = 'OK'
WARN = 'WARN'
INFO = 'INFO'
UNKNOWN = 'UNKNOWN'

# Emoji status icons are intentional: they survive verbatim when the status check is relayed into a
# chat transcript, where ANSI terminal colors do not. (RUF001 flags the info glyph as
# ASCII-confusable; that is exactly why it reads as a color cue, so the rule is suppressed here.)
_ICON = {OK: '✅', WARN: '⚠️', INFO: 'ℹ️', UNKNOWN: '❓'}  # noqa: RUF001

# Candidate config files, in priority order.
SPEC_CANDIDATES = ('app_spec.yml', 'app_spec.yaml', 'app.yaml', 'app.yml')


def _git(app_dir: Path, *args: str) -> tuple[int, str]:
    """Run a git command in app_dir; return (returncode, stripped stdout)."""
    result = subprocess.run(
        ['git', *args],
        cwd=str(app_dir),
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode, result.stdout.strip()


def _git_fetch(app_dir: Path, timeout: float = 5.0) -> bool:
    """Fetch from origin with a timeout. Returns True on success, False on timeout/error.

    Fail-soft: a network hang, offline state, or auth prompt must never block the status check —
    on any failure the caller falls back to the last-known refs and flags the data as stale.
    """
    try:
        result = subprocess.run(
            ['git', 'fetch', 'origin', '-q'],
            cwd=str(app_dir),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return result.returncode == 0
    except (subprocess.TimeoutExpired, OSError):
        return False


def _find_spec(app_dir: Path) -> Path | None:
    for name in SPEC_CANDIDATES:
        candidate = app_dir / name
        if candidate.is_file():
            return candidate
    return None


def _search(pattern: str, text: str) -> str | None:
    match = re.search(pattern, text, re.MULTILINE)
    return match.group(1).strip() if match else None


# ---------------------------------------------------------------------------
# 0 — Virtualenv
# ---------------------------------------------------------------------------


def check_venv(app_dir: Path) -> dict:
    """Confirm a local .venv exists. The project is set up to expect one."""
    venv_python = app_dir / '.venv' / 'bin' / 'python'
    if venv_python.is_file():
        return {
            'status': OK,
            'detail': f'{venv_python}',
            'present': True,
        }
    return {
        'status': WARN,
        'detail': 'no local .venv found — this project expects one; falling back to system python3',
        'present': False,
    }


# ---------------------------------------------------------------------------
# 0b — uv availability
# ---------------------------------------------------------------------------


def check_uv() -> dict:
    """Report whether the `uv` package/venv manager is available on PATH."""
    uv = shutil.which('uv')
    if uv is None:
        return {
            'status': WARN,
            'detail': 'uv not found — run the tcex:setup skill to install it',
            'present': False,
            'version': None,
        }
    result = subprocess.run([uv, '--version'], capture_output=True, text=True, check=False)
    version = (result.stdout + result.stderr).strip() or 'unknown'
    return {'status': OK, 'detail': version, 'present': True, 'version': version}


# ---------------------------------------------------------------------------
# 0c — dev toolchain
# ---------------------------------------------------------------------------

# Console command -> human label. tcex-cli v1 provides the `tcex` command.
DEV_TOOLS = {
    'tcex': 'tcex-cli',
    'ruff': 'ruff',
    'bandit': 'bandit',
    'pre-commit': 'pre-commit',
    'pyupgrade': 'pyupgrade',
    'pytest': 'pytest',
    'check-jsonschema': 'check-jsonschema',
    'ty': 'ty',
}

# Test libraries without a console command: normalized dist-info prefix -> label.
DEV_LIBRARIES = {
    'pytest_xdist': 'pytest-xdist',
    'responses': 'responses',
    'pytest_cov': 'pytest-cov',
    'coverage': 'coverage',
}


def _venv_has_dist(app_dir: Path, dist: str) -> bool:
    """True when .venv's site-packages holds <dist>-<version>.dist-info."""
    return any((app_dir / '.venv' / 'lib').glob(f'python*/site-packages/{dist}-*.dist-info'))


def check_toolchain(app_dir: Path) -> dict:
    """Report which dev tools are present in .venv/bin (or on PATH if no .venv)."""
    venv_bin = app_dir / '.venv' / 'bin'
    present: list[str] = []
    missing: list[str] = []
    for cmd, label in DEV_TOOLS.items():
        in_venv = (venv_bin / cmd).is_file()
        if in_venv or shutil.which(cmd):
            present.append(label)
        else:
            missing.append(label)
    for dist, label in DEV_LIBRARIES.items():
        (present if _venv_has_dist(app_dir, dist) else missing).append(label)

    if not missing:
        return {
            'status': OK,
            'detail': 'all present: ' + ', '.join(present),
            'present': present,
            'missing': missing,
        }
    return {
        'status': WARN,
        'detail': 'missing: ' + ', '.join(missing) + ' — run the tcex:setup skill',
        'present': present,
        'missing': missing,
    }


# ---------------------------------------------------------------------------
# 0d — plugin root, 0e — project settings
# ---------------------------------------------------------------------------

ORCHESTRATOR_AGENT = 'tcex:orchestrator'
SCAFFOLD_SKILL = 'tcex:up'


def check_plugin() -> dict:
    """Report the tcex plugin root this script is running from (informational)."""
    version = plugin_version.running()
    return {
        'status': INFO,
        'detail': f'version {version}, running from {PLUGIN_ROOT}',
        'version': version,
        'root': str(PLUGIN_ROOT),
    }


def check_settings(app_dir: Path) -> dict:
    """Check <app>/.claude/settings.json: the default agent (WARN) and template drift (INFO).

    A missing file, an unreadable file, or a default agent other than the orchestrator is a
    WARN, which affects the verdict. Any other difference from the plugin's settings template
    is reported at INFO with its counts: it never changes the verdict on its own.
    """
    hint = f'run the {SCAFFOLD_SKILL} skill'
    sync_hint = f'run /{SCAFFOLD_SKILL} to review and sync'
    state = settings_merge.evaluate(app_dir / '.claude', settings_merge.template_path(PLUGIN_ROOT))
    changes = settings_merge.sort_changes(state['changes'])
    result = {
        'present': state['present'],
        'agent': None,
        'orchestrator_default': False,
        'drift': state['drift'],
        'drift_counts': settings_merge.count_kinds(changes),
        'conflicts': sum(1 for c in changes if c['kind'] == settings_merge.CONFLICT),
        'baseline': state['baseline'],
        'changes': changes,
    }
    if not state['present']:
        detail = f'.claude/settings.json not found — {hint} to create it'
        return {'status': WARN, 'detail': detail, **result}
    if state['project'] is None:
        detail = (
            f'.claude/settings.json {state["project_problem"]} — {ORCHESTRATOR_AGENT} is not '
            f'the default agent; fix the JSON by hand (it is never modified while it is invalid)'
        )
        return {'status': WARN, 'detail': detail, **result}

    value = state['project'].get('agent')
    agent = value if isinstance(value, str) else None
    result['agent'] = agent
    result['orchestrator_default'] = agent == ORCHESTRATOR_AGENT

    drift_text = ''
    if state['drift']:
        drift_text = f'settings drift from the plugin template: {settings_merge.summarize(changes)}'
        if state['baseline'] != settings_merge.BASELINE_PRESENT:
            drift_text += f' (baseline {state["baseline"]}: additive merge, removals not detected)'

    if agent != ORCHESTRATOR_AGENT:
        problem = (
            f'.claude/settings.json sets "agent" to "{agent}"'
            if agent
            else '.claude/settings.json does not set "agent"'
        )
        detail = f'{problem} — {ORCHESTRATOR_AGENT} is not the default agent'
        detail += f'; {drift_text} — {sync_hint}' if drift_text else f'; {hint}'
        return {'status': WARN, 'detail': detail, **result}
    if drift_text:
        detail = f'default agent is {ORCHESTRATOR_AGENT}; {drift_text} — {sync_hint}'
        return {'status': INFO, 'detail': detail, **result}
    detail = f'.claude/settings.json sets the default agent to {ORCHESTRATOR_AGENT}'
    if state['template'] is not None:
        detail += '; no drift from the plugin template'
    return {'status': OK, 'detail': detail, **result}


# ---------------------------------------------------------------------------
# 1 — App version / identity
# ---------------------------------------------------------------------------


def check_app(app_dir: Path) -> dict:
    """Read the app identity (displayName, programVersion, languageVersion) from its config."""
    spec = _find_spec(app_dir)
    display_name = program_version = language_version = source = None

    if spec is not None:
        text = spec.read_text(encoding='utf-8')
        source = spec.name
        display_name = _search(r'^\s*displayName:\s*["\']?(.+?)["\']?\s*$', text)
        program_version = _search(r'^\s*programVersion:\s*["\']?([^"\'\s]+)', text)
        language_version = _search(r'^\s*languageVersion:\s*["\']?([^"\'\s]+)', text)

    # Fall back to install.json for anything still missing.
    install_json = app_dir / 'install.json'
    if install_json.is_file() and (program_version is None or display_name is None):
        try:
            data = json.loads(install_json.read_text(encoding='utf-8'))
        except json.JSONDecodeError:
            data = {}
        display_name = display_name or data.get('displayName')
        program_version = program_version or data.get('programVersion')
        language_version = language_version or data.get('languageVersion')
        source = source or 'install.json'

    status = OK if program_version else UNKNOWN
    detail = f'{display_name or "(unknown app)"} v{program_version or "?"}'
    return {
        'status': status,
        'detail': detail,
        'display_name': display_name,
        'program_version': program_version,
        'language_version': language_version,
        'source': source,
    }


# ---------------------------------------------------------------------------
# 2 — Python version
# ---------------------------------------------------------------------------


def check_python(app_dir: Path, language_version: str | None) -> dict:
    """Report the .venv interpreter, the declared languageVersion, and system python3."""
    venv_python = app_dir / '.venv' / 'bin' / 'python'
    venv_version = None
    if venv_python.is_file():
        result = subprocess.run(
            [str(venv_python), '--version'],
            capture_output=True,
            text=True,
            check=False,
        )
        venv_version = (result.stdout + result.stderr).strip().replace('Python ', '')

    system_version = '.'.join(str(p) for p in sys.version_info[:3])

    if venv_version:
        status, detail = OK, f'{venv_version} (.venv)'
    elif language_version:
        status = INFO
        detail = f'declared target {language_version} (no .venv; system {system_version})'
    else:
        status = INFO
        detail = f'no .venv; system {system_version}'

    return {
        'status': status,
        'detail': detail,
        'venv_version': venv_version,
        'language_version': language_version,
        'system_version': system_version,
    }


# ---------------------------------------------------------------------------
# 3 — TcEx version
# ---------------------------------------------------------------------------


def _venv_tcex_version(app_dir: Path) -> str | None:
    """Read the tcex dist version installed in the app's .venv, if any."""
    venv_python = app_dir / '.venv' / 'bin' / 'python'
    if venv_python.is_file():
        result = subprocess.run(
            [str(venv_python), '-c', "import importlib.metadata as m; print(m.version('tcex'))"],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()
        return None
    # No venv — fall back to whatever this interpreter can see.
    try:
        return ilm.version('tcex')
    except ilm.PackageNotFoundError:
        return None


def _requirements_pin(app_dir: Path) -> str | None:
    for name in ('requirements.txt', 'pyproject.toml'):
        req = app_dir / name
        if not req.is_file():
            continue
        for line in req.read_text(encoding='utf-8').splitlines():
            stripped = line.strip().strip('"\',')
            if re.match(r'^tcex\b', stripped, re.IGNORECASE):
                return stripped
    return None


def check_tcex(app_dir: Path) -> dict:
    """Report the TcEx version installed in .venv, else the requirements.txt pin."""
    installed = _venv_tcex_version(app_dir)
    pin = _requirements_pin(app_dir)

    if installed:
        status = OK
        detail = f'{installed} (installed in .venv)'
    elif pin:
        status = INFO
        detail = f'not installed; pinned as "{pin}"'
    else:
        status = UNKNOWN
        detail = 'tcex not installed and no requirements pin found'

    return {'status': status, 'detail': detail, 'installed': installed, 'pin': pin}


# ---------------------------------------------------------------------------
# 4 — Git sync
# ---------------------------------------------------------------------------


def _ahead_behind(app_dir: Path, base: str, head: str) -> tuple[int, int] | None:
    """Return (ahead, behind) of head relative to base, or None if a ref is missing."""
    rc, out = _git(app_dir, 'rev-list', '--left-right', '--count', f'{base}...{head}')
    if rc != 0 or not out:
        return None
    parts = out.split()
    if len(parts) != 2:
        return None
    behind, ahead = int(parts[0]), int(parts[1])
    return ahead, behind


def _ref_exists(app_dir: Path, ref: str) -> bool:
    rc, _ = _git(app_dir, 'rev-parse', '--verify', '-q', ref)
    return rc == 0


def _upstream_findings(
    app_dir: Path, branch: str, stale: str
) -> tuple[tuple[int, int] | None, list[str], bool]:
    """Compare the local branch to origin/<branch>. Returns (ahead_behind, findings, warn)."""
    upstream_ref = f'origin/{branch}'
    if not _ref_exists(app_dir, upstream_ref):
        return None, [f'no upstream {upstream_ref} found'], False
    upstream = _ahead_behind(app_dir, upstream_ref, 'HEAD')
    findings: list[str] = []
    warn = False
    if upstream is not None:
        ahead, behind = upstream
        if ahead:
            warn = True
            findings.append(f'{ahead} commit(s) ahead of {upstream_ref} (unpushed)')
        if behind:
            warn = True
            findings.append(f'{behind} upstream commit(s) to pull from {upstream_ref}{stale}')
    return upstream, findings, warn


def _divergence_findings(
    app_dir: Path, dev_branch: str
) -> tuple[tuple[int, int] | None, list[str]]:
    """Report develop-vs-main divergence (informational). Returns (ahead_behind, findings)."""
    if not (_ref_exists(app_dir, dev_branch) and _ref_exists(app_dir, 'main')):
        return None, []
    divergence = _ahead_behind(app_dir, dev_branch, 'main')
    findings: list[str] = []
    if divergence is not None:
        main_ahead, main_behind = divergence
        if main_ahead or main_behind:
            findings.append(
                f'"{dev_branch}" and "main" diverge: '
                f'main is {main_ahead} ahead / {main_behind} behind "{dev_branch}"'
            )
    return divergence, findings


def check_git(app_dir: Path, dev_branch: str, do_fetch: bool) -> dict:
    """Report branch policy, upstream ahead/behind, and develop-vs-main divergence."""
    if not (app_dir / '.git').exists() and _git(app_dir, 'rev-parse', '--git-dir')[0] != 0:
        return {'status': UNKNOWN, 'detail': 'not a git repository', 'findings': []}

    fetched = _git_fetch(app_dir) if do_fetch else False
    _, branch = _git(app_dir, 'rev-parse', '--abbrev-ref', 'HEAD')
    on_dev = branch == dev_branch
    status = OK if on_dev else WARN
    findings: list[str] = []
    if not on_dev:
        findings.append(f'on branch "{branch}", not the "{dev_branch}" development branch')

    # If a fetch was requested but failed, upstream numbers reflect the last fetch.
    stale = ' (as of last fetch - could not reach origin)' if (do_fetch and not fetched) else ''
    if do_fetch and not fetched:
        findings.append('could not fetch from origin (offline/timeout); upstream may be stale')

    upstream, upstream_findings, upstream_warn = _upstream_findings(app_dir, branch, stale)
    findings.extend(upstream_findings)
    if upstream_warn:
        status = WARN

    divergence, divergence_findings = _divergence_findings(app_dir, dev_branch)
    findings.extend(divergence_findings)

    detail = f'on "{branch}"' + ('' if on_dev else f' (expected "{dev_branch}")')
    return {
        'status': status,
        'detail': detail,
        'branch': branch,
        'on_dev_branch': on_dev,
        'upstream': upstream,
        'fetched': fetched,
        'develop_main_divergence': divergence,
        'findings': findings,
    }


# ---------------------------------------------------------------------------
# TcEx 4 reference resolution (deps/tcex 4.x -> cache bridge -> docs)
# ---------------------------------------------------------------------------


def _read_tcex_version(pkg_dir: Path) -> str | None:
    """Best-effort read of a vendored tcex package version.

    `__metadata__.py` is checked first: TcEx 4 defines `__version__` there and its `__init__.py`
    only *imports* it (`from tcex.__metadata__ import ... __version__`), which the assignment
    regex below cannot match — so omitting it misreports a present TcEx 4 tree as tier 3.
    """
    for name in ('__metadata__.py', '__init__.py', '__version__.py', 'version.py'):
        f = pkg_dir / name
        if f.is_file():
            match = re.search(
                r'__version__\s*=\s*[\'"]([^\'"]+)',
                f.read_text(encoding='utf-8', errors='ignore'),
            )
            if match:
                return match.group(1)
    return None


def check_tcex4_reference(app_dir: Path) -> dict:
    """Report which TcEx 4 reference tier is resolvable: deps/tcex (4.x) -> cache -> docs.

    Informational (never a readiness blocker). Setup skill guards read this to decide whether
    to offer the cache bridge.
    """
    deps_tcex = app_dir / 'deps' / 'tcex'
    cache_tcex = app_dir / '.claude' / 'cache' / 'tcex4-ref' / 'tcex'

    deps_present = deps_tcex.is_dir()
    deps_version = _read_tcex_version(deps_tcex) if deps_present else None
    deps_is_4x = bool(deps_version and deps_version.startswith('4.'))
    cache_present = cache_tcex.is_dir()

    if deps_is_4x:
        tier = 'deps'
        detail = f'deps/tcex {deps_version} (runtime, tier 1)'
    elif cache_present:
        tier = 'cache'
        detail = 'cache bridge .claude/cache/tcex4-ref/tcex (tier 2)'
    else:
        tier = 'docs'
        extra = f'; deps/tcex is {deps_version}' if deps_present else ''
        detail = f'docs only — no local TcEx 4.x source{extra} (tier 3)'

    return {
        'status': INFO,
        'detail': detail,
        'tier': tier,
        'deps_tcex_present': deps_present,
        'deps_tcex_version': deps_version,
        'deps_tcex_is_4x': deps_is_4x,
        'cache_present': cache_present,
    }


# ---------------------------------------------------------------------------
# Parity checks — local environment vs what CI ships
#
#   2b  Python parity        .venv major.minor vs install.json languageVersion   (WARN)
#   3c  deps vs lock         deps/*.dist-info vs requirements.lock pins          (WARN / INFO)
#   3d  deps platform        wheels in deps/ built for another OS                (INFO only)
#
# `deps/` is what the app ships and is built only by `tcex deps` from requirements.lock; `.venv`
# holds developer tooling. These checks only read small files; they never run the interpreter
# (when avoidable) and never modify anything.
# ---------------------------------------------------------------------------

PARITY_LIST_CAP = 8
# Cap on dist-info directories read for the platform check (deps/ can hold hundreds of packages).
PLATFORM_SCAN_CAP = 2000

_PIN_RE = re.compile(r'^([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]*\])?\s*==\s*([^\s;,]+)$')


def _major_minor(version: str | None) -> str | None:
    """Return 'X.Y' from a version string such as '3.11.9' or '3.11', else None."""
    match = re.match(r'^\s*(\d+)\.(\d+)', version or '')
    return f'{match.group(1)}.{match.group(2)}' if match else None


def _normalize_name(name: str) -> str:
    """PEP 503 normalization: lowercase, runs of '-', '_' and '.' become a single '-'."""
    return re.sub(r'[-_.]+', '-', name).lower()


def _venv_cfg_version(app_dir: Path) -> str | None:
    """Read the venv's Python version from .venv/pyvenv.cfg (`version` or `version_info`)."""
    cfg = app_dir / '.venv' / 'pyvenv.cfg'
    if not cfg.is_file():
        return None
    try:
        lines = cfg.read_text(encoding='utf-8', errors='ignore').splitlines()
    except OSError:
        return None
    found: dict[str, str] = {}
    for line in lines:
        key, sep, value = line.partition('=')
        if sep:
            found[key.strip().lower()] = value.strip()
    return found.get('version') or found.get('version_info')


def _install_json_language_version(app_dir: Path) -> str | None:
    """Read languageVersion (for example '3.11') from <app>/install.json, if present."""
    install_json = app_dir / 'install.json'
    if not install_json.is_file():
        return None
    try:
        data = json.loads(install_json.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError):
        return None
    value = data.get('languageVersion') if isinstance(data, dict) else None
    return str(value) if value else None


def check_python_parity(app_dir: Path, python_result: dict) -> dict | None:
    """Compare the .venv Python (major.minor) with install.json languageVersion.

    Returns None (no row) when there is no .venv or no languageVersion. The venv version comes
    from pyvenv.cfg (nothing is executed); the Python check's executed version is the fallback.
    """
    if not (app_dir / '.venv' / 'bin' / 'python').is_file():
        return None
    required = _install_json_language_version(app_dir)
    if not required:
        return None
    venv_version = _venv_cfg_version(app_dir) or python_result.get('venv_version')
    venv_mm = _major_minor(venv_version)
    required_mm = _major_minor(required)
    if venv_mm is None or required_mm is None:
        return None
    match = venv_mm == required_mm
    if match:
        detail = f'.venv Python {venv_mm} matches languageVersion {required_mm}'
    else:
        detail = (
            f'.venv Python {venv_mm} does not match languageVersion {required_mm} (install.json)'
        )
    return {
        'status': OK if match else WARN,
        'detail': detail,
        'venv': venv_mm,
        'required': required_mm,
        'match': match,
    }


def _parse_pins(path: Path) -> dict[str, tuple[str, str]]:
    """Parse exact `name==version` pins; returns {normalized name: (display name, version)}.

    Skips blank lines, comments, `-` option lines (editable, -r, --hash ...), URL/VCS
    requirements, and entries with an environment marker (`;`).
    """
    pins: dict[str, tuple[str, str]] = {}
    try:
        lines = path.read_text(encoding='utf-8', errors='ignore').splitlines()
    except OSError:
        return pins
    for raw in lines:
        line = re.sub(r'(^|\s)#.*$', '', raw).strip()
        if not line or line.startswith('-') or ';' in line or '://' in line or ' @ ' in line:
            continue
        match = _PIN_RE.match(line)
        if match:
            pins[_normalize_name(match.group(1))] = (match.group(1), match.group(2))
    return pins


def _installed_dists(deps_dir: Path) -> dict[str, tuple[str, str]]:
    """Read deps/*.dist-info names; returns {normalized name: (display name, version)}."""
    installed: dict[str, tuple[str, str]] = {}
    for info in deps_dir.glob('*.dist-info'):
        name, sep, version = info.name[: -len('.dist-info')].rpartition('-')
        if sep and name:
            installed[_normalize_name(name)] = (name, version)
    return installed


def _cap(items: list[str]) -> str:
    shown = ', '.join(items[:PARITY_LIST_CAP])
    extra = len(items) - PARITY_LIST_CAP
    return shown + (f', +{extra} more' if extra > 0 else '')


def check_deps_vs_lock(app_dir: Path) -> dict | None:
    """Compare the pins in requirements.lock (else requirements.txt) with deps/*.dist-info.

    Returns None (no row) when neither file holds a pin. Only direct pins are compared: extras,
    transitive packages not in the lock, and marker-gated entries are ignored.
    """
    lock_file = next(
        (n for n in ('requirements.lock', 'requirements.txt') if (app_dir / n).is_file()), None
    )
    if lock_file is None:
        return None
    pins = _parse_pins(app_dir / lock_file)
    if not pins:
        return None
    base = {'lock_file': lock_file, 'missing': [], 'mismatched': [], 'not_built': False}

    deps_dir = app_dir / 'deps'
    if not deps_dir.is_dir():
        return {
            'status': INFO,
            'detail': 'deps/ not built — run `.venv/bin/tcex deps`',
            'deps_status': 'not_built',
            **base,
            'not_built': True,
        }

    installed = _installed_dists(deps_dir)
    missing = sorted(disp for key, (disp, _) in pins.items() if key not in installed)
    mismatched = [
        {'name': disp, 'locked': ver, 'installed': installed[key][1]}
        for key, (disp, ver) in sorted(pins.items())
        if key in installed and installed[key][1] != ver
    ]
    result = {**base, 'missing': missing, 'mismatched': mismatched}
    if not missing and not mismatched:
        detail = f'deps/ matches {lock_file} ({len(pins)} pins)'
        return {'status': OK, 'detail': detail, 'deps_status': 'ok', **result}

    parts = []
    if missing:
        parts.append(f'{len(missing)} missing from deps/ ({_cap(missing)})')
    if mismatched:
        rows = [f'{m["name"]} {m["installed"]} != {m["locked"]}' for m in mismatched]
        parts.append(f'{len(mismatched)} version mismatch ({_cap(rows)})')
    detail = f'deps/ differs from {lock_file}: ' + '; '.join(parts)
    return {'status': WARN, 'detail': detail, 'deps_status': 'mismatch', **result}


def _foreign_platform_label(platform: str) -> str | None:
    """Return a label for a wheel platform tag that is not Linux/any, else None."""
    plat = platform.lower()
    if plat == 'any' or plat.startswith(('manylinux', 'musllinux', 'linux')):
        return None
    if plat.startswith('macosx'):
        return 'macOS'
    if plat.startswith('win'):
        return 'Windows'
    return plat


def check_deps_platform(app_dir: Path) -> dict | None:
    """INFO when deps/ holds wheels built for a non-Linux platform (macOS, Windows).

    Reads only the `Tag:` lines of each deps/*.dist-info/WHEEL. Returns None when deps/ is
    absent or every package is Linux or platform-independent.
    """
    deps_dir = app_dir / 'deps'
    if not deps_dir.is_dir():
        return None
    foreign_count = 0
    platforms: set[str] = set()
    for info in list(deps_dir.glob('*.dist-info'))[:PLATFORM_SCAN_CAP]:
        wheel = info / 'WHEEL'
        if not wheel.is_file():
            continue
        try:
            text = wheel.read_text(encoding='utf-8', errors='ignore')
        except OSError:
            continue
        labels = set()
        for line in text.splitlines():
            if line.startswith('Tag:'):
                tag = line.partition(':')[2].strip()
                for plat in tag.split('-')[-1].split('.'):
                    label = _foreign_platform_label(plat)
                    if label:
                        labels.add(label)
        if labels:
            foreign_count += 1
            platforms |= labels
    if not foreign_count:
        return None
    names = ' and '.join(sorted(platforms))
    detail = (
        f'deps/ was built for {names} ({foreign_count} packages) — fine for local runs; the '
        f'shipped copy must be built on Linux in CI, never packaged from this machine'
    )
    return {
        'status': INFO,
        'detail': detail,
        'foreign_count': foreign_count,
        'foreign_platforms': sorted(platforms),
    }


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

# (key, title) in display order, plus a short remediation hint per check.
CHECKS = [
    ('venv', 'Virtualenv'),
    ('uv', 'uv'),
    ('toolchain', 'Toolchain'),
    ('plugin', 'Plugin'),
    ('settings', 'Project settings'),
    ('app', 'App version'),
    ('python', 'Python version'),
    ('python_parity', 'Python parity'),
    ('tcex', 'TcEx version'),
    ('tcex4_reference', 'TcEx 4 ref'),
    ('deps_lock', 'deps vs lock'),
    ('deps_platform', 'deps platform'),
    ('git', 'Git sync'),
]

REMEDIATION = {
    'venv': 'run the tcex:setup skill to create the .venv',
    'uv': 'run the tcex:setup skill to install uv',
    'toolchain': 'run the tcex:setup skill to install the missing tools',
    'settings': (
        f'run the {SCAFFOLD_SKILL} skill (it creates .claude/settings.json when missing; for an '
        f'existing file it previews a merge of the plugin template and syncs it on request, '
        f'which restores "agent": "{ORCHESTRATOR_AGENT}")'
    ),
    'python_parity': 'recreate the .venv with the matching Python using the tcex:setup skill',
    'deps_lock': 'run `.venv/bin/tcex deps` (it rebuilds deps/ from the lock)',
    'git': 'git switch develop (and reconcile divergence with main)',
}


def _warnings(results: dict) -> list[tuple[str, str, dict]]:
    """Return (key, title, result) for every check currently at WARN."""
    return [
        (key, title, results[key])
        for key, title in CHECKS
        if results.get(key) and results[key]['status'] == WARN
    ]


def _render(results: dict, reporter: Reporter) -> None:
    """Render the human-facing status check: per-check rows, git notes, and the verdict.

    Rows carry emoji status icons (not the Reporter's color markers) so the dashboard reads the
    same whether it is shown in a color terminal or relayed verbatim into a chat transcript.
    """
    reporter.line('=' * 60)
    reporter.line('TcEx Project Status')
    for key, title in CHECKS:
        res = results.get(key)
        if not res:  # a parity check that does not apply has no row
            continue
        icon = _ICON.get(res['status'], _ICON[UNKNOWN])
        reporter.line(f'  {icon} {title:<16} {res["status"]:<6} {res["detail"]}')

    for note in results['git'].get('findings') or []:
        reporter.line(f'     - {note}')

    reporter.line('=' * 60)
    warns = _warnings(results)
    if not warns:
        reporter.line('RESULT: READY ✅ — no blockers found.')
        return

    titles = ', '.join(title for _, title, _ in warns)
    reporter.line(f'RESULT: NOT READY ⚠️ — {len(warns)} item(s) need attention: {titles}')
    reporter.line('Action needed:')
    for key, title, res in warns:
        hint = REMEDIATION.get(key)
        reporter.line(f'  ⚠️ {title}: {res["detail"]}' + (f'  ->  {hint}' if hint else ''))


def _parity_summary(results: dict) -> dict:
    """Build the `parity` object for --json from the three parity check results."""
    py = results.get('python_parity')
    deps = results.get('deps_lock')
    plat = results.get('deps_platform')
    return {
        'python': {
            'venv': py['venv'] if py else None,
            'required': py['required'] if py else None,
            'match': py['match'] if py else None,
        },
        'deps': {
            'status': deps['deps_status'] if deps else 'none',
            'lock_file': deps['lock_file'] if deps else None,
            'missing': deps['missing'] if deps else [],
            'mismatched': deps['mismatched'] if deps else [],
            'not_built': deps['not_built'] if deps else False,
        },
        'platform': {
            'foreign_count': plat['foreign_count'] if plat else 0,
            'foreign_platforms': plat['foreign_platforms'] if plat else [],
        },
    }


def run(app_dir: Path, *, dev_branch: str, do_fetch: bool, output: OutputMode) -> None:
    """Gather every check, render the status, and exit 0 (always — this is informational)."""
    reporter = Reporter.from_mode(output)
    app = check_app(app_dir)
    python_result = check_python(app_dir, app.get('language_version'))
    results = {
        'app_dir': str(app_dir),
        'venv': check_venv(app_dir),
        'uv': check_uv(),
        'toolchain': check_toolchain(app_dir),
        'plugin': check_plugin(),
        'settings': check_settings(app_dir),
        'app': app,
        'python': python_result,
        'python_parity': check_python_parity(app_dir, python_result),
        'tcex': check_tcex(app_dir),
        'tcex4_reference': check_tcex4_reference(app_dir),
        'deps_lock': check_deps_vs_lock(app_dir),
        'deps_platform': check_deps_platform(app_dir),
        'git': check_git(app_dir, dev_branch, do_fetch),
    }

    results['parity'] = _parity_summary(results)
    warns = _warnings(results)
    results['ready'] = not warns
    results['warnings'] = [key for key, _, _ in warns]

    _render(results, reporter)
    reporter.emit_result(results, exit_code=0)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    """Parse arguments and print the status."""
    parser = argparse.ArgumentParser(
        description='Print a current-project status snapshot for a TcEx app.',
    )
    parser.add_argument(
        '--app-dir',
        type=Path,
        default=None,
        help='Root directory of the app (default: current directory)',
    )
    parser.add_argument(
        '--dev-branch',
        default='develop',
        help='Branch all development should happen on (default: develop)',
    )
    parser.add_argument(
        '--fetch',
        action='store_true',
        help='Refresh remotes first (network) for accurate ahead/behind numbers',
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
    run(app_dir, dev_branch=args.dev_branch, do_fetch=args.fetch, output=mode)


if __name__ == '__main__':
    main()
