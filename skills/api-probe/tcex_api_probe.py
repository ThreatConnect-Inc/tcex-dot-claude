#!/usr/bin/env python3
"""Run a saved API probe without the calling agent ever seeing a credential.

A probe is a JSON request spec kept in the app, under ``.claude/api-probes/<name>.json``, so the
next agent (or person) can re-run it. Credentials appear in it only as ``${env:NAME}``
placeholders. This script resolves them **inside its own process** from the environment or the
app's ``.env``, sends the request, and reports the response with every ``.env`` value and every
substituted value masked as ``***<NAME>***``. The full masked response is also written to
``.claude/cache/api-probes/<name>.latest.json``.

Probe file::

    {
      "description": "Look up a file report by hash",
      "method": "GET",
      "url": "https://www.virustotal.com/api/v3/files/{hash}",
      "headers": {"x-apikey": "${env:VT_API_KEY}"},
      "params": {"limit": "10"},
      "json": null,
      "timeout": 30
    }

``{name}`` placeholders (url, params, headers, json) are filled from ``--var name=value``
(non-secret values such as a hash); ``${env:NAME}`` placeholders from the environment / .env.
A body is ``json`` (sent as JSON) or ``data`` (sent as-is).

Run with the project interpreter, from the app root:
    .venv/bin/python <plugin root>/skills/api-probe/tcex_api_probe.py PROBE [--var k=v ...]
        [--allow-write] [--max-body N] [--json]

Guards: GET and HEAD only unless --allow-write; refuses a probe file that contains a literal
.env value (use ${env:NAME}); a missing variable is an error that names it.

Exit codes: 0 response received (any HTTP status), 1 probe/usage error, 2 request failed
(DNS, TLS, timeout, connection).

Imports the shared helpers in <plugin root>/scripts (skill_io.py, pytest_report.py for the .env
reader and masking).
"""

from __future__ import annotations

import argparse
import base64
import http.cookies
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PLUGIN_ROOT / 'scripts'))
import pytest_report  # noqa: E402
from skill_io import OutputMode, Reporter  # noqa: E402

PROBES_DIR = Path('.claude') / 'api-probes'
CACHE_DIR = Path('.claude') / 'cache' / 'api-probes'
READ_METHODS = frozenset({'GET', 'HEAD'})
METHODS = READ_METHODS | {'POST', 'PUT', 'PATCH', 'DELETE'}
ENV_REF = re.compile(r'\$\{env:([A-Za-z_][A-Za-z0-9_]*)\}')
VAR_REF = re.compile(r'(?<!\$)\{([A-Za-z_][A-Za-z0-9_]*)\}')
STEP_REF = re.compile(r'\$\{step:([A-Za-z_][A-Za-z0-9_.]*)\}')
AUTH_TYPES = ('basic', 'bearer', 'api_key', 'oauth2_client_credentials')
MIN_SUBSTITUTED = 4  # mask every substituted credential of at least this length


class ProbeError(Exception):
    """A problem with the probe file or its inputs (exit 1)."""


def _walk(value: Any, fn) -> Any:
    """Apply fn to every string inside a JSON value."""
    if isinstance(value, str):
        return fn(value)
    if isinstance(value, list):
        return [_walk(item, fn) for item in value]
    if isinstance(value, dict):
        return {_walk(k, fn): _walk(v, fn) for k, v in value.items()}
    return value


def resolve(spec: dict, variables: dict[str, str], env: dict[str, str]) -> tuple[dict, dict]:
    """Fill {var} and ${env:NAME} placeholders. Returns (resolved spec, substituted secrets)."""
    used: dict[str, str] = {}
    missing_env: set[str] = set()
    missing_var: set[str] = set()

    def fill(text: str) -> str:
        def env_sub(match: re.Match) -> str:
            name = match.group(1)
            if name not in env:
                missing_env.add(name)
                return match.group(0)
            used[name] = env[name]
            return env[name]

        def var_sub(match: re.Match) -> str:
            name = match.group(1)
            if name not in variables:
                missing_var.add(name)
                return match.group(0)
            return variables[name]

        return ENV_REF.sub(env_sub, VAR_REF.sub(var_sub, text))

    resolved = {key: _walk(value, fill) for key, value in spec.items() if key != 'description'}
    if missing_env:
        raise ProbeError(
            'missing variable(s): ' + ', '.join(sorted(missing_env)) + ' — add them to the '
            "app's .env (or the environment); the probe never needs their values in the file"
        )
    if missing_var:
        raise ProbeError(
            'missing --var value(s): ' + ', '.join(sorted(missing_var)) + ' (pass --var name=value)'
        )
    return resolved, used


