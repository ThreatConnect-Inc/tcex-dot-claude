#!/usr/bin/env python3
"""TcEx test setup — get an app's tests/ ready for the plugin's test harness, and keep it so.

A plain run is a **preview**: it reports the harness state and any test leftovers and changes
nothing. Each change needs its own flag (the skill asks the user first):

    --init              create tests/__init__.py, tests/conftest.py (both app-owned, never
                        overwritten) and tests/_tcex.py (the plugin-managed harness), for an app
                        with no suite yet. Refused while a tcex-app-testing suite is present
                        (migrate it with tcex:test-migrate) or its conftest is still there.
    --sync-harness      replace a drifted tests/_tcex.py with the plugin's (after a plugin update)
    --remove-leftovers  delete exactly the listed leftovers: deps_tests/, tests/requirements.*,
                        tcex-app-testing files with no profiles, placeholder tests that never run
                        or import the app. Runs before --init, so both together turn a
                        leftover-only tests/ into a fresh scaffold.

Run with the project interpreter, from the app root:
    .venv/bin/python <plugin root>/skills/test-setup/tcex_test_setup.py [OPTIONS]

Other options: --app-dir PATH (default: cwd), --output auto|human|json|plain, --json.

JSON fields: ``app_dir``, ``harness`` (missing / current / drift / legacy / no-template),
``harness_app_version``, ``harness_plugin_version``, ``test_leftovers`` (``{path, reason}``),
``has_profiles`` (a tcex-app-testing suite is present: use tcex:test-migrate), ``changed``,
``warnings``, ``results``.

Exit codes: 0 completed (a refused flag is a warning, not an error); 1 IO error or bad --app-dir.

Imports the shared helpers in <plugin root>/scripts (skill_io.py, test_scaffold.py).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PLUGIN_ROOT / 'scripts'))
import test_scaffold  # noqa: E402
from skill_io import OutputMode, Reporter  # noqa: E402

_ICON = {
    'created': '+',
    'updated': '~',
    'exists': '=',
    'drift': '*',
    'removed': '-',
    'leftover': '!',
}


def run(app_dir: Path, args: argparse.Namespace, reporter: Reporter) -> None:
    """Preview or apply, render the report, and exit."""
    mutate = args.init or args.sync_harness or args.remove_leftovers
    out: dict
    try:
        if mutate:
            out = test_scaffold.apply(
                app_dir, init=args.init, sync=args.sync_harness, remove=args.remove_leftovers
            )
        else:
            out = {**test_scaffold.report(app_dir), 'changed': False}
    except OSError as ex:
        message = f'could not set up tests in {app_dir}: {ex}'
        reporter.error(message)
        reporter.emit_result({'app_dir': str(app_dir), 'error': message}, exit_code=1)
        return
    profiles = test_scaffold.has_profiles(app_dir)

    reporter.rule(f'Test setup — {app_dir}')
    if out['results']:
        reporter.table(
            '',
            ['', 'Item', 'Status', 'Detail'],
            [
                [_ICON.get(r['status'], '?'), r['item'], r['status'], r['detail']]
                for r in out['results']
            ],
        )
    state = out['state']
    if profiles:
        reporter.info(
            'tests/ holds a tcex-app-testing suite: migrate it with the tcex:test-migrate skill '
            '(it writes the harness and removes the old suite on --promote).'
        )
    elif state == test_scaffold.MISSING:
        reporter.info('No test suite yet. --init creates the scaffold.')
    elif state == test_scaffold.DRIFT:
        reporter.info(
            f'{test_scaffold.HARNESS_ITEM} differs from the plugin harness (app '
            f'{out["app_version"]}, plugin {out["plugin_version"]}). --sync-harness replaces it.'
        )
    elif state == test_scaffold.CURRENT and not out['leftovers']:
        reporter.success(f'tests/ is on the plugin harness {out["app_version"]}.')
    if out['leftovers']:
        reporter.info(
            f'{len(out["leftovers"])} leftover(s) listed above are not needed by the harness. '
            '--remove-leftovers deletes them.'
        )
    for warning in out['warnings']:
        reporter.warning(warning)
    if not mutate and (state in (test_scaffold.MISSING, test_scaffold.DRIFT) or out['leftovers']):
        reporter.info('Preview only: nothing was changed.')

    reporter.emit_result(
        {
            'app_dir': str(app_dir),
            'harness': state,
            'harness_app_version': out['app_version'],
            'harness_plugin_version': out['plugin_version'],
            'test_leftovers': out['leftovers'],
            'has_profiles': profiles,
            'changed': out['changed'],
            'warnings': out['warnings'],
            'results': out['results'],
        },
        exit_code=0,
    )


def main() -> None:
    """Parse arguments and run."""
    parser = argparse.ArgumentParser(description='Set up tests/ for the plugin test harness.')
    parser.add_argument('--init', action='store_true', help='create the tests/ scaffold')
    parser.add_argument(
        '--sync-harness', action='store_true', help='replace a drifted tests/_tcex.py'
    )
    parser.add_argument(
        '--remove-leftovers', action='store_true', help='delete the listed test leftovers'
    )
    parser.add_argument('--app-dir', type=Path, default=None, help='app root (default: cwd)')
    parser.add_argument('--output', choices=OutputMode.choices(), default=OutputMode.AUTO.value)
    parser.add_argument('--json', action='store_true', help='alias for --output json')
    args = parser.parse_args()

    app_dir = (args.app_dir or Path.cwd()).resolve()
    if not app_dir.is_dir():
        sys.stderr.write(f'Error: --app-dir {app_dir} is not a directory.\n')
        sys.exit(1)
    reporter = Reporter.from_mode(OutputMode.JSON if args.json else OutputMode.parse(args.output))
    run(app_dir, args, reporter)


if __name__ == '__main__':
    main()
