"""Shared helper: the state of an app's tests/ folder relative to the plugin's test harness.

A library, not a command (no ``__main__``). Imported by:

* ``skills/up/tcex_init.py`` — reports harness drift and test leftovers, read-only, every run;
* ``skills/test-setup/tcex_test_setup.py`` — the same report, plus the three changes it makes
  only when asked: create the scaffold (``--init``), refresh the harness (``--sync-harness``),
  delete the leftovers (``--remove-leftovers``).

Standard library only at import time: ``tcex_init.py`` runs before a .venv exists.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
TEMPLATES_TESTS = PLUGIN_ROOT / 'templates' / 'tests'

HARNESS_ITEM = 'tests/_tcex.py'
_HARNESS_VERSION = re.compile(r"^HARNESS_VERSION = ['\"]([^'\"]+)['\"]", re.MULTILINE)

# result statuses
CREATED = 'created'
UPDATED = 'updated'
EXISTS = 'exists'
DRIFT = 'drift'
REMOVED = 'removed'
LEFTOVER = 'leftover'

# harness states
MISSING = 'missing'
CURRENT = 'current'
LEGACY = 'legacy'
NO_TEMPLATE = 'no-template'

# tcex-app-testing files a feature folder holds besides profiles.d/ (generated or hook code).
_LEGACY_FEATURE_FILES = frozenset(
    {'__init__.py', 'custom_feature.py', 'validate_feature.py', 'test_profiles.py'}
)
_LEGACY_TOP_FILES = ('custom.py', 'profiles.py', 'validate.py', 'validate_custom.py')
_HARNESS_USE = re.compile(r'\b(run_playbook|run_job|_tcex)\b')


def result(item: str, status: str, detail: str) -> dict[str, str]:
    """Build one result record (the same shape the scaffold scripts report)."""
    return {'item': item, 'status': status, 'detail': detail}


def harness_version(path: Path) -> str | None:
    """Return the HARNESS_VERSION a harness file declares, if any."""
    if not path.is_file():
        return None
    match = _HARNESS_VERSION.search(path.read_text(encoding='utf-8', errors='replace'))
    return match.group(1) if match else None


def has_profiles(app_dir: Path) -> bool:
    """True when tests/ still holds tcex-app-testing profiles (a suite to migrate)."""
    tests_dir = app_dir / 'tests'
    return tests_dir.is_dir() and any(tests_dir.glob('*/profiles.d'))


def _legacy_conftest(tests_dir: Path) -> bool:
    conftest = tests_dir / 'conftest.py'
    return conftest.is_file() and 'tcex_app_testing' in conftest.read_text(
        encoding='utf-8', errors='replace'
    )


def _is_placeholder_test(path: Path, app_dir: Path) -> bool:
    """A test module that never runs or imports the app (e.g. a template's capital_case stub)."""
    text = path.read_text(encoding='utf-8', errors='replace')
    if _HARNESS_USE.search(text):
        return False
    app_modules = {p.stem for p in app_dir.glob('*.py')} - {'run', 'setup'}
    imported = set(re.findall(r'^\s*(?:from|import)\s+([A-Za-z_][\w]*)', text, re.MULTILINE))
    return not (imported & app_modules)


def leftovers(app_dir: Path) -> list[dict]:
    """tcex-app-testing leftovers and placeholder tests that a harness suite does not need.

    Empty while tests/ holds tcex-app-testing profiles: such an app migrates with the
    tcex:test-migrate skill, whose --promote removes the same things.
    """
    if has_profiles(app_dir):
        return []
    tests_dir = app_dir / 'tests'
    found: list[dict] = []

    def add(path: Path, reason: str) -> None:
        found.append({'path': str(path.relative_to(app_dir)), 'reason': reason})

    if (app_dir / 'deps_tests').is_dir():
        add(app_dir / 'deps_tests', 'tcex-app-testing dependencies; the harness never uses them')
    if not tests_dir.is_dir():
        return found
    for name in ('requirements.txt', 'requirements.lock'):
        if (tests_dir / name).is_file():
            add(tests_dir / name, 'makes `tcex deps` rebuild deps_tests/')
    if _legacy_conftest(tests_dir):
        add(tests_dir / 'conftest.py', 'tcex-app-testing conftest (the harness writes its own)')
    for name in _LEGACY_TOP_FILES:
        if (tests_dir / name).is_file():
            add(tests_dir / name, 'tcex-app-testing hook module')
    for folder in sorted(p for p in tests_dir.iterdir() if p.is_dir()):
        if folder.name in ('data', '__pycache__') or (folder / 'profiles.d').exists():
            continue
        files = {p.name for p in folder.rglob('*') if p.is_file() and '__pycache__' not in p.parts}
        if files <= _LEGACY_FEATURE_FILES:
            reason = (
                'tcex-app-testing feature folder without profiles'
                if files
                else 'empty tcex-app-testing feature folder'
            )
            add(folder, reason)
    for module in sorted(tests_dir.glob('test_*.py')):
        if _is_placeholder_test(module, app_dir):
            add(module, 'placeholder test: never runs or imports the app')
    return found


def harness_state(app_dir: Path) -> dict:
    """Where the app's harness stands: ``state``, ``app_version``, ``plugin_version``.

    state: ``current`` (identical to the plugin's), ``drift`` (differs), ``legacy`` (no harness;
    a tcex-app-testing suite or conftest is present), ``missing`` (no harness, nothing legacy),
    or ``no-template`` (the plugin's template is missing).
    """
    tests_dir = app_dir / 'tests'
    template = TEMPLATES_TESTS / '_tcex.py'
    target = tests_dir / '_tcex.py'
    out = {
        'state': MISSING,
        'app_version': harness_version(target),
        'plugin_version': harness_version(template),
    }
    if not template.is_file():
        out['state'] = NO_TEMPLATE
    elif target.is_file():
        same = target.read_text(encoding='utf-8') == template.read_text(encoding='utf-8')
        out['state'] = CURRENT if same else DRIFT
    elif tests_dir.is_dir() and (has_profiles(app_dir) or _legacy_conftest(tests_dir)):
        out['state'] = LEGACY
    return out


def _remove(path: Path) -> None:
    if path.is_dir():
        shutil.rmtree(path)
    else:
        path.unlink()


def report(app_dir: Path) -> dict:
    """Read-only report: the harness state plus the leftovers, with result rows for a table."""
    state = harness_state(app_dir)
    found = leftovers(app_dir)
    rows = [result(item['path'], LEFTOVER, item['reason']) for item in found]
    if state['state'] == CURRENT:
        rows.append(
            result(HARNESS_ITEM, EXISTS, f'matches the plugin harness ({state["app_version"]})')
        )
    elif state['state'] == DRIFT:
        rows.append(
            result(
                HARNESS_ITEM,
                DRIFT,
                f'differs from the plugin harness (app {state["app_version"]}, plugin '
                f'{state["plugin_version"]})',
            )
        )
    return {**state, 'leftovers': found, 'results': rows, 'warnings': []}


def apply(app_dir: Path, *, init: bool, sync: bool, remove: bool) -> dict:
    """Make the requested changes, then report: same shape as ``report`` plus ``changed``.

    * ``remove`` deletes exactly the paths ``leftovers`` lists.
    * ``sync`` replaces a drifted tests/_tcex.py with the plugin's.
    * ``init`` creates tests/__init__.py and tests/conftest.py when missing (app-owned, never
      overwritten) and tests/_tcex.py; refused while a tcex-app-testing suite or conftest is
      present (migrate with tcex:test-migrate, or remove the leftovers first).

    Removal runs first, so ``remove`` + ``init`` together turns a leftover-only tests/ into a
    fresh scaffold in one run.
    """
    tests_dir = app_dir / 'tests'
    template = TEMPLATES_TESTS / '_tcex.py'
    target = tests_dir / '_tcex.py'
    rows: list[dict] = []
    warnings: list[str] = []
    changed = False

    if remove:
        for item in leftovers(app_dir):
            _remove(app_dir / item['path'])
            rows.append(result(item['path'], REMOVED, item['reason']))
            changed = True

    state = harness_state(app_dir)
    if sync and state['state'] == DRIFT:
        shutil.copyfile(template, target)
        rows.append(
            result(
                HARNESS_ITEM,
                UPDATED,
                f'refreshed from the plugin harness ({state["app_version"]} -> '
                f'{state["plugin_version"]})',
            )
        )
        changed = True
    elif sync and state['state'] != CURRENT:
        warnings.append(
            f'--sync-harness: there is no {HARNESS_ITEM} to refresh (state: {state["state"]}).'
        )

    if init and state['state'] in (CURRENT, DRIFT):
        warnings.append(f'--init: {HARNESS_ITEM} already exists; nothing was created.')
    elif init and state['state'] == LEGACY:
        if has_profiles(app_dir):
            warnings.append(
                'tests/ holds a tcex-app-testing suite, so --init changed nothing. Migrate it '
                'with the tcex:test-migrate skill, which writes the harness too.'
            )
        else:
            warnings.append(
                "tests/conftest.py is tcex-app-testing's, so --init changed nothing. Remove the "
                'leftovers first (--remove-leftovers), or pass both flags together.'
            )
    elif init and state['state'] == MISSING:
        tests_dir.mkdir(exist_ok=True)
        for name, source in (
            ('__init__.py', None),
            ('conftest.py', TEMPLATES_TESTS / 'conftest.py'),
        ):
            path = tests_dir / name
            if path.exists():
                rows.append(result(f'tests/{name}', EXISTS, 'already present; left as-is'))
            elif source is None:
                path.write_text('', encoding='utf-8')
                rows.append(result(f'tests/{name}', CREATED, 'created empty file'))
            else:
                shutil.copyfile(source, path)
                rows.append(result(f'tests/{name}', CREATED, 'copied from the plugin template'))
        shutil.copyfile(template, target)
        rows.append(result(HARNESS_ITEM, CREATED, f'harness {state["plugin_version"]}'))
        changed = True

    after = report(app_dir)
    reported = {r['item'] for r in rows}
    after['results'] = rows + [r for r in after['results'] if r['item'] not in reported]
    after['warnings'] = warnings
    after['changed'] = changed
    return after