def literal_secrets(raw: str, dotenv: dict[str, str]) -> list[str]:
    """Names of .env variables whose value appears literally in the probe file."""
    return sorted(
        name
        for name, value in dotenv.items()
        if len(value) >= pytest_report.MIN_SECRET_LENGTH and value in raw
    )


def _opener(options: dict) -> urllib.request.OpenerDirector:
    """An opener with the probe's TLS options (verify, CA bundle, client cert) and proxy."""
    tls = options.get('tls') or {}
    if tls.get('verify') is False:
        context = ssl._create_unverified_context()  # noqa: S323 - the probe asked for it
    else:
        context = ssl.create_default_context(cafile=tls.get('ca_bundle') or None)
    if tls.get('client_cert'):
        context.load_cert_chain(tls['client_cert'], tls.get('client_key') or None)
    handlers: list[Any] = [urllib.request.HTTPSHandler(context=context)]
    if options.get('proxy'):
        proxy = options['proxy']
        handlers.append(urllib.request.ProxyHandler({'http': proxy, 'https': proxy}))
    return urllib.request.build_opener(*handlers)


def send(resolved: dict, base: dict | None = None) -> dict:
    """Send the request; return status, headers, body text, elapsed ms.

    `base` supplies TLS / proxy / timeout options when `resolved` is a step or token request.
    """
    options = {**(base or {}), **resolved}
    method = str(resolved.get('method', 'GET')).upper()
    url = resolved['url']
    params = resolved.get('params') or {}
    if params:
        url += ('&' if '?' in url else '?') + urllib.parse.urlencode(params, doseq=True)
    headers = {str(k): str(v) for k, v in (resolved.get('headers') or {}).items()}
    body = None
    if resolved.get('json') is not None:
        body = json.dumps(resolved['json']).encode()
        headers.setdefault('Content-Type', 'application/json')
    elif resolved.get('data') is not None:
        data = resolved['data']
        body = (data if isinstance(data, str) else json.dumps(data)).encode()
    headers.setdefault('User-Agent', 'tcex-api-probe')
    if urllib.parse.urlsplit(url).scheme not in ('http', 'https'):
        raise ProbeError(f'only http(s) URLs can be probed, not {url.split(":", 1)[0]}:')
    request = urllib.request.Request(  # noqa: S310 - scheme checked above
        url, data=body, headers=headers, method=method
    )
    started = time.monotonic()
    try:
        with _opener(options).open(request, timeout=float(options.get('timeout', 30))) as response:
            status, reason, raw = response.status, response.reason, response.read()
            response_headers = dict(response.headers.items())
    except urllib.error.HTTPError as ex:  # a non-2xx response is still a response
        status, reason, raw = ex.code, ex.reason, ex.read()
        response_headers = dict(ex.headers.items()) if ex.headers else {}
    return {
        'url': url,
        'status': status,
        'reason': str(reason),
        'headers': response_headers,
        'body': raw.decode('utf-8', errors='replace'),
        'elapsed_ms': round((time.monotonic() - started) * 1000),
    }


def _extract(response: dict, where: str) -> str | None:
    """A value from a response: body.<dotted.path>, header.<Name>, or cookie.<name>."""
    kind, _, path = where.partition('.')
    if kind == 'header':
        return next((v for k, v in response['headers'].items() if k.lower() == path.lower()), None)
    if kind == 'cookie':
        jar: http.cookies.SimpleCookie = http.cookies.SimpleCookie()
        for key, value in response['headers'].items():
            if key.lower() == 'set-cookie':
                jar.load(value)
        return jar[path].value if path in jar else None
    try:
        data: Any = json.loads(response['body'])
    except ValueError:
        return None
    for part in path.split('.') if path else []:
        data = data.get(part) if isinstance(data, dict) else None
    return None if data is None else str(data)


def _fill_steps(value: Any, found: dict[str, str]) -> Any:
    """Replace ${step:NAME} placeholders with values extracted by earlier steps."""

    def sub(match: re.Match) -> str:
        name = match.group(1)
        if name not in found:
            raise ProbeError(f'${{step:{name}}} is not extracted by an earlier step')
        return found[name]

    return _walk(value, lambda text: STEP_REF.sub(sub, text))


