#!/usr/bin/env python3
"""Migrate a tcex-app-testing profile suite to the plugin's pytest harness.

The old suite keeps one folder per feature under tests/, each with a profiles.d/ of JSON
profiles. This script turns every profile into a `Case` in a pytest module, one module per
feature folder, and checks the result against the old suite before anything is replaced.

Three phases, each previewed first (nothing changes without --apply):

    (plain run)          preview: what each feature becomes, and every TODO the script cannot
                         port by itself
    --apply              write the new suite to a staging folder (default tests_migrated/) with
                         the harness, conftest.py, one test_<feature>.py per feature, and a
                         migration.json manifest (legacy profile -> case id)
    --parity             run the old suite and the staged suite, and compare the outcome of every
                         legacy profile (read-only apart from .claude/cache/test-migrate/)
    --promote            preview replacing the old suite with the staged one
    --promote --apply    do it: remove the old suite's files, move the staged files into tests/,
                         delete tests/requirements.txt / requirements.lock and deps_tests/

Case ids are generated as <action>__<condition>__<expected> from the profile's tc_action, its
file name, and its exit code; every case keeps legacy='<Feature>/<profile>' for the parity check.

Run with the project interpreter, from the app root:
    .venv/bin/python <plugin root>/skills/test-migrate/tcex_test_migrate.py [OPTIONS]

Exit codes: 0 done (preview, apply, parity with no regressions, promote); 1 an error, or parity
found a legacy profile that passed before and does not pass now.

Imports the shared helpers in <plugin root>/scripts (skill_io.py, pytest_report.py).
"""

from __future__ import annotations

import argparse
import ast
import base64
import binascii
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_TESTS = PLUGIN_ROOT / 'templates' / 'tests'

sys.path.insert(0, str(PLUGIN_ROOT / 'scripts'))
import pytest_report  # noqa: E402
from skill_io import OutputMode, Reporter  # noqa: E402

STAGING_DEFAULT = 'tests_migrated'
MANIFEST = 'migration.json'
CACHE = Path('.claude') / 'cache' / 'test-migrate'

# Files the old framework scaffolded at the top of tests/ (removed by --promote).
LEGACY_TOP_FILES = (
    'conftest.py',
    'custom.py',
    'profiles.py',
    'validate.py',
    'validate_custom.py',
    'validate_feature.py',
    'requirements.txt',
    'requirements.lock',
)
# Files inside each feature folder.
LEGACY_FEATURE_FILES = (
    '__init__.py',
    'test_profiles.py',
    'custom_feature.py',
    'validate_feature.py',
)

# Old output operators that map onto a harness matcher (or a plain value).
MATCHER_OPS = {
    'is_number': 'IsNumber',
    'is_url': 'IsUrl',
    'is_date': 'IsDate',
    'rex': 'Regex',
    'heq': 'Sha256',
}

_MIGRATE_NOTE = '# TODO(migrate): '


# -- helpers -------------------------------------------------------------------------------------


def snake(text: str) -> str:
    """CamelCase / free text -> lowercase snake (IDNA -> idna, CamelToSnake -> camel_to_snake)."""
    text = re.sub(r'(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])', '_', text)
    return re.sub(r'[^a-z0-9]+', '_', text.lower()).strip('_') or 'x'


class Call:
    """A matcher call, e.g. JsonEq(value, exclude=[...]); the value wraps like any literal."""

    def __init__(self, name: str, value: Any, extra: list[str] | None = None) -> None:
        """Hold the callable's name, its first argument, and any keyword arguments."""
        self.name, self.value, self.extra = name, value, extra or []

    def __repr__(self) -> str:
        """Render the call on one line."""
        return f'{self.name}({", ".join([repr(self.value), *self.extra])})'


class Raw:
    """A value rendered as source code verbatim (a matcher constructor call)."""

    def __init__(self, code: str) -> None:
        """Hold the source code to render."""
        self.code = code

    def __repr__(self) -> str:
        """Return the code verbatim."""
        return self.code


def _is_inert(stmt: ast.stmt) -> bool:
    """True for statements that change nothing a test observes.

    pass, a docstring, a super() call, a log/warning call (``x.log.warning(...)``), or an ``if``
    whose branches hold only such statements (the template's "run_method is not inline" warning).
    """
    if isinstance(stmt, ast.Pass):
        return True
    if isinstance(stmt, ast.If):
        return all(_is_inert(s) for s in [*stmt.body, *stmt.orelse])
    if not isinstance(stmt, ast.Expr):
        return False
    if isinstance(stmt.value, ast.Constant):
        return True  # docstring
    call = stmt.value
    if not isinstance(call, ast.Call):
        return False
    func = call.func
    if (
        isinstance(func, ast.Attribute)
        and isinstance(func.value, ast.Call)
        and isinstance(func.value.func, ast.Name)
        and func.value.func.id == 'super'
    ):
        return True
    chain = ast.unparse(func)
    return '.log.' in f'.{chain}.' or chain.startswith(('warnings.warn', 'log.', 'logger.'))


def _is_trivial_hook_file(path: Path) -> bool:
    """True when every method in the file is inert (see _is_inert) — nothing to port."""
    if not path.is_file():
        return True
    try:
        tree = ast.parse(path.read_text(encoding='utf-8'))
    except SyntaxError:
        return False
    return all(
        _is_inert(stmt)
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef)
        for stmt in node.body
    )


def legacy_features(tests_dir: Path) -> list[Path]:
    """Feature folders of an old suite: tests/<Feature>/profiles.d/."""
    return sorted(p.parent for p in tests_dir.glob('*/profiles.d') if p.is_dir())


