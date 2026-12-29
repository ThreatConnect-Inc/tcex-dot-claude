"""Shared helper: an app's api_client/ folder relative to the plugin's API client base class.

A library, not a command (no ``__main__``). Imported by:

* ``skills/up/tcex_init.py`` — reports a drifted ``api_client/client_abc.py`` (read-only);
* ``skills/api-client-setup/tcex_api_client_setup.py`` — the same report, plus ``--init`` (create
  api_client/) and ``--sync`` (refresh a drifted ``api_client/client_abc.py``);
* ``skills/api-client-migrate/tcex_api_client_migrate.py`` — ``--init`` on ``--apply``.

Standard library only at import time: ``tcex_init.py`` runs before a .venv exists.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
TEMPLATES_SDK = PLUGIN_ROOT / 'templates' / 'api_client'
ABC_ITEM = 'api_client/client_abc.py'
_VERSION = re.compile(r"^CLIENT_ABC_VERSION = ['\"]([^'\"]+)['\"]", re.MULTILINE)

CREATED = 'created'
UPDATED = 'updated'
EXISTS = 'exists'
DRIFT = 'drift'

MISSING = 'missing'
CURRENT = 'current'
NO_TEMPLATE = 'no-template'

#: auth kinds --init understands -> (constructor arguments, auth expression, client_abc imports)
AUTH_KINDS: dict[str, tuple[str, str, str]] = {
    'api_key_header': ('api_key: str', "ApiKeyHeader('{name}', api_key)", 'ApiKeyHeader'),
    'api_key_query': ('api_key: str', "ApiKeyQuery('{name}', api_key)", 'ApiKeyQuery'),
    'bearer': ('token: str', 'Bearer(token)', 'Bearer'),
    'basic': ('username: str, password: str', 'Basic(username, password)', 'Basic'),
    'oauth2': (
        'client_id: str, client_secret: str',
        "OAuth2ClientCredentials('{name}', client_id, client_secret)",
        'OAuth2ClientCredentials',
    ),
    'none': ('', 'None', ''),
}


def result(item: str, status: str, detail: str) -> dict[str, str]:
    """One result record (the shape the scaffold scripts report)."""
    return {'item': item, 'status': status, 'detail': detail}


def abc_version(path: Path) -> str | None:
    """CLIENT_ABC_VERSION a base-class file declares, if any."""
    if not path.is_file():
        return None
    match = _VERSION.search(path.read_text(encoding='utf-8', errors='replace'))
    return match.group(1) if match else None


def state(app_dir: Path) -> dict:
    """``state`` (current / drift / missing / no-template), ``app_version``, ``plugin_version``."""
    template = TEMPLATES_SDK / 'client_abc.py'
    target = app_dir / ABC_ITEM
    out = {
        'state': MISSING,
        'app_version': abc_version(target),
        'plugin_version': abc_version(template),
    }
    if not template.is_file():
        out['state'] = NO_TEMPLATE
    elif target.is_file():
        same = target.read_text(encoding='utf-8') == template.read_text(encoding='utf-8')
        out['state'] = CURRENT if same else DRIFT
    return out


def report(app_dir: Path) -> dict:
    """Read-only report with table rows."""
    out = state(app_dir)
    rows = []
    if out['state'] == CURRENT:
        rows.append(
            result(ABC_ITEM, EXISTS, f'matches the plugin API client base ({out["app_version"]})')
        )
    elif out['state'] == DRIFT:
        rows.append(
            result(
                ABC_ITEM,
                DRIFT,
                f'differs from the plugin API client base (app {out["app_version"]}, plugin '
                f'{out["plugin_version"]})',
            )
        )
    return {**out, 'results': rows, 'warnings': []}


def render_client(vendor: str, base_url: str, auth: str, auth_name: str) -> str:
    """The text of a new api_client/client.py for a vendor, base URL, and auth kind."""
    args, expression, imports = AUTH_KINDS[auth]
    constants = [f"BASE_URL = '{base_url}'"]
    if auth == 'oauth2':
        constants.append(f"TOKEN_URL = '{auth_name}'")
        expression = expression.replace("'{name}'", 'TOKEN_URL')
    expression = expression.format(name=auth_name)
    names = sorted({'ClientABC', *([imports] if imports else [])})
    import_line = f'from .client_abc import {", ".join(names)}'
    params = [*(f'        {arg.strip()},' for arg in args.split(',') if arg.strip())]
    signature = '\n'.join(
        [
            '        self,',
            *params,
            '        *,',
            '        base_url: str = BASE_URL,',
            '        **kwargs: Any,',
        ]
    )
    constant_text = '\n'.join(constants)
    return f'''"""{vendor} API client: every endpoint this app uses, as one method each."""

from typing import Any

{import_line}

{constant_text}


class Client(ClientABC):
    """{vendor} API (retries, errors, auth and paging come from ClientABC)."""

    vendor = '{vendor}'

    def __init__(
{signature}
    ) -> None:
        """Configure the client; kwargs (session, verify, proxies, timeout, log) go to ClientABC."""
        auth = {expression}
        super().__init__(base_url, auth, **kwargs)

    # Add one method per endpoint the app uses, e.g.:
    #     def get_thing(self, thing_id: str) -> dict:
    #         response = self.request('GET', f'/things/{{thing_id}}', what='the thing')
    #         return self.json_of(response, 'the thing')
'''


def apply(
    app_dir: Path,
    *,
    init: bool,
    sync: bool,
    vendor: str = '',
    base_url: str = '',
    auth: str = 'none',
    auth_name: str = '',
) -> dict:
    """Create api_client/ (``init``) and/or refresh a drifted client_abc.py (``sync``); report."""
    client_dir = app_dir / 'api_client'
    template = TEMPLATES_SDK / 'client_abc.py'
    rows: list[dict] = []
    warnings: list[str] = []
    changed = False
    current = state(app_dir)

    if sync and current['state'] == DRIFT:
        shutil.copyfile(template, client_dir / 'client_abc.py')
        rows.append(
            result(
                ABC_ITEM,
                UPDATED,
                f'refreshed ({current["app_version"]} -> {current["plugin_version"]})',
            )
        )
        changed = True
    elif sync and current['state'] == MISSING:
        warnings.append('--sync: there is no api_client/client_abc.py to refresh; use --init.')

    if init:
        if auth not in AUTH_KINDS:
            warnings.append(f'--init: unknown --auth {auth!r} (one of {", ".join(AUTH_KINDS)}).')
        elif auth in ('api_key_header', 'api_key_query', 'oauth2') and not auth_name:
            warnings.append(
                f'--init: --auth {auth} needs --auth-name (the header or parameter name, or the '
                'OAuth2 token URL).'
            )
        elif not vendor or not base_url:
            warnings.append('--init needs --vendor and --base-url.')
        else:
            client_dir.mkdir(exist_ok=True)
            files = {
                'client_abc.py': None,
                '__init__.py': (TEMPLATES_SDK / '__init__.py').read_text(encoding='utf-8'),
                'client.py': render_client(vendor, base_url, auth, auth_name),
            }
            for name, text in files.items():
                path = client_dir / name
                if path.exists():
                    rows.append(result(f'api_client/{name}', EXISTS, 'already present; left as-is'))
                    continue
                if text is None:
                    shutil.copyfile(template, path)
                else:
                    path.write_text(text, encoding='utf-8')
                rows.append(result(f'api_client/{name}', CREATED, 'from the plugin template'))
                changed = True

    after = report(app_dir)
    seen = {r['item'] for r in rows}
    after['results'] = rows + [r for r in after['results'] if r['item'] not in seen]
    after['warnings'] = warnings
    after['changed'] = changed
    return after