def _apply_auth(resolved: dict, derived: dict[str, str]) -> None:
    """Add the probe's `auth` block to its headers / params (independent of api_client/)."""
    auth = resolved.get('auth')
    if not auth:
        return
    kind = auth.get('type')
    headers = resolved.setdefault('headers', {})
    if kind == 'basic':
        pair = base64.b64encode(f'{auth["username"]}:{auth["password"]}'.encode()).decode()
        headers['Authorization'] = f'Basic {pair}'
        derived['basic_auth'] = pair
    elif kind == 'bearer':
        headers['Authorization'] = f'Bearer {auth["token"]}'
    elif kind == 'api_key':
        if auth.get('in', 'header') == 'query':
            resolved.setdefault('params', {})[auth['name']] = auth['value']
        else:
            headers[auth['name']] = auth['value']
    elif kind == 'oauth2_client_credentials':
        form = {'grant_type': 'client_credentials', **(auth.get('extra') or {})}
        if auth.get('scope'):
            form['scope'] = auth['scope']
        token_headers = {'Content-Type': 'application/x-www-form-urlencoded'}
        if auth.get('send_as', 'basic') == 'basic':
            pair = f'{auth["client_id"]}:{auth["client_secret"]}'
            token_headers['Authorization'] = 'Basic ' + base64.b64encode(pair.encode()).decode()
        else:
            form.update(client_id=auth['client_id'], client_secret=auth['client_secret'])
        token_request = {
            'method': 'POST',
            'url': auth['token_url'],
            'headers': token_headers,
            'data': urllib.parse.urlencode(form),
        }
        response = send(token_request, resolved)
        token = _extract(response, 'body.access_token')
        if not token:
            status = response['status']
            raise ProbeError(f'the token request returned HTTP {status} and no access_token')
        derived['access_token'] = token
        headers['Authorization'] = f'Bearer {token}'
    else:
        raise ProbeError(f'unknown auth type {kind!r} (one of {", ".join(AUTH_TYPES)})')


def run_steps(resolved: dict, derived: dict[str, str]) -> None:
    """Run the probe's login steps, then its auth block, filling ${step:NAME} placeholders.

    Steps and token requests may POST (they log in; they do not change vendor data). Every
    extracted value and token is added to `derived` so it is masked.
    """
    for step in resolved.get('steps') or []:
        name = step.get('name', 'step')
        request = _fill_steps({k: v for k, v in step.items() if k != 'extract'}, derived)
        response = send(request, resolved)
        if not response['status'] // 100 == 2:  # noqa: PLR2004
            raise ProbeError(f'login step "{name}" returned HTTP {response["status"]}')
        for key, where in (step.get('extract') or {}).items():
            value = _extract(response, where)
            if value is None:
                raise ProbeError(f'login step "{name}" did not return {where}')
            derived[f'{name}.{key}'] = value
    for key in ('url', 'headers', 'params', 'json', 'data'):
        if key in resolved:
            resolved[key] = _fill_steps(resolved[key], derived)
    _apply_auth(resolved, derived)