def top_level_tests(tests_dir: Path) -> tuple[list[str], list[str]]:
    """Split tests/test_*.py into (obsolete: they test tcex-app-testing itself, hand-written)."""
    obsolete, hand_written = [], []
    for path in sorted(tests_dir.glob('test_*.py')):
        text = path.read_text(encoding='utf-8', errors='replace')
        if 'tcex_app_testing' in text and 'def test_framework_version' in text:
            obsolete.append(path.name)
        else:
            hand_written.append(path.name)
    return obsolete, hand_written


def stale_folders(tests_dir: Path) -> list[Path]:
    """Folders under tests/ that hold nothing but __pycache__ (leftovers of removed features)."""
    return sorted(
        p
        for p in tests_dir.iterdir()
        if p.is_dir()
        and p.name != '__pycache__'
        and all(child.name == '__pycache__' for child in p.iterdir())
    )


def is_job_app(app_dir: Path) -> bool:
    """True for a Job app (install.json runtimeLevel Organization)."""
    install = json.loads((app_dir / 'install.json').read_text(encoding='utf-8'))
    return install.get('runtimeLevel', '').lower() == 'organization'


JOB_TODO = (
    'Job app: the old suite ran against a real ThreatConnect. Fake each case\'s ThreatConnect '
    'calls with the tc_api fixture (and check result.files / result.results), or move the case '
    'to LIVE_CASES'
)


def declared_outputs(app_dir: Path) -> set[str]:
    """Names of the output variables install.json declares."""
    install = json.loads((app_dir / 'install.json').read_text(encoding='utf-8'))
    return {v['name'] for v in install.get('playbook', {}).get('outputVariables', [])}


# -- profile -> case -----------------------------------------------------------------------------


BINARY_INLINE_MAX = 200  # bytes; larger or non-text Binary values go to a tests/data/ file


def _short(label: str, feature_snake: str) -> str:
    """A short file stem: drop the feature prefix and success_/negative_ from a profile label."""
    stem = snake(label)
    stem = stem.removeprefix(f'{feature_snake}_')
    return re.sub(r'^(success|negative|fail|failure)_', '', stem) or stem


class BinaryStore:
    """Decide how a Binary value is written into a module: inline bytes or a tests/data/ file.

    The old framework kept Binary values as base64 text (staged values were decoded before
    staging; outputs were read back undecoded). The harness works with real bytes.
    """

    def __init__(self, feature: str) -> None:
        """Collect the data files for one feature module."""
        self.folder = snake(feature)
        self.files: dict[str, bytes] = {}

    def value(self, b64_text: Any, label: str) -> Any:
        """Base64 text -> a bytes literal, or a reference to a data file holding the bytes."""
        if not isinstance(b64_text, str):
            return b64_text
        try:
            data = base64.b64decode(b64_text, validate=True)
        except (binascii.Error, ValueError):
            return b64_text  # not base64 after all: keep it as written
        if len(data) <= BINARY_INLINE_MAX and _is_text(data):
            return data
        name = f'{_short(label, self.folder)}.bin'
        self.files[f'{self.folder}/{name}'] = data
        return Raw(f'data({name!r})')

    def values(self, b64_list: Any, label: str) -> Any:
        """The same for a BinaryArray (a list of base64 strings)."""
        if not isinstance(b64_list, list):
            return self.value(b64_list, label)
        return [self.value(item, f'{label}_{index}') for index, item in enumerate(b64_list)]


def _is_text(data: bytes) -> bool:
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        return False
    return all(ch.isprintable() or ch in '\n\r\t' for ch in text)


def _deep_args(spec: dict[str, Any]) -> list[str]:
    """Extra DeepEq/JsonEq arguments (exclude, ignore_order) an old spec asked for."""
    args = []
    exclude = spec.get('exclude_paths') or spec.get('exclude') or []
    if exclude:
        args.append(f'exclude={list(exclude)!r}')
    if spec.get('ignore_order'):
        args.append('ignore_order=True')
    return args


def _expected(  # noqa: PLR0911 - one return per old operator
    spec: Any,
    todos: list[str],
    where: str,
    var_type: str = 'String',
    binary: BinaryStore | None = None,
) -> Any:
    """Map one old output/exit-message spec onto an expected value or matcher."""
    if not isinstance(spec, dict):
        return spec
    op = spec.get('op', 'eq')
    value = spec.get('expected_output')
    is_binary = var_type in ('Binary', 'BinaryArray') and binary is not None
    if is_binary and binary is not None and op in ('eq', '=', 'dd') and value is not None:
        value = binary.values(value, where.split('/', 1)[-1].replace(' output ', '__'))
    if op in ('eq', '='):
        return value
    if op == 'skip':
        return Raw('ANY')
    if op == 'dd':
        args = _deep_args(spec)
        if not args:
            return value
        if args == ['ignore_order=True'] and isinstance(value, list):
            return Call('Unordered', value)
        return Call('DeepEq', value, args)
    if op in ('jeq', 'json_eq'):
        return Call('JsonEq', value, _deep_args(spec))
    if op == 'heq' and is_binary:
        return Call('Sha256', value, ['of_base64=True'])
    if op in MATCHER_OPS:
        matcher = MATCHER_OPS[op]
        if matcher in ('Regex', 'Sha256'):
            return Raw(f'{matcher}({value!r})')
        return Raw(f'{matcher}()')
    todos.append(f'{where}: operator {op!r} (expected {value!r}) has no matcher — write the check')
    return Raw('ANY')


def _referenced(key: str, inputs: dict, kvstore: dict) -> bool:
    others = [v for k, v in kvstore.items() if k != key]
    haystack = json.dumps(inputs, default=repr) + json.dumps(others, default=repr)
    return key in haystack


def _outcome_segment(exit_code: int, exit_message: Any) -> str:
    if exit_code == 0:
        return 'succeeds'
    if isinstance(exit_message, str) and exit_message.startswith('Input validation errors'):
        return 'fails_validation'
    return f'fails_with_exit_{exit_code}'


