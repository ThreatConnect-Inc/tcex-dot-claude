#!/usr/bin/env python3
"""TcEx API client migrate — move an app's micro-SDK (submodule or in-repo folder) to api_client/.

Phases (each previews unless its flag says otherwise):

    (default)        analyze: find the micro-SDK, the surface the app uses (imports and call
                     chains, with file:line), its transport (requests / tcex session / a
                     third-party library), auth / retry / error / paging hints, base URLs, and
                     code that is app logic (TcEx, playbook, ThreatConnect mapping) and must stay
                     in the app. Writes nothing.
    --apply          create api_client/ (tcex:api-client-setup's --init: needs --vendor
                     --base-url --auth [--auth-name]) next to the old code, and write the
                     migration checklist to .claude/plans/YYYY-MM/YYYYMMDD_api_client_migration.md.
                     Never changes the app's imports or deletes anything. Refused until the
                     app's tests are on the plugin harness (--skip-test-gate overrides).
    --remove-source  preview removing the old micro-SDK; refused while app code still imports it.
                     With --apply: a submodule via `git submodule deinit -f`, `git rm -f`, and
                     .git/modules/<path>; a folder via `git rm -r` (or a delete when untracked).

Options: --source PATH (the micro-SDK when it cannot be detected), --app-dir, --json.

Run with the project interpreter, from the app root:
    .venv/bin/python <plugin root>/skills/api-client-migrate/tcex_api_client_migrate.py [OPTIONS]

Exit codes: 0 completed (refusals are reported, not errors); 1 usage error / nothing to migrate.

Imports the shared helpers in <plugin root>/scripts (skill_io.py, client_scaffold.py,
test_scaffold.py).
"""

from __future__ import annotations

import argparse
import ast
import io
import re
import shutil
import subprocess
import sys
import tokenize
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PLUGIN_ROOT / 'scripts'))
import client_scaffold  # noqa: E402
import test_scaffold  # noqa: E402
from skill_io import OutputMode, Reporter  # noqa: E402

SKIP_DIRS = {
    '.git', '.venv', '.claude', '__pycache__', 'deps', 'deps_tests', 'tests', 'tests_migrated',
    'api_client', 'log', 'target', 'app_inputs.d', 'dist', 'build',
}  # fmt: skip
STDLIB = set(sys.stdlib_module_names)
# matched against code only (comments and strings removed), so docstrings do not count
APP_LOGIC = [
    (re.compile(r'\b(from|import) tcex\b'), 'imports tcex'),
    (re.compile(r'\bplaybook\w*\b', re.IGNORECASE), 'playbook code'),
    (
        re.compile(r'\bTCEntity\w*\b|\btc_(entity|type|indicator)\w*\b', re.IGNORECASE),
        'ThreatConnect mapping',
    ),
    (re.compile(r'\bwrite_output\b|\bOutputBuffer\b|\boutput_\w+\b'), 'playbook outputs'),
]
SESSION_USE = re.compile(
    r'\bimport requests\b|\bsession\s*\.\s*(get|post|put|patch|delete|request|headers|mount)\b'
)
UTILITY_LIBRARIES = {
    'requests', 'urllib3', 'tcex', 'pydantic', 'idna', 'arrow', 'jmespath', 'dateutil', 'six',
    'typing_extensions', 'certifi', 'charset_normalizer', 'yaml',
}  # fmt: skip
HINTS = {
    'auth': re.compile(
        r"['\"](x-apikey|x-api-key|authorization|apikey|api_key|token|bearer)['\"]|"
        r'\b(username|password|client_id|client_secret|access_token)\b',
        re.IGNORECASE,
    ),
    'retries': re.compile(r'\bRetry\(|\bretr(y|ies)\b|\bbackoff\b|\bsleep\(|\b429\b'),
    'paging': re.compile(r"\bcursor\b|['\"]next['\"]|\boffset\b|\bpage(_size|_token)?\b|links"),
}
URL = re.compile(r"""['"](https?://[^'"\s{]+)""")


# --- discovery -----------------------------------------------------------------------------------


def submodules(app_dir: Path) -> list[str]:
    """Paths declared in .gitmodules."""
    gitmodules = app_dir / '.gitmodules'
    if not gitmodules.is_file():
        return []
    text = gitmodules.read_text(encoding='utf-8', errors='replace')
    return re.findall(r'^\s*path\s*=\s*(\S+)', text, re.MULTILINE)


def app_modules(app_dir: Path, source: str) -> list[Path]:
    """The app's own top-level Python files (the code that uses the micro-SDK)."""
    return sorted(
        p for p in app_dir.glob('*.py') if p.name not in {'setup.py'} and p.stem != source
    )