def run(app_dir: Path, args: argparse.Namespace, reporter: Reporter) -> None:
    """Load, guard, resolve, send, mask, save, report."""
    probe = (app_dir / args.probe) if not Path(args.probe).is_absolute() else Path(args.probe)
    try:
        if not probe.is_file():
            raise ProbeError(f'probe file not found: {args.probe} (keep probes in {PROBES_DIR}/)')
        raw = probe.read_text(encoding='utf-8')
        try:
            spec = json.loads(raw)
        except ValueError as ex:
            raise ProbeError(f'{args.probe} is not valid JSON: {ex}') from ex
        if not isinstance(spec, dict) or not spec.get('url'):
            raise ProbeError(f'{args.probe} needs at least "url" (and usually "method", "headers")')
        method = str(spec.get('method', 'GET')).upper()
        if method not in METHODS:
            raise ProbeError(f'unsupported method {method}')
        if method not in READ_METHODS and not args.allow_write:
            raise ProbeError(
                f'{method} can change data at the vendor; probes are read-only unless the user '
                'agreed and --allow-write is passed'
            )
        dotenv = pytest_report.read_dotenv(app_dir / '.env')
        leaked = literal_secrets(raw, dotenv)
        if leaked:
            raise ProbeError(
                f'{args.probe} contains the literal value of {", ".join(leaked)}; replace it with '
                '${env:NAME} before running (and do not commit the file as it is)'
            )
        variables = dict(item.split('=', 1) for item in args.var)
        env = {**dotenv, **os.environ}  # variables already set win over .env
        resolved, used = resolve(spec, variables, env)
    except (ProbeError, ValueError) as ex:
        reporter.error(str(ex))
        reporter.emit_result({'probe': args.probe, 'error': str(ex)}, exit_code=1)
        return

    # Every .env value (the shared minimum length) plus every value this probe substituted.
    secrets = {k: v for k, v in dotenv.items() if len(v) >= pytest_report.MIN_SECRET_LENGTH}
    secrets.update({k: v for k, v in used.items() if len(v) >= MIN_SUBSTITUTED})

    def mask(text: str) -> str:
        for name, value in sorted(secrets.items(), key=lambda item: -len(item[1])):
            text = text.replace(value, f'***{name}***')
        return text

    derived: dict[str, str] = {}
    try:
        run_steps(resolved, derived)
        secrets.update({k: v for k, v in derived.items() if len(v) >= MIN_SUBSTITUTED})
        response = send(resolved)
    except ProbeError as ex:
        reporter.error(str(ex))
        reporter.emit_result({'probe': args.probe, 'error': str(ex)}, exit_code=1)
        return
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as ex:
        secrets.update({k: v for k, v in derived.items() if len(v) >= MIN_SUBSTITUTED})
        message = mask(f'request failed: {ex}')
        reporter.error(message)
        reporter.emit_result({'probe': args.probe, 'error': message}, exit_code=2)
        return

    body_text = mask(response['body'])
    try:
        body: Any = json.loads(body_text)
    except ValueError:
        body = body_text
    record = {
        'probe': str(probe.relative_to(app_dir)) if probe.is_relative_to(app_dir) else str(probe),
        'description': spec.get('description', ''),
        'method': method,
        'url': mask(response['url']),
        'status': response['status'],
        'reason': response['reason'],
        'elapsed_ms': response['elapsed_ms'],
        'headers': {k: mask(v) for k, v in response['headers'].items()},
        'body': body,
        'masked': sorted(secrets),
    }
    cache = app_dir / CACHE_DIR
    cache.mkdir(parents=True, exist_ok=True)
    saved = cache / f'{probe.stem}.latest.json'
    saved.write_text(json.dumps(record, indent=2, default=str) + '\n', encoding='utf-8')

    saved_rel = str(saved.relative_to(app_dir))
    shown = body if isinstance(body, str) else json.dumps(body, indent=2)
    truncated = len(shown) > args.max_body
    reporter.rule(f'API probe — {record["probe"]}')
    reporter.info(
        f'{method} {record["url"]} -> {response["status"]} {response["reason"]} '
        f'({response["elapsed_ms"]} ms)'
    )
    note = f'\n… (truncated; full masked response in {saved_rel})' if truncated else ''
    reporter.line(shown[: args.max_body] + note)
    result = {**record, 'truncated': truncated, 'saved': saved_rel}
    if truncated:
        result['body'] = shown[: args.max_body]
    reporter.emit_result(result, exit_code=0)


def main() -> None:
    """Parse arguments and run the probe."""
    parser = argparse.ArgumentParser(description='Run a saved API probe with masked credentials.')
    parser.add_argument('probe', help=f'probe file, e.g. {PROBES_DIR}/lookup_file.json')
    parser.add_argument('--var', action='append', default=[], help='name=value for {name}')
    parser.add_argument('--allow-write', action='store_true', help='allow POST/PUT/PATCH/DELETE')
    parser.add_argument('--max-body', type=int, default=20000, help='body characters to report')
    parser.add_argument('--app-dir', type=Path, default=None, help='app root (default: cwd)')
    parser.add_argument('--output', choices=OutputMode.choices(), default=OutputMode.AUTO.value)
    parser.add_argument('--json', action='store_true', help='alias for --output json')
    args = parser.parse_args()
    app_dir = (args.app_dir or Path.cwd()).resolve()
    if any('=' not in item for item in args.var):
        sys.stderr.write('Error: --var takes name=value.\n')
        sys.exit(1)
    reporter = Reporter.from_mode(OutputMode.JSON if args.json else OutputMode.parse(args.output))
    run(app_dir, args, reporter)


if __name__ == '__main__':
    main()