_REF = re.compile(r'^\$\{(?P<kind>[a-zA-Z_]+)(?P<sep>[.:])(?P<key>[^}]*)\}$')
_ANY_REF = re.compile(r'\$\{[a-zA-Z_]+[.:][^}]*\}')


def _env_name(text: str) -> str:
    return re.sub(r'[^A-Za-z0-9]+', '_', text).strip('_').upper()


def _secret_env_name(value: str) -> str | None:
    """The env var name for a tcex-app-testing secret reference, or None if it is not one.

    ${env.NAME} -> NAME; ${vault.key.field} -> KEY_FIELD; the legacy path forms
    ${env:/a/b/key/field} (also envs:, remote:, vault:) -> KEY_FIELD (the old framework took the
    last two path parts the same way); ${env:NAME} -> NAME.
    """
    match = _REF.match(value)
    if match is None:
        return None
    kind, sep, key = match['kind'], match['sep'], match['key']
    if sep == '.' and kind == 'env':
        return _env_name(key)
    if sep == '.' and kind == 'vault' and '.' in key:
        return _env_name(key.replace('"', '').replace('\\', ''))
    if sep == ':' and kind in ('env', 'envs', 'remote', 'vault'):
        parts = [p for p in key.split('/') if p]
        return _env_name('_'.join(parts[-2:]) if key.startswith('/') else key)
    return None


def _port_refs(value: Any, names: list[str], todos: list[str], where: str) -> Any:
    """Replace secret references with Env(...) (recording names); flag the rest."""
    if isinstance(value, list):
        return [_port_refs(v, names, todos, where) for v in value]
    if isinstance(value, dict):
        return {k: _port_refs(v, names, todos, f'{where}.{k}') for k, v in value.items()}
    if not isinstance(value, str) or '${' not in value:
        return value
    name = _secret_env_name(value)
    if name is not None:
        if name not in names:
            names.append(name)
        return Raw(f'Env({name!r})')
    for ref in _ANY_REF.findall(value):
        todos.append(f'{where}: {ref} is not ported (staged ThreatConnect data or text around a '
                     'reference) — stage it in the test')
    return value


def profile_to_case(  # noqa: C901, PLR0912, PLR0915 - one branch per profile feature
    feature: str, path: Path, declared: set[str], binary: BinaryStore
) -> dict[str, Any]:
    """Convert one profile to a case description (fields, style, todos, notes)."""
    data = json.loads(path.read_text(encoding='utf-8'))
    legacy = f'{feature}/{path.stem}'
    todos: list[str] = []
    notes: list[str] = []
    stage = data.get('stage') or {}

    inputs: dict[str, Any] = {}
    for section in ('defaults', 'optional', 'required'):
        inputs.update((data.get('inputs') or {}).get(section) or {})
    dropped = sorted(k for k in inputs if k.startswith('tc_') and k != 'tc_action')
    for key in dropped:
        inputs.pop(key)
    env_names: list[str] = []
    inputs = _port_refs(inputs, env_names, todos, f'{legacy} input')

    kvstore = dict(stage.get('kvstore') or {})
    unused = [k for k in kvstore if not _referenced(k, inputs, kvstore)]
    for key in unused:
        kvstore.pop(key)
    for key, value in kvstore.items():  # staged Binary values were base64 text
        if key.endswith(('!Binary', '!BinaryArray')):
            name = key.split(':', 2)[-1].rsplit('!', 1)[0]
            kvstore[key] = binary.values(value, f'{path.stem}__staged_{name}')

    style = 'mocked'
    environments = data.get('environments') or []
    if environments and 'build' not in environments:
        style = 'live'
        notes.append(
            f'live: the old suite ran this only in {environments!r}, never in CI ("build"); '
            'list any credentials it needs in @pytest.mark.live(env=[...])'
        )
        todos.append(
            f'{legacy}: live case with values recorded from one run — keep only stable checks '
            '(status, content type, chosen fields); exclude volatile ones (dates, ids, origin IPs)'
        )
    if stage.get('threatconnect'):
        style = 'live'
        todos.append(f'{legacy}: stage.threatconnect is not ported — stage it in the live test')
    if stage.get('vault') and not env_names:
        style = 'live'
        todos.append(f'{legacy}: stage.vault is not ported — read the values with Env(...)')
    if env_names:
        style = 'live'
        notes.append(
            'live: credentials come from the environment / .env: ' + ', '.join(env_names)
        )
    if stage.get('request'):
        todos.append(f'{legacy}: stage.request (recorded HTTP) is not ported — mock it')
    if stage.get('env'):
        todos.append(f'{legacy}: stage.env is not ported — pass env= to run_playbook')
    if data.get('custom'):
        todos.append(f'{legacy}: profile "custom" data {data["custom"]!r} fed a custom hook')
    if data.get('validation_criteria'):
        todos.append(f'{legacy}: validation_criteria is not ported')
    if data.get('configs') or data.get('trigger_id'):
        todos.append(f'{legacy}: service-app profile (configs/trigger_id) — not supported yet')

    exit_codes = data.get('exit_codes') or [0]
    if len(exit_codes) > 1:
        todos.append(f'{legacy}: several exit codes {exit_codes} allowed — kept the first')
    exit_code = int(exit_codes[0])

    message_spec = data.get('exit_message') or {}
    exit_message: Any = None
    if isinstance(message_spec, dict) and message_spec.get('expected_output') is not None:
        exit_message = _expected(message_spec, todos, f'{legacy} exit_message')
        if isinstance(exit_message, str):
            exit_message = exit_message.removesuffix('\n')

    outputs: dict[str, Any] = {}
    extra_outputs: dict[str, str] = {}
    for key, spec in (data.get('outputs') or {}).items():
        name, _, var_type = key.split(':', 2)[-1].rpartition('!')
        outputs[name] = _expected(spec, todos, f'{legacy} output {name}', var_type, binary)
        if name not in declared:
            extra_outputs[name] = var_type
    # The old framework requested only the outputs a profile listed (tc_playbook_out_variables),
    # as a downstream app would; keep that when the profile lists a subset.
    request_outputs = None if declared <= set(outputs) else list(outputs)

    action = inputs.get('tc_action')
    condition = re.sub(r'^(success|negative|fail|failure)_', '', path.stem.lower())
    case_id = '__'.join(
        [
            snake(action) if isinstance(action, str) else snake(feature),
            snake(condition),
            _outcome_segment(exit_code, exit_message),
        ]
    )
    return {
        'id': case_id,
        'legacy': legacy,
        'style': style,
        'inputs': inputs,
        'env_names': env_names,
        'kvstore': kvstore,
        'exit_code': exit_code,
        'exit_message': exit_message,
        'outputs': outputs,
        'extra_outputs': extra_outputs,
        'request_outputs': request_outputs,
        'todos': todos,
        'notes': notes,
        'dropped_inputs': dropped,
        'unused_kvstore': unused,
    }