def top_imports(path: Path) -> set[str]:
    """Top-level package names a file imports (absolute imports only)."""
    try:
        tree = ast.parse(path.read_text(encoding='utf-8', errors='replace'))
    except SyntaxError:
        return set()
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split('.')[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module.split('.')[0])
    return names


def find_sources(app_dir: Path, explicit: str | None) -> list[dict]:
    """Micro-SDK candidates: an explicit path, submodules, and imported in-repo folders."""
    imported: set[str] = set()
    for module in app_dir.glob('*.py'):
        imported |= top_imports(module)
    if explicit:
        kind = 'submodule' if explicit in submodules(app_dir) else 'folder'
        return [{'path': explicit.rstrip('/'), 'kind': kind, 'imported': explicit in imported}]
    found = [
        {'path': path, 'kind': 'submodule', 'imported': Path(path).name in imported}
        for path in submodules(app_dir)
    ]
    known = {item['path'] for item in found}
    for folder in sorted(p for p in app_dir.iterdir() if p.is_dir()):
        name = folder.name
        if name in SKIP_DIRS or name.startswith(('.', 'local-')) or name in known:
            continue
        if name in imported and any(folder.rglob('*.py')):
            found.append({'path': name, 'kind': 'folder', 'imported': True})
    return [item for item in found if item['imported']]


# --- the surface the app uses --------------------------------------------------------------------


def _chain(node: ast.AST) -> str | None:
    """Dotted text of an attribute/call chain ('self.vt.files().get'), or None."""
    parts: list[str] = []
    while True:
        if isinstance(node, ast.Call):
            parts.append('()')
            node = node.func
        elif isinstance(node, ast.Attribute):
            parts.append(f'.{node.attr}')
            node = node.value
        elif isinstance(node, ast.Name):
            parts.append(node.id)
            return ''.join(reversed(parts)).replace('.()', '()')
        else:
            return None


def surface(app_dir: Path, source: str) -> dict:
    """Imports of the micro-SDK and the call chains rooted at them, per app module."""
    imports: list[dict] = []
    calls: dict[str, list[str]] = {}
    for module in app_modules(app_dir, source):
        try:
            tree = ast.parse(module.read_text(encoding='utf-8', errors='replace'))
        except SyntaxError:
            continue
        roots: set[str] = set()
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.ImportFrom)
                and node.module
                and (node.module == source or node.module.startswith(f'{source}.'))
            ):
                for alias in node.names:
                    roots.add(alias.asname or alias.name)
                    imports.append(
                        {'file': module.name, 'line': node.lineno,
                         'import': f'from {node.module} import {alias.name}'}
                    )  # fmt: skip
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.split('.')[0] == source:
                        roots.add(alias.asname or source)
                        imports.append(
                            {'file': module.name, 'line': node.lineno,
                             'import': f'import {alias.name}'}
                        )  # fmt: skip
        # names (or self attributes) assigned from a micro-SDK object become roots too
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                text = _chain(node.value) or ''
                callee = text.split('(')[0].split('.')[-1]
                # follow objects built from a micro-SDK class (Client(...)), not function results
                if text.split('(')[0].split('.')[0] in roots and callee[:1].isupper():
                    for target in node.targets:
                        name = _chain(target)
                        if name:
                            roots.add(name)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call | ast.Attribute):
                text = _chain(node)
                if not text:
                    continue
                for root in roots:
                    if text == root or text.startswith((f'{root}.', f'{root}(')):
                        calls.setdefault(text, []).append(f'{module.name}:{node.lineno}')
                        break
    # keep the longest chains only (drop prefixes of longer ones)
    keys = sorted(calls, key=len, reverse=True)
    kept: dict[str, list[str]] = {}
    for key in keys:
        if not any(other.startswith(key) and other != key for other in kept):
            kept[key] = sorted(set(calls[key]))
    return {'imports': imports, 'calls': dict(sorted(kept.items()))}


# --- what the micro-SDK does ---------------------------------------------------------------------


def code_only(text: str) -> str:
    """Source text with comments and string literals removed."""
    try:
        tokens = tokenize.generate_tokens(io.StringIO(text).readline)
        kept = [t.string for t in tokens if t.type not in (tokenize.COMMENT, tokenize.STRING)]
    except (tokenize.TokenError, SyntaxError):
        return text
    return ' '.join(kept)


