#!/usr/bin/env python3
"""TcEx API client setup — create an app's api_client/, and keep its managed base class current.

A plain run is a **preview** (reports api_client/client_abc.py's state; changes nothing). Changes:

    --init   create api_client/__init__.py, api_client/client_abc.py (plugin-managed) and
             api_client/client.py (app-owned); needs --vendor NAME --base-url URL --auth KIND
             [--auth-name NAME]. KIND: api_key_header | api_key_query | bearer | basic | oauth2 |
             none. --auth-name: the header or query-parameter name (api_key_*), or the token URL
             (oauth2). Existing files are never overwritten.
    --sync   replace a drifted api_client/client_abc.py with the plugin's (after a plugin update)

Run with the project interpreter, from the app root:
    .venv/bin/python <plugin root>/skills/api-client-setup/tcex_api_client_setup.py [OPTIONS]

JSON fields: ``app_dir``, ``api_client`` (missing / current / drift / no-template),
``api_client_app_version``, ``api_client_plugin_version``, ``changed``, ``warnings``, ``results``.

Exit codes: 0 completed (a refused flag is a warning); 1 IO error or bad --app-dir.

Imports the shared helpers in <plugin root>/scripts (skill_io.py, client_scaffold.py).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PLUGIN_ROOT / 'scripts'))
import client_scaffold  # noqa: E402
from skill_io import OutputMode, Reporter  # noqa: E402

_ICON = {'created': '+', 'updated': '~', 'exists': '=', 'drift': '*'}


def run(app_dir: Path, args: argparse.Namespace, reporter: Reporter) -> None:
    """Preview or apply, render the report, and exit."""
    out: dict
    try:
        if args.init or args.sync:
            out = client_scaffold.apply(
                app_dir,
                init=args.init,
                sync=args.sync,
                vendor=args.vendor or '',
                base_url=args.base_url or '',
                auth=args.auth,
                auth_name=args.auth_name or '',
            )
        else:
            out = {**client_scaffold.report(app_dir), 'changed': False}
    except OSError as ex:
        message = f'could not set up api_client/ in {app_dir}: {ex}'
        reporter.error(message)
        reporter.emit_result({'app_dir': str(app_dir), 'error': message}, exit_code=1)
        return

    reporter.rule(f'API client setup — {app_dir}')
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
    if state == client_scaffold.MISSING:
        reporter.info(
            'No api_client/ yet. --init creates it (or migrate a micro-SDK: api-client-migrate).'
        )
    elif state == client_scaffold.DRIFT:
        reporter.info(
            f'api_client/client_abc.py differs from the plugin (app {out["app_version"]}, plugin '
            f'{out["plugin_version"]}). --sync replaces it; api_client/client.py is never touched.'
        )
    elif state == client_scaffold.CURRENT:
        reporter.success(
            f'api_client/client_abc.py is the plugin API client base {out["app_version"]}.'
        )
    for warning in out['warnings']:
        reporter.warning(warning)

    reporter.emit_result(
        {
            'app_dir': str(app_dir),
            'api_client': state,
            'api_client_app_version': out['app_version'],
            'api_client_plugin_version': out['plugin_version'],
            'changed': out['changed'],
            'warnings': out['warnings'],
            'results': out['results'],
        },
        exit_code=0,
    )


def main() -> None:
    """Parse arguments and run."""
    parser = argparse.ArgumentParser(description='Create or sync the app api_client/ folder.')
    parser.add_argument('--init', action='store_true', help='create api_client/')
    parser.add_argument(
        '--sync', action='store_true', help='refresh a drifted api_client/client_abc.py'
    )
    parser.add_argument('--vendor', help='vendor name used in messages, e.g. "VirusTotal"')
    parser.add_argument('--base-url', help='API base URL, e.g. https://www.virustotal.com/api/v3')
    parser.add_argument('--auth', default='none', choices=sorted(client_scaffold.AUTH_KINDS))
    parser.add_argument('--auth-name', help='header / parameter name, or the OAuth2 token URL')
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