def plan_feature(feature_dir: Path, declared: set[str]) -> dict[str, Any]:
    """Convert every profile of one feature folder."""
    feature = feature_dir.name
    binary = BinaryStore(feature)
    cases = [
        profile_to_case(feature, path, declared, binary)
        for path in sorted((feature_dir / 'profiles.d').glob('*.json'))
    ]
    seen: dict[str, int] = {}
    for case in cases:  # ids must be unique within a module
        count = seen.get(case['id'], 0)
        seen[case['id']] = count + 1
        if count:
            case['id'] = f'{case["id"]}_{count + 1}'
    hooks = [
        name
        for name in ('custom_feature.py', 'validate_feature.py')
        if not _is_trivial_hook_file(feature_dir / name)
    ]
    todos = [f'{feature}/{name}: custom hook code — port it by hand' for name in hooks]
    return {
        'feature': feature,
        'module': f'test_{snake(feature)}.py',
        'function': f'test_{snake(feature)}',
        'cases': cases,
        'hooks': hooks,
        'data_files': binary.files,
        'todos': todos + [t for c in cases for t in c['todos']],
    }


# -- rendering -----------------------------------------------------------------------------------


def _wrapped(value: str | bytes, indent: int, width: int) -> str:
    """('piece' 'piece' ...) with each piece's repr fitting in the line width."""
    inner = ' ' * (indent + 4)
    budget = max(20, width - len(inner) - 4)  # room for quotes and an escape at the cut
    pieces: list[str] = []
    start = 0
    while start < len(value):
        size = budget
        while size > 1 and len(repr(value[start : start + size])) > budget:
            size -= max(1, size // 10)
        # do not cut inside a surrogate pair / multi-byte char: repr handles str and bytes safely
        pieces.append(repr(value[start : start + size]))
        start += size
    return '(\n' + '\n'.join(f'{inner}{piece}' for piece in pieces) + f'\n{" " * indent})'


def _literal(value: Any, indent: int, width: int = 100, start: int | None = None) -> str:
    """Render a value as source: one line when it fits, else one dict key / list item per line.

    A str or bytes value too long for one line becomes a parenthesized concatenation of
    pieces (which ruff accepts, and E501 is satisfied); everything else is repr().
    """
    flat = repr(value)
    if (indent if start is None else start) + len(flat) + 1 <= width:  # +1: trailing comma
        return flat
    pad, inner = ' ' * indent, ' ' * (indent + 4)
    if isinstance(value, str | bytes) and value:
        return _wrapped(value, indent, width)
    if isinstance(value, Call):
        args = [
            f'{inner}{_literal(value.value, indent + 4, width)},',
            *(f'{inner}{e},' for e in value.extra),
        ]
        return f'{value.name}(\n' + '\n'.join(args) + f'\n{pad})'
    if isinstance(value, Raw):
        return f'(\n{inner}{flat}\n{pad})'
    if not isinstance(value, dict | list) or not value:
        return flat
    if isinstance(value, dict):
        items = [
            f'{inner}{k!r}: {_literal(v, indent + 4, width, indent + 6 + len(repr(k)))},'
            for k, v in value.items()
        ]
        return '{\n' + '\n'.join(items) + f'\n{pad}}}'
    items = [f'{inner}{_literal(v, indent + 4, width)},' for v in value]
    return '[\n' + '\n'.join(items) + f'\n{pad}]'


def _render_case(case: dict[str, Any]) -> str:
    pad = ' ' * 8
    lines = [f'    Case(\n{pad}{case["id"]!r},']
    for todo in case['todos']:
        lines.append(f'{pad}{_MIGRATE_NOTE}{todo.split(": ", 1)[-1]}')
    for note in case.get('notes', []):
        lines.append(f'{pad}# note(migrate): {note}')
    lines.append(f'{pad}inputs={_literal(case["inputs"], 8, start=15)},')
    if case['kvstore']:
        lines.append(f'{pad}kvstore={_literal(case["kvstore"], 8, start=16)},')
    if case['exit_code'] != 0:
        lines.append(f'{pad}exit_code={case["exit_code"]},')
    if case['exit_message'] is not None:
        lines.append(f'{pad}exit_message={_literal(case["exit_message"], 8, start=21)},')
    if not case.get('job'):
        lines.append(f'{pad}outputs={_literal(case["outputs"], 8, start=16)},')
    if case['extra_outputs']:
        lines.append(f'{pad}extra_outputs={_literal(case["extra_outputs"], 8, start=22)},')
    if case['request_outputs'] is not None:
        lines.append(f'{pad}request_outputs={_literal(case["request_outputs"], 8, start=24)},')
    lines.append(f'{pad}legacy={case["legacy"]!r},\n    ),')
    return '\n'.join(lines)


def render_module(plan: dict[str, Any]) -> str:
    """Return the source of one generated test module."""
    feature, function = plan['feature'], plan['function']
    body = '\n'.join(_render_case(c) for c in plan['cases'])
    names = {'Case', 'case_id'}
    matchers = (*MATCHER_OPS.values(), 'Unordered', 'DeepEq', 'JsonEq')
    names.update(m for m in matchers if re.search(rf'\b{m}\(', body))
    if re.search(r'\bANY\b', body):
        names.add('ANY')
    if re.search(r'\bEnv\(', body):
        names.add('Env')
    uses_data = bool(plan['data_files'])
    styles = sorted({c['style'] for c in plan['cases']})
    header = [
        f'"""{feature} tests, migrated from tcex-app-testing profiles.',
        '',
        f'Source: tests/{feature}/profiles.d/ (each case keeps its profile in legacy=).',
        '',
        'Generated by tcex:test-migrate. This file belongs to the app: edit it freely.',
    ]
    if styles == ['mocked']:
        header.append(
            'All cases run offline (mocked); none needed a live API or staged ThreatConnect data.'
        )
    if 'live' in styles:
        header += [
            '',
            'LIVE_CASES call real services: they run only with --live (never in CI), with any',
            'credentials taken from the environment or the app .env.',
        ]
    env_names = sorted({n for c in plan['cases'] for n in c.get('env_names', [])})
    if env_names:
        header += ['', 'Variables the live cases read (put them in .env):']
        header += [f'    {name}' for name in env_names]
    header.append('"""')
    out = ['\n'.join(header), '']
    if uses_data:
        out += ['from pathlib import Path', '']
    out += ['import pytest', '', f'from ._tcex import {", ".join(sorted(names))}', '']
    if uses_data:
        folder = snake(feature)
        out += [
            f"DATA = Path(__file__).parent / 'data' / {folder!r}",
            '',
            '',
            'def data(name: str) -> bytes:',
            '    """Return the bytes of a data file for this module."""',
            '    return (DATA / name).read_bytes()',
            '',
            '',
        ]
    if plan.get('job'):
        out += [f'{_MIGRATE_NOTE}{JOB_TODO}.', '', '']
    for style in styles:
        constant = 'CASES' if style == 'mocked' else 'LIVE_CASES'
        cases = [c for c in plan['cases'] if c['style'] == style]
        if plan.get('job'):
            out += [
                f'{constant} = [',
                '\n'.join(_render_case(c) for c in cases),
                ']',
                '',
                '',
                f'@pytest.mark.{style}',
                f"@pytest.mark.parametrize('case', {constant}, ids=case_id)",
                f'def {function}{"_live" if style == "live" else ""}(run_job, case):',
                f'    """Run each {feature} case and check its exit code and exit message."""',
                '    result = run_job(case.inputs)',
                '    assert result.exit_code == case.exit_code, result.explain()',
                '    assert result.exit_message == case.exit_message, result.explain()',
                '',
                '',
            ]
            continue
        out += [
            f'{constant} = [',
            '\n'.join(_render_case(c) for c in cases),
            ']',
            '',
            '',
            f'@pytest.mark.{style}',
            f"@pytest.mark.parametrize('case', {constant}, ids=case_id)",
            f'def {function}{"_live" if style == "live" else ""}(run_playbook, case):',
            (
                f'    """Run each {feature} case and check exit code, exit message, and every '
                'output."""'
            ),
            '    result = run_playbook(',
            '        case.inputs,',
            '        kvstore=case.kvstore,',
            '        extra_outputs=case.extra_outputs,',
            '        request_outputs=case.request_outputs,',
            '    )',
            '    assert result.exit_code == case.exit_code, result.explain()',
            '    assert result.exit_message == case.exit_message, result.explain()',
            '    assert result.outputs == case.outputs, result.explain()',
            '',
            '',
        ]
    return '\n'.join(out).rstrip() + '\n'


# -- phases --------------------------------------------------------------------------------------


def build_plans(app_dir: Path) -> list[dict[str, Any]]:
    """Plan the conversion of every feature folder under tests/."""
    declared = declared_outputs(app_dir)
    plans = [plan_feature(d, declared) for d in legacy_features(app_dir / 'tests')]
    if is_job_app(app_dir):
        for plan in plans:
            plan['job'] = True
            plan['todos'].append(f'{plan["feature"]}: {JOB_TODO}')
            for case in plan['cases']:
                case['job'] = True
    return plans


def phase_preview(app_dir: Path, reporter: Reporter, staging: str, *, apply: bool) -> None:
    """Preview the conversion; with apply, write the staging folder and its manifest."""
    tests_dir = app_dir / 'tests'
    if not legacy_features(tests_dir):
        reporter.error(
            f'No tcex-app-testing profiles found under {tests_dir}/<Feature>/profiles.d.'
        )
        reporter.emit_result({'app_dir': str(app_dir), 'error': 'no legacy profiles'}, exit_code=1)
    plans = build_plans(app_dir)
    top_hooks = [
        name
        for name in ('custom.py', 'validate_custom.py')
        if not _is_trivial_hook_file(tests_dir / name)
    ]
    todos = [f'tests/{name}: custom hook code — port it by hand' for name in top_hooks]
    obsolete, hand_written = top_level_tests(tests_dir)
    todos += [
        f'tests/{name}: hand-written test kept as is — give each test @pytest.mark.mocked or '
        '@pytest.mark.live (the harness requires one) and drop any tcex-app-testing import'
        for name in hand_written
    ]
    todos += [t for p in plans for t in p['todos']]
    if obsolete:
        reporter.info(
            'Removed by --promote (they only test tcex-app-testing itself): '
            + ', '.join(f'tests/{n}' for n in obsolete)
        )

    reporter.rule(f'tcex-app-testing → pytest harness — {app_dir}')
    reporter.table(
        '',
        ['Feature', 'Module', 'Cases', 'Mocked', 'Live', 'TODOs'],
        [
            [
                p['feature'],
                p['module'],
                str(len(p['cases'])),
                str(sum(c['style'] == 'mocked' for c in p['cases'])),
                str(sum(c['style'] == 'live' for c in p['cases'])),
                str(len(p['todos'])),
            ]
            for p in plans
        ],
    )
    for todo in todos:
        reporter.warning(f'TODO: {todo}')
    env_names = sorted({n for p in plans for c in p['cases'] for n in c.get('env_names', [])})
    if env_names:
        reporter.info('Live cases read these variables (they go in the app .env): '
                      + ', '.join(env_names))

    total = sum(len(p['cases']) for p in plans)
    staging_dir = app_dir / staging
    written: list[str] = []
    if apply:
        if staging_dir.exists():
            shutil.rmtree(staging_dir)
        staging_dir.mkdir(parents=True)
        (staging_dir / '__init__.py').write_text('"""App tests."""\n', encoding='utf-8')
        for name in ('_tcex.py', 'conftest.py'):
            shutil.copyfile(TEMPLATE_TESTS / name, staging_dir / name)
        for plan in plans:
            (staging_dir / plan['module']).write_text(render_module(plan), encoding='utf-8')
            written.append(plan['module'])
            for name, data in plan['data_files'].items():
                target = staging_dir / 'data' / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                written.append(f'data/{name}')
        manifest = {
            'staging': staging,
            'cases': [
                {
                    'legacy': c['legacy'],
                    'case_id': c['id'],
                    'module': p['module'],
                    'style': c['style'],
                }
                for p in plans
                for c in p['cases']
            ],
            'todos': todos,
        }
        (staging_dir / MANIFEST).write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
        data_count = sum(len(p['data_files']) for p in plans)
        reporter.success(
            f'Wrote {len(plans)} modules ({total} cases) and {data_count} data files to '
            f'{staging}/. Next: run --parity.'
        )
    else:
        reporter.info(
            f'Preview only: {total} cases in {len(plans)} modules. '
            f'Run with --apply to write {staging}/.'
        )

    baseline = baseline_readiness(app_dir)
    if baseline['credentials_set']:
        reporter.info('Parity baseline: TC credentials are set; --parity can run the old suite.')
    else:
        reporter.warning(
            f'Parity baseline: {", ".join(baseline["credentials_missing"])} not set; --parity '
            'needs them in the app .env or --legacy-junit <py311.xml>'
            + (f' (found: {", ".join(baseline["junit_files"])})' if baseline['junit_files'] else '')
            + '.'
        )

    reporter.emit_result(
        {
            'app_dir': str(app_dir),
            'applied': apply,
            'staging': staging,
            'features': [
                {
                    'feature': p['feature'],
                    'module': p['module'],
                    'cases': len(p['cases']),
                    'mocked': sum(c['style'] == 'mocked' for c in p['cases']),
                    'live': sum(c['style'] == 'live' for c in p['cases']),
                    'todos': p['todos'],
                }
                for p in plans
            ],
            'total_cases': total,
            'env_names': env_names,
            'todos': todos,
            'written': written,
            'baseline': baseline,
        },
        exit_code=0,
    )


def baseline_readiness(app_dir: Path) -> dict[str, Any]:
    """Whether --parity can build a baseline: credential names set (never values), JUnit files.

    This is the only place the agent learns about credentials: it must never inspect .env
    itself, even for key names.
    """
    dotenv = pytest_report.read_dotenv(app_dir / '.env')
    missing = [name for name in TC_CREDENTIALS if not (os.environ.get(name) or dotenv.get(name))]
    junit_files = sorted(
        str(path.relative_to(app_dir))
        for pattern in ('*.xml', '*/*.xml')
        for path in app_dir.glob(pattern)
        if path.name.startswith(('py3', 'junit')) and 'deps' not in path.parts[0]
    )
    return {
        'credentials_set': not missing,
        'credentials_missing': missing,
        'deps_tests': (app_dir / 'deps_tests').is_dir(),
        'junit_files': junit_files,
    }


def _legacy_key(record: dict[str, Any]) -> str | None:
    """tests.Hex.test_profiles.TestProfiles / test_profiles[name] -> 'Hex/name'."""
    parts = record['classname'].split('.')
    if len(parts) >= 3 and parts[0] == 'tests' and record['case_id']:
        return f'{parts[1]}/{record["case_id"]}'
    return None


def _parity_without_baseline(
    app_dir: Path,
    reporter: Reporter,
    manifest: dict[str, Any],
    new: dict[tuple[str, str], dict[str, Any]],
    old_rc: int,
    new_rc: int,
    cache: Path,
) -> None:
    """Report a parity run whose old suite produced no results (it could not run)."""
    failing = []
    for entry in manifest['cases']:
        after = new.get((entry['module'], entry['case_id']))
        outcome = after['outcome'] if after else 'missing'
        if outcome != pytest_report.PASSED:
            failing.append(
                {
                    'legacy': entry['legacy'],
                    'case_id': entry['case_id'],
                    'new': outcome,
                    'message': (after or {}).get('message', ''),
                    'details': (after or {}).get('details', ''),
                }
            )
    passed = len(manifest['cases']) - len(failing)
    reporter.rule('Parity: no baseline')
    if old_rc == _NO_BASELINE:
        reason = 'The old suite was not run'
    else:
        meaning = pytest_report.EXIT_MEANING.get(old_rc, 'unknown')
        reason = f'The old suite produced no results (pytest exit {old_rc}: {meaning})'
    reporter.error(
        f'{reason}, so there is nothing to compare against. Common causes: no ThreatConnect '
        'credentials (tcex-app-testing needs a live token), or an empty or stale deps_tests/. '
        'Log:'
    )
    reporter.line(pytest_report.log_tail(cache / 'legacy.log', 8))
    reporter.info(f'Staged suite on its own: {passed} of {len(manifest["cases"])} cases pass.')
    if failing:
        reporter.table(
            '',
            ['Legacy profile', 'Case id', 'New'],
            [[f['legacy'], f['case_id'], f['new']] for f in failing],
        )
    reporter.emit_result(
        {
            'app_dir': str(app_dir),
            'baseline': 'unavailable',
            'legacy_exit': old_rc,
            'legacy_log_tail': pytest_report.log_tail(cache / 'legacy.log', 15),
            'new_exit': new_rc,
            'total': len(manifest['cases']),
            'new_passed': passed,
            'new_failing': failing,
            'legacy_log': str(cache / 'legacy.log'),
            'new_log': str(cache / 'new.log'),
        },
        exit_code=1,
    )


TC_CREDENTIALS = ('TC_API_PATH', 'TC_API_ACCESS_ID', 'TC_API_SECRET_KEY')
_NO_BASELINE = -1  # legacy "exit code" when the old suite was not run


def _legacy_baseline(
    app_dir: Path, reporter: Reporter, cache: Path, legacy_junit: Path | None
) -> int:
    """Produce cache/legacy.xml from --legacy-junit or a run of the old suite; return its exit."""
    target = cache / 'legacy.xml'
    if legacy_junit is not None:
        reporter.step(f'Baseline: {legacy_junit} (JUnit from an earlier run of the old suite)')
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(legacy_junit, target)
        return 0
    # The script loads the credentials itself and only hands them to the old suite's process;
    # pytest_report masks them in its output. Values are never printed.
    dotenv = pytest_report.read_dotenv(app_dir / '.env')
    from_file = {k: v for k, v in dotenv.items() if k not in os.environ}
    missing = [name for name in TC_CREDENTIALS if not (os.environ.get(name) or dotenv.get(name))]
    if missing:
        # tcex-app-testing fetches a ThreatConnect token before every test, even in suites that
        # never call ThreatConnect, so without real credentials every test errors (slowly).
        target.unlink(missing_ok=True)
        (cache / 'legacy.log').parent.mkdir(parents=True, exist_ok=True)
        (cache / 'legacy.log').write_text(
            f'Old suite not run: {", ".join(missing)} not set (environment or .env). '
            'tcex-app-testing needs a live ThreatConnect token for every test. Put '
            'TC_API_PATH / TC_API_ACCESS_ID / TC_API_SECRET_KEY in the app .env, or pass '
            '--legacy-junit with the JUnit XML of an earlier run (CI keeps one as the '
            'py311.xml artifact).\n',
            encoding='utf-8',
        )
        return _NO_BASELINE
    reporter.step('Running the old suite (tests/) — baseline')
    # The old suite needs exactly the environment it was written for: its conftest imports from
    # deps_tests/ (tcex-app-testing, its pytest plugins, pydantic 1) before it adjusts sys.path,
    # and the app and tcex itself come from deps/. The old settings template set
    # PYTHONPATH=deps:deps_tests; with deps_tests alone the old suite cannot import the app.
    return pytest_report.run_pytest(
        app_dir,
        ['tests', '-q', '-p', 'no:cacheprovider'],
        target,
        cache / 'legacy.log',
        env={'PYTHONPATH': 'deps:deps_tests', **from_file},
    )


def phase_parity(
    app_dir: Path, reporter: Reporter, staging: str, legacy_junit: Path | None = None
) -> None:
    """Compare each legacy profile's old outcome with its staged case's outcome."""
    manifest_file = app_dir / staging / MANIFEST
    if not manifest_file.is_file():
        reporter.error(f'No {staging}/{MANIFEST}; run with --apply first.')
        reporter.emit_result({'app_dir': str(app_dir), 'error': 'no manifest'}, exit_code=1)
    manifest = json.loads(manifest_file.read_text(encoding='utf-8'))
    cache = app_dir / CACHE

    old_rc = _legacy_baseline(app_dir, reporter, cache, legacy_junit)
    reporter.step(f'Running the staged suite ({staging}/)')
    new_rc = pytest_report.run_pytest(
        app_dir, [staging, '-q', '-p', 'no:cacheprovider'], cache / 'new.xml', cache / 'new.log'
    )
    old = {k: r for r in pytest_report.parse_junit(cache / 'legacy.xml') if (k := _legacy_key(r))}
    new = {
        (r['classname'].rsplit('.', 1)[-1] + '.py', r['case_id']): r
        for r in pytest_report.parse_junit(cache / 'new.xml')
    }

    if not old:
        _parity_without_baseline(app_dir, reporter, manifest, new, old_rc, new_rc, cache)

    rows, regressions, fixed, problems = [], [], [], []
    for entry in manifest['cases']:
        before = old.get(entry['legacy'])
        after = new.get((entry['module'], entry['case_id']))
        old_outcome = before['outcome'] if before else 'missing'
        new_outcome = after['outcome'] if after else 'missing'
        record = {
            'legacy': entry['legacy'],
            'case_id': entry['case_id'],
            'old': old_outcome,
            'new': new_outcome,
            'message': (after or {}).get('message', ''),
            'details': (after or {}).get('details', ''),
        }
        if old_outcome == pytest_report.PASSED and new_outcome != pytest_report.PASSED:
            regressions.append(record)
        elif old_outcome != pytest_report.PASSED and new_outcome == pytest_report.PASSED:
            fixed.append(record)
        elif new_outcome != pytest_report.PASSED:
            problems.append(record)
        if old_outcome != new_outcome or new_outcome != pytest_report.PASSED:
            rows.append([entry['legacy'], entry['case_id'], old_outcome, new_outcome])

    reporter.rule('Parity: old outcome → new outcome, per legacy profile')
    if rows:
        reporter.table('', ['Legacy profile', 'Case id', 'Old', 'New'], rows)
    same = len(manifest['cases']) - len(rows)
    reporter.info(f'{same} of {len(manifest["cases"])} profiles pass in both suites.')
    if regressions:
        reporter.error(
            f'{len(regressions)} profile(s) passed before and do not pass now — '
            'fix before --promote.'
        )
    if fixed:
        reporter.warning(
            f'{len(fixed)} profile(s) failed before and pass now — check they test the same thing.'
        )
    if problems:
        reporter.warning(
            f'{len(problems)} profile(s) fail in both suites (or were not run before).'
        )
    if old_rc == 4 or new_rc == 4:
        reporter.error('A suite failed to collect; see the logs in .claude/cache/test-migrate/.')

    reporter.emit_result(
        {
            'app_dir': str(app_dir),
            'baseline': 'available',
            'legacy_exit': old_rc,
            'new_exit': new_rc,
            'total': len(manifest['cases']),
            'same_pass': same,
            'regressions': regressions,
            'fixed': fixed,
            'failing_both': problems,
            'legacy_log': str(cache / 'legacy.log'),
            'new_log': str(cache / 'new.log'),
        },
        exit_code=1 if regressions or new_rc == 4 else 0,
    )


def phase_promote(app_dir: Path, reporter: Reporter, staging: str, *, apply: bool) -> None:
    """Preview replacing the old suite with the staged one; with apply, do it."""
    tests_dir, staging_dir = app_dir / 'tests', app_dir / staging
    if not (staging_dir / MANIFEST).is_file():
        reporter.error(f'No {staging}/{MANIFEST}; run --apply and --parity first.')
        reporter.emit_result({'app_dir': str(app_dir), 'error': 'no manifest'}, exit_code=1)

    remove: list[Path] = [
        tests_dir / name for name in LEGACY_TOP_FILES if (tests_dir / name).exists()
    ]
    for feature_dir in legacy_features(tests_dir):
        remove.append(feature_dir)  # the folder holds only profiles.d/ and the generated hooks
    remove += [tests_dir / name for name in top_level_tests(tests_dir)[0]]  # framework self-tests
    remove += stale_folders(tests_dir)  # folders left with only __pycache__
    deps_tests = app_dir / 'deps_tests'
    if deps_tests.exists():
        remove.append(deps_tests)
    move = [p for p in sorted(staging_dir.iterdir()) if p.name != MANIFEST]
    leftover = (
        sorted(
            p.relative_to(app_dir).as_posix()
            for p in tests_dir.iterdir()
            if p not in remove
            and p.name not in ('__init__.py', '__pycache__')
            and not (staging_dir / p.name).exists()
        )
        if tests_dir.is_dir()
        else []
    )

    reporter.rule(f'Promote {staging}/ → tests/')
    for path in remove:
        reporter.info(f'remove  {path.relative_to(app_dir).as_posix()}')
    for path in move:
        reporter.info(f'move    {staging}/{path.name} → tests/{path.name}')
    for name in leftover:
        reporter.warning(f'keep    {name} (not part of the old framework — review it)')

    if apply:
        for path in remove:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
        tests_dir.mkdir(exist_ok=True)
        for path in move:
            target = tests_dir / path.name
            if target.is_dir():
                shutil.rmtree(target)
            elif target.exists():
                target.unlink()
            shutil.move(str(path), str(target))
        shutil.rmtree(staging_dir)
        reporter.success(
            'Promoted. The new suite is in tests/; the old suite and deps_tests/ are gone.'
        )
    else:
        reporter.info('Preview only. Run --promote --apply to make these changes.')

    reporter.emit_result(
        {
            'app_dir': str(app_dir),
            'applied': apply,
            'remove': [p.relative_to(app_dir).as_posix() for p in remove],
            'move': [p.name for p in move],
            'keep': leftover,
        },
        exit_code=0,
    )


def main() -> None:
    """Parse arguments and run the selected phase."""
    parser = argparse.ArgumentParser(
        description='Migrate a tcex-app-testing suite to the pytest harness.'
    )
    parser.add_argument('--app-dir', type=Path, default=None, help='app root (default: cwd)')
    parser.add_argument(
        '--staging', default=STAGING_DEFAULT, help=f'staging folder (default: {STAGING_DEFAULT})'
    )
    phase = parser.add_mutually_exclusive_group()
    phase.add_argument(
        '--parity', action='store_true', help='compare the old suite with the staged suite'
    )
    phase.add_argument(
        '--promote', action='store_true', help='replace the old suite with the staged one'
    )
    parser.add_argument('--apply', action='store_true', help='make the changes (default: preview)')
    parser.add_argument(
        '--legacy-junit',
        type=Path,
        default=None,
        help=(
            'with --parity: baseline JUnit XML from an earlier run of the old suite '
            '(e.g. the CI py311.xml artifact)'
        ),
    )
    parser.add_argument('--output', choices=OutputMode.choices(), default=OutputMode.AUTO.value)
    parser.add_argument('--json', action='store_true', help='alias for --output json')
    args = parser.parse_args()

    app_dir = (args.app_dir or Path.cwd()).resolve()
    if not (app_dir / 'install.json').is_file():
        sys.stderr.write(f'Error: {app_dir} has no install.json (run from the app root).\n')
        sys.exit(1)
    reporter = Reporter.from_mode(OutputMode.JSON if args.json else OutputMode.parse(args.output))
    if args.parity:
        legacy_junit = args.legacy_junit.resolve() if args.legacy_junit else None
        if legacy_junit is not None and not legacy_junit.is_file():
            sys.stderr.write(f'Error: --legacy-junit {legacy_junit} is not a file.\n')
            sys.exit(1)
        phase_parity(app_dir, reporter, args.staging, legacy_junit)
    elif args.promote:
        phase_promote(app_dir, reporter, args.staging, apply=args.apply)
    else:
        phase_preview(app_dir, reporter, args.staging, apply=args.apply)


if __name__ == '__main__':
    main()