def analyze_source(app_dir: Path, source: str) -> dict:
    """Transport, third-party libraries, hints, base URLs, error classes, and app-logic files."""
    root = app_dir / source
    files = sorted(p for p in root.rglob('*.py') if 'tests' not in p.relative_to(root).parts)
    third_party: set[str] = set()
    hints: dict[str, list[str]] = {key: [] for key in HINTS}
    urls: set[str] = set()
    errors: list[str] = []
    app_logic: list[dict] = []
    lines = 0
    uses_session = False
    local = {p.stem for p in files} | {source}
    for path in files:
        text = path.read_text(encoding='utf-8', errors='replace')
        rel = str(path.relative_to(app_dir))
        lines += text.count('\n')
        third_party |= {
            name for name in top_imports(path) if name not in STDLIB and name not in local
        }
        for key, pattern in HINTS.items():
            if pattern.search(text):
                hints[key].append(rel)
        urls |= set(URL.findall(text))
        errors += [
            f'{rel}:{m.group(1)}'
            for m in re.finditer(r'^class (\w+)\((?:\w+\.)?(?:\w*Error|Exception)\)', text, re.M)
        ]
        code = code_only(text)
        uses_session = uses_session or bool(SESSION_USE.search(code))
        reasons = [reason for pattern, reason in APP_LOGIC if pattern.search(code)]
        if reasons:
            app_logic.append({'file': rel, 'reasons': reasons})
    # a vendor library is the transport only when the code never uses requests / a session
    libraries = [] if uses_session else sorted(third_party - UTILITY_LIBRARIES)
    transport = (
        f'third-party library ({", ".join(libraries)})' if libraries else 'requests / tcex session'
    )
    return {
        'files': [str(p.relative_to(app_dir)) for p in files],
        'lines': lines,
        'third_party': sorted(third_party),
        'libraries': libraries,
        'transport': transport,
        'hints': hints,
        'base_urls': sorted(urls),
        'error_classes': errors,
        'app_logic': app_logic,
    }


# --- gate, apply, remove -------------------------------------------------------------------------


def test_gate(app_dir: Path) -> dict:
    """Ready when tests/ is on the plugin harness with at least one test module."""
    harness = test_scaffold.harness_state(app_dir)['state']
    modules = list((app_dir / 'tests').glob('test_*.py'))
    if test_scaffold.has_profiles(app_dir):
        return {
            'status': 'blocked',
            'detail': 'tests are still tcex-app-testing profiles (run tcex:test-migrate first)',
        }  # noqa: E501
    if harness not in (test_scaffold.CURRENT, test_scaffold.DRIFT):
        return {'status': 'blocked', 'detail': 'no plugin test harness (tests/_tcex.py)'}
    if not modules:
        return {'status': 'blocked', 'detail': 'the harness has no tests/test_*.py modules'}
    return {'status': 'ready', 'detail': f'{len(modules)} test modules on the plugin harness'}


def checklist(source: dict, used: dict, info: dict, args: argparse.Namespace) -> str:
    """The migration checklist the engineer works through."""
    now = datetime.now(UTC)
    calls = '\n'.join(
        f'- [ ] `{chain}` — {", ".join(where)}' for chain, where in used['calls'].items()
    )  # noqa: E501
    logic = (
        '\n'.join(
            f'- [ ] `{i["file"]}` ({", ".join(i["reasons"])}): move to the app, not api_client/'
            for i in info['app_logic']
        )
        or '- none found'
    )  # noqa: E501
    errors = ', '.join(f'`{e}`' for e in info['error_classes']) or 'none'
    auth_name = f' (`{args.auth_name}`)' if args.auth_name else ''
    seen_imports = dict.fromkeys(
        f'`{i["import"]}` ({i["file"]}:{i["line"]})' for i in used['imports']
    )
    imports = ', '.join(seen_imports)
    library = (
        f'Override `_send` in `api_client/client.py` to call {", ".join(info["libraries"])} and '
        'return an '
        "`ApiResponse`; turn the library's own retries off, or set `retry_owner = 'library'`."
        if info['libraries']
        else 'Default transport (tcex ExternalSession via `Client.from_tcex`).'
    )
    return f"""---
date: {now.strftime('%Y-%m-%dT%H:%M:%SZ')}
prompt: "Migrate the micro-SDK {source['path']} to api_client/"
type: api-client-migration
status: draft
---

# API client migration: `{source['path']}` ({source['kind']}) → `api_client/`

Vendor `{args.vendor}`, base URL `{args.base_url}`, auth `{args.auth}`{auth_name}.
Transport: {info['transport']}. {library}

## 1. Port the surface the app uses (one `Client` method each, in `api_client/client.py`)

{calls or '- (no call chains found: check the imports below)'}

Imports to replace: {imports}

Keep the method names and return shapes the app relies on where practical; use
`self.request(..., what=...)`, `allow=(404,)` where "not found" is a normal result, and the
`paginate_*` helpers. Drop every endpoint the app does not call.

## 2. Behavior to carry over (or drop in favour of ClientABC)

- Old error classes: {errors} → map to `ApiError` subclasses; keep vendor wording by overriding
  `error_message` / `error_detail` only where it adds information.
- Retries / 429 / backoff in: {', '.join(info['hints']['retries']) or 'none'} → ClientABC owns
  retries now; carry over only vendor specifics (e.g. a quota callback → `on_rate_limit`).
- Paging in: {', '.join(info['hints']['paging']) or 'none'} → `paginate_next_link` /
  `paginate_cursor` / `paginate_offset`.

## 3. Code that is app logic, not API client

{logic}

## 4. Switch the app, prove it, remove the old code

- [ ] App builds `Client.from_tcex(self.tcex, ...)` and catches `ApiError` subclasses for exit
      messages; no import of `{source['path']}` remains.
- [ ] `tcex:test-run`: the full mocked suite passes, unchanged expectations (behavior changes
      are listed and justified).
- [ ] `tcex:api-client-migrate --remove-source` (preview), then `--remove-source --apply`
      once approved.
- [ ] `requirements.txt`: keep only what `api_client/client.py` still imports; `tcex deps`.
"""


def plan_path(app_dir: Path) -> Path:
    """Where the checklist goes (.claude/plans/YYYY-MM/YYYYMMDD_api_client_migration.md)."""
    now = datetime.now(UTC)
    return (
        app_dir
        / '.claude'
        / 'plans'
        / now.strftime('%Y-%m')
        / f'{now:%Y%m%d}_api_client_migration.md'
    )


def still_imported(app_dir: Path, source: str) -> list[str]:
    """file:line of every app import of the old micro-SDK."""
    found = {f'{i["file"]}:{i["line"]}' for i in surface(app_dir, source)['imports']}
    return sorted(found, key=lambda x: (x.split(':')[0], int(x.split(':')[1])))


def remove_source(app_dir: Path, source: dict, *, apply: bool) -> dict:
    """Commands that remove the micro-SDK; run them when apply."""
    path = source['path']
    if source['kind'] == 'submodule':
        commands = [
            ['git', 'submodule', 'deinit', '-f', path],
            ['git', 'rm', '-f', path],
        ]
        extra = f'.git/modules/{path}'
    else:
        tracked = subprocess.run(
            ['git', 'ls-files', '--error-unmatch', path], cwd=app_dir, capture_output=True,
            check=False,
        ).returncode == 0  # fmt: skip
        commands = [['git', 'rm', '-r', '-q', path]] if tracked else []
        extra = '' if tracked else path
    done: list[str] = []
    if apply:
        for command in commands:
            result = subprocess.run(
                command, cwd=app_dir, capture_output=True, text=True, check=False
            )
            if result.returncode != 0:
                return {'commands': commands, 'done': done, 'error': result.stderr.strip()}
            done.append(' '.join(command))
        if extra and (app_dir / extra).exists():
            shutil.rmtree(app_dir / extra)
            done.append(f'removed {extra}')
    return {'commands': [' '.join(c) for c in commands] + ([f'rm -rf {extra}'] if extra else []),
            'done': done, 'error': None}  # fmt: skip


# --- main ----------------------------------------------------------------------------------------


def run(app_dir: Path, args: argparse.Namespace, reporter: Reporter) -> None:  # noqa: C901, PLR0912
    """Analyze, then apply or remove as asked."""
    sources = find_sources(app_dir, args.source)
    if not sources:
        message = 'no micro-SDK found (no imported submodule or in-repo client folder); pass --source PATH'  # noqa: E501
        reporter.error(message)
        reporter.emit_result({'app_dir': str(app_dir), 'error': message}, exit_code=1)
        return
    if len(sources) > 1 and not args.source:
        names = ', '.join(s['path'] for s in sources)
        message = f'several candidates ({names}); pass --source PATH for the one to migrate'
        reporter.error(message)
        reporter.emit_result(
            {'app_dir': str(app_dir), 'error': message, 'candidates': sources}, exit_code=1
        )  # noqa: E501
        return
    source = sources[0]
    name = Path(source['path']).name
    used = surface(app_dir, name)
    info = analyze_source(app_dir, source['path'])
    gate = test_gate(app_dir)
    client_state = client_scaffold.state(app_dir)['state']
    result: dict[str, Any] = {
        'app_dir': str(app_dir), 'source': source, 'surface': used, 'analysis': info,
        'test_gate': gate, 'api_client': client_state, 'applied': False, 'removed': None,
        'warnings': [],
    }  # fmt: skip

    reporter.rule(f'API client migration — {source["path"]} ({source["kind"]})')
    reporter.info(
        f'{len(info["files"])} files, {info["lines"]} lines; transport: {info["transport"]}'
    )
    reporter.table(
        'Surface the app uses', ['Call chain', 'Where'],
        [[chain, ', '.join(where)] for chain, where in used['calls'].items()]
        or [['(none found)', '']],
    )  # fmt: skip
    if info['base_urls']:
        reporter.info('Base URLs: ' + ', '.join(info['base_urls']))
    for key, files in info['hints'].items():
        if files:
            reporter.info(f'{key} code in: {", ".join(files)}')
    for item in info['app_logic']:
        reporter.warning(
            f'app logic in {item["file"]} ({", ".join(item["reasons"])}): stays in the app'
        )  # noqa: E501
    (reporter.success if gate['status'] == 'ready' else reporter.warning)(
        f'Test gate: {gate["status"]} — {gate["detail"]}'
    )  # noqa: E501

    if args.remove_source:
        left = still_imported(app_dir, name)
        if left:
            result['warnings'].append(f'app code still imports {name}: {", ".join(left)}')
        elif client_state not in (client_scaffold.CURRENT, client_scaffold.DRIFT):
            result['warnings'].append(
                'there is no api_client/ yet; migrate before removing the old code'
            )
        else:
            result['removed'] = remove_source(app_dir, source, apply=args.apply)
            verb = 'Removed' if args.apply else 'Would run'
            for line in result['removed']['done'] if args.apply else result['removed']['commands']:
                reporter.info(f'{verb}: {line}')
            if result['removed']['error']:
                result['warnings'].append(f'removal failed: {result["removed"]["error"]}')
    elif args.apply:
        if gate['status'] != 'ready' and not args.skip_test_gate:
            result['warnings'].append(
                f'--apply refused: {gate["detail"]} (the tests prove the migration)'
            )  # noqa: E501
        elif not (args.vendor and args.base_url and args.auth):
            result['warnings'].append(
                '--apply needs --vendor, --base-url and --auth (see the analysis)'
            )  # noqa: E501
        else:
            if gate['status'] != 'ready':
                result['warnings'].append(f'test gate skipped: {gate["detail"]}')
            out = client_scaffold.apply(
                app_dir, init=True, sync=False, vendor=args.vendor, base_url=args.base_url,
                auth=args.auth, auth_name=args.auth_name or '',
            )  # fmt: skip
            result['warnings'] += out['warnings']
            if not out['warnings']:
                target = plan_path(app_dir)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(checklist(source, used, info, args), encoding='utf-8')
                result['applied'] = True
                result['checklist'] = str(target.relative_to(app_dir))
                reporter.success(f'api_client/ created; checklist: {result["checklist"]}')
    for warning in result['warnings']:
        reporter.warning(warning)
    reporter.emit_result(result, exit_code=0)


def main() -> None:
    """Parse arguments and run."""
    parser = argparse.ArgumentParser(description='Migrate a micro-SDK to the standard api_client/.')
    parser.add_argument('--source', help='the micro-SDK path, when it cannot be detected')
    parser.add_argument('--apply', action='store_true', help='create api_client/ + the checklist')
    parser.add_argument('--remove-source', action='store_true', help='remove the old micro-SDK')
    parser.add_argument('--skip-test-gate', action='store_true', help='apply without the test gate')
    parser.add_argument('--vendor')
    parser.add_argument('--base-url')
    parser.add_argument('--auth', choices=sorted(client_scaffold.AUTH_KINDS))
    parser.add_argument('--auth-name')
    parser.add_argument('--app-dir', type=Path, default=None)
    parser.add_argument('--output', choices=OutputMode.choices(), default=OutputMode.AUTO.value)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    app_dir = (args.app_dir or Path.cwd()).resolve()
    if not (app_dir / 'install.json').is_file() and not (app_dir / 'app_spec.yml').is_file():
        sys.stderr.write(f'Error: {app_dir} is not a TcEx app root.\n')
        sys.exit(1)
    reporter = Reporter.from_mode(OutputMode.JSON if args.json else OutputMode.parse(args.output))
    run(app_dir, args, reporter)


if __name__ == '__main__':
    main()
