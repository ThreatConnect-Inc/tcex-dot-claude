#!/usr/bin/env python3
"""Mechanical phase of a TcEx 4 -> TcEx 5 migration (Pydantic 1 -> 2).

TcEx 5 is TcEx 4 on Pydantic 2: the app-facing tcex API is unchanged, but the app's own input
models (``app_inputs.py`` and any other module that uses pydantic) must move to the Pydantic 2
API. tcex-cli 2's ``tcex migrate`` does not do that (its rules are TcEx 2/3 -> 4 only), so this
script does the deterministic part and reports the rest.

Phases (run from the app root with the app's interpreter):

    .venv/bin/python <plugin root>/skills/migrate-to-v5/tcex_migrate_v5.py           # preview
    .venv/bin/python <plugin root>/skills/migrate-to-v5/tcex_migrate_v5.py --apply   # write
    .venv/bin/python <plugin root>/skills/migrate-to-v5/tcex_migrate_v5.py --deps    # tcex deps
    .venv/bin/python <plugin root>/skills/migrate-to-v5/tcex_migrate_v5.py --verify  # deps/

Preview / --apply:
    requirements.txt    tcex pin -> ``tcex>=5.0.0,<5.1.0``; a pydantic 1 pin is removed (tcex 5
                        brings pydantic 2)
    requirements.lock   removed (``tcex deps`` prefers a lock; a TcEx 4 lock would vendor tcex 4)
    tests/requirements.txt, tests/requirements.lock, deps_tests/
                        removed: the old test framework's deps (tcex-app-testing needs
                        pydantic<2, so ``tcex deps`` fails building deps_tests/ for TcEx 5)
    app_spec.yml        ``sdkVersion: 5.0.0``
    *.py (app code)     ``validator(...)`` -> ``field_validator(...)`` (drop ``allow_reuse``,
                        ``pre=True`` -> ``mode='before'``), its import, ``X | None`` /
                        ``Optional[X]`` model fields without a default -> ``= None`` (Pydantic 1
                        made them optional; Pydantic 2 makes them required), ``Extra.<x>`` ->
                        ``'<x>'``
    flags               every Pydantic 1 construct it does not rewrite (root_validator, class
                        Config, .dict()/.json()/.parse_obj(), regex=, min_items=, validators
                        that take ``values``, ...) with file:line, for the manual phase

--apply refuses while the app's tests are not on the plugin harness (``tests/_tcex.py``, no
tcex-app-testing profiles): the migrated suite is the gate that proves the upgrade
(--skip-test-gate overrides, with a warning).

--deps runs ``.venv/bin/tcex deps`` with PYTHONPATH removed: the app settings put ``deps/`` on
PYTHONPATH, and until the rebuild ``deps/`` holds TcEx 4's pydantic 1, which tcex-cli 2 (pydantic
2) would import instead of its own and crash. The console output goes to
``.claude/cache/migrate-to-v5/deps.log``.

--verify imports tcex, pydantic, ``app_inputs`` and ``app`` with ``deps/`` first on sys.path
(as production does) and reports the versions and any import error.

Standard library only. Imports the shared reporter from ``scripts/skill_io.py`` (do not delete).
"""

from __future__ import annotations

import argparse
import ast
import importlib.metadata
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from skill_io import OutputMode, Reporter  # noqa: E402

TARGET_TCEX_PIN = 'tcex>=5.0.0,<5.1.0'
TARGET_SDK_VERSION = '5.0.0'
TARGET_CLI_PIN = 'tcex-cli>=2.0.0,<3.0.0'
# The old test framework's dependency files: `tcex deps` builds deps_tests/ from
# tests/requirements.txt, and tcex-app-testing 1.0 requires pydantic<2, so with TcEx 5 that
# build fails. The plugin harness needs none of them.
OLD_TEST_DEPS = ('tests/requirements.txt', 'tests/requirements.lock', 'deps_tests')
TCEX_LINE_RE = re.compile(r'^\s*tcex(?![\w-])', re.IGNORECASE)
PYDANTIC_V1_PIN_RE = re.compile(
    r'^\s*pydantic(?![\w-])\s*(?:[=~<>!]=?\s*1\b|.*<\s*2(?:\.0)*\b)', re.IGNORECASE
)
SDK_VERSION_RE = re.compile(r'^(?P<lead>sdkVersion:\s*)(?P<value>[\'"]?[^\s#\'"]+[\'"]?)', re.M)

SKIP_DIRS = frozenset(
    {'deps', 'deps_tests', 'tests', 'tests_migrated', 'target', 'build', 'dist', '__pycache__'}
)
VALIDATOR_KEEP = frozenset({'check_fields'})
VALIDATOR_DROP = frozenset({'allow_reuse'})
# Pydantic 1 model methods renamed in 2; flagged (a call on a non-model, e.g. requests'
# response.json(), is a false positive the reviewer dismisses).
V1_METHODS = {
    'dict': 'model_dump()',
    'json': 'model_dump_json()',
    'parse_obj': 'model_validate()',
    'parse_raw': 'model_validate_json()',
    'schema': 'model_json_schema()',
    'schema_json': 'model_json_schema()',
    'construct': 'model_construct()',
    'update_forward_refs': 'model_rebuild()',
}
V1_NAMES = {
    'root_validator': 'model_validator (mode="before"/"after"; signature changes)',
    'conlist': 'conlist(min_length=/max_length=) or list[...] with Field(min_length=)',
    'constr': 'constr(pattern=) or Annotated[str, StringConstraints(...)]',
    '__get_validators__': '__get_pydantic_core_schema__',
    '__fields__': 'model_fields',
}
V1_KEYWORDS = {
    'regex': 'pattern=',
    'min_items': 'min_length=',
    'max_items': 'max_length=',
    'const': 'Literal[...]',
    'each_item': 'validate the items in the validator body',
    'always': 'Field(validate_default=True)',
}


# -- source edits --------------------------------------------------------------------------------


@dataclass
class FileResult:
    """Planned edits and flags for one Python file."""

    path: str
    edits: list[tuple[int, int, str]] = field(default_factory=list)  # byte offsets
    changes: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)


def _offsets(source: bytes) -> list[int]:
    starts = [0]
    for index, byte in enumerate(source):
        if byte == 0x0A:
            starts.append(index + 1)
    return starts


class _Planner(ast.NodeVisitor):
    def __init__(self, rel: str, source: bytes) -> None:
        self.rel = rel
        self.source = source
        self.lines = _offsets(source)
        self.result = FileResult(rel)
        self.pydantic_names: dict[str, str] = {}  # local name -> pydantic name
        self.rewritten_validators = 0
        self.kept_validators = 0
        self.extra_rewrites = 0
        self.extra_loads = 0

    # helpers
    def _pos(self, lineno: int, col: int) -> int:
        return self.lines[lineno - 1] + col

    def _span(self, node: Any) -> tuple[int, int]:
        return (
            self._pos(node.lineno, node.col_offset),
            self._pos(node.end_lineno, node.end_col_offset),
        )

    def _text(self, node: Any) -> str:
        start, end = self._span(node)
        return self.source[start:end].decode('utf-8')

    def _flag(self, node: Any, message: str) -> None:
        self.result.flags.append(f'{self.rel}:{node.lineno}: {message}')

    def _change(self, node: Any, message: str) -> None:
        self.result.changes.append(f'{self.rel}:{node.lineno}: {message}')

    # imports (collected first, by plan())
    def collect_imports(self, tree: ast.Module) -> None:
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == 'pydantic':
                for alias in node.names:
                    self.pydantic_names[alias.asname or alias.name] = alias.name

    def _is_pydantic(self, func: ast.expr, name: str) -> bool:
        if isinstance(func, ast.Name):
            return self.pydantic_names.get(func.id) == name
        return (
            isinstance(func, ast.Attribute)
            and func.attr == name
            and isinstance(func.value, ast.Name)
            and func.value.id == 'pydantic'
        )

    # visitors
    def visit_Call(self, node: ast.Call) -> None:  # noqa: N802
        if self._is_pydantic(node.func, 'validator'):
            self._validator_call(node)
        elif isinstance(node.func, ast.Attribute) and node.func.attr in V1_METHODS:
            self._flag(
                node,
                f'.{node.func.attr}() — on a pydantic model use {V1_METHODS[node.func.attr]} '
                '(ignore if not a model)',
            )
        pydantic_call = isinstance(node.func, ast.Name) and node.func.id in self.pydantic_names
        for keyword in node.keywords:
            if (
                pydantic_call
                and keyword.arg in V1_KEYWORDS
                and not self._is_pydantic(node.func, 'validator')
            ):
                self._flag(
                    keyword.value, f'{keyword.arg}= — Pydantic 2: {V1_KEYWORDS[keyword.arg]}'
                )
        name = node.func.id if isinstance(node.func, ast.Name) else None
        if name and self.pydantic_names.get(name) in V1_NAMES:
            self._flag(node, f'{name}() — Pydantic 2: {V1_NAMES[self.pydantic_names[name]]}')
        self.generic_visit(node)

    def _validator_call(self, node: ast.Call) -> None:
        unknown = [
            k.arg
            for k in node.keywords
            if k.arg not in VALIDATOR_KEEP | VALIDATOR_DROP and k.arg != 'pre'
        ]
        if unknown or any(k.arg is None for k in node.keywords):
            self.kept_validators += 1
            self._flag(
                node,
                f'validator(...) with {", ".join(str(u) for u in unknown)} — not rewritten; '
                'port by hand to field_validator '
                + '; '.join(V1_KEYWORDS[u] for u in unknown if u in V1_KEYWORDS),
            )
            return
        parts = [self._text(arg) for arg in node.args]
        for keyword in node.keywords:
            if keyword.arg in VALIDATOR_KEEP:
                parts.append(self._text(keyword))
            elif keyword.arg == 'pre':
                value = keyword.value
                if isinstance(value, ast.Constant) and value.value is True:
                    parts.append("mode='before'")
                elif not (isinstance(value, ast.Constant) and value.value is False):
                    self.kept_validators += 1
                    self._flag(node, 'validator(pre=<expression>) — not rewritten; port by hand')
                    return
        start = self._pos(node.lineno, node.col_offset)
        call_end = self._span(node)[1]
        # keep the original layout: one line if it was one line, else one argument per line
        original = self.source[start:call_end].decode('utf-8')
        if '\n' in original:
            indent = ' ' * (node.col_offset + 4)
            closing = ' ' * node.col_offset
            body = ''.join(f'\n{indent}{part},' for part in parts)
            replacement = f'field_validator({body}\n{closing})'
        else:
            replacement = f'field_validator({", ".join(parts)})'
        self.result.edits.append((start, call_end, replacement))
        self.rewritten_validators += 1
        self._change(node, f'{original.splitlines()[0]}… -> {replacement.splitlines()[0]}…')

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:  # noqa: N802
        decorated = any(
            isinstance(d, ast.Call) and self._is_pydantic(d.func, 'validator')
            for d in node.decorator_list
        )
        if decorated:
            params = {a.arg for a in node.args.args + node.args.kwonlyargs}
            for legacy in ('values', 'field', 'config'):
                if legacy in params:
                    self._flag(
                        node,
                        f'validator {node.name}({legacy}) — Pydantic 2 passes '
                        'info: ValidationInfo (info.data, info.field_name); rewrite the signature',
                    )
        if node.name in V1_NAMES:
            self._flag(node, f'{node.name} — Pydantic 2: {V1_NAMES[node.name]}')
        self.generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:  # noqa: N802
        if node.name == 'Config':
            self._flag(node, 'class Config — Pydantic 2: model_config = ConfigDict(...)')
        if node.bases and self.pydantic_names:
            for stmt in node.body:
                if isinstance(stmt, ast.AnnAssign) and stmt.value is None and stmt.simple:
                    if _is_optional(stmt.annotation):
                        end = self._span(stmt.annotation)[1]
                        self.result.edits.append((end, end, ' = None'))
                        self._change(
                            stmt,
                            f'{self._text(stmt.target)}: … | None -> default None '
                            '(Pydantic 2 makes it required otherwise)',
                        )
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute) -> None:  # noqa: N802
        if isinstance(node.value, ast.Name) and self.pydantic_names.get(node.value.id) == 'Extra':
            if node.attr in ('allow', 'ignore', 'forbid'):
                start, end = self._span(node)
                self.result.edits.append((start, end, f"'{node.attr}'"))
                self.extra_rewrites += 1
                self._change(node, f'Extra.{node.attr} -> {node.attr!r}')
        self.generic_visit(node)

    def visit_Name(self, node: ast.Name) -> None:  # noqa: N802
        if self.pydantic_names.get(node.id) == 'Extra' and isinstance(node.ctx, ast.Load):
            self.extra_loads += 1

    # the pydantic import, once the uses are known
    def rewrite_import(self, tree: ast.Module) -> None:
        extra_unused = self.extra_rewrites and self.extra_loads == self.extra_rewrites
        for node in ast.walk(tree):
            if not (isinstance(node, ast.ImportFrom) and node.module == 'pydantic'):
                continue
            names = []
            changed = False
            for alias in node.names:
                text = alias.name + (f' as {alias.asname}' if alias.asname else '')
                if alias.name == 'validator' and self.rewritten_validators:
                    changed = True
                    if self.kept_validators:
                        names.append(text)  # still used by the calls left for the manual phase
                    if 'field_validator' not in self.pydantic_names.values():
                        names.append('field_validator')
                    continue
                if alias.name == 'Extra' and extra_unused:
                    changed = True
                    continue
                names.append(text)
            if not changed:
                continue
            names = list(dict.fromkeys(names))
            start, end = self._span(node)
            if not names:
                replacement = ''
            elif '\n' in self._text(node):
                body = ''.join(f'\n    {name},' for name in sorted(names, key=str.lower))
                replacement = f'from pydantic import ({body}\n)'
            else:
                replacement = 'from pydantic import ' + ', '.join(sorted(names, key=str.lower))
            self.result.edits.append((start, end, replacement))
            self._change(node, f'pydantic import -> {replacement or "(removed)"}')


def _is_optional(annotation: ast.expr) -> bool:
    if isinstance(annotation, ast.BinOp) and isinstance(annotation.op, ast.BitOr):
        return (
            _is_none(annotation.right) or _is_none(annotation.left) or _is_optional(annotation.left)
        )
    if isinstance(annotation, ast.Subscript):
        base = annotation.value
        name = base.id if isinstance(base, ast.Name) else getattr(base, 'attr', '')
        if name == 'Optional':
            return True
        if name == 'Union':
            elements = (
                annotation.slice.elts
                if isinstance(annotation.slice, ast.Tuple)
                else [annotation.slice]
            )
            return any(_is_none(e) for e in elements)
    return False


def _is_none(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and node.value is None


def plan_python(app_dir: Path, path: Path) -> FileResult | None:
    """Plan the Pydantic 1 -> 2 edits for one file; None when it does not use pydantic."""
    source = path.read_bytes()
    if b'pydantic' not in source:
        return None
    rel = str(path.relative_to(app_dir))
    try:
        tree = ast.parse(source, filename=rel)
    except SyntaxError as ex:
        result = FileResult(rel)
        result.flags.append(f'{rel}:{ex.lineno}: syntax error — not analyzed ({ex.msg})')
        return result
    planner = _Planner(rel, source)
    planner.collect_imports(tree)
    if not planner.pydantic_names and b'import pydantic' not in source:
        return None
    planner.visit(tree)
    planner.rewrite_import(tree)
    return planner.result


def apply_edits(source: bytes, edits: list[tuple[int, int, str]]) -> bytes:
    """Apply byte-offset edits (non-overlapping) from the end backwards."""
    for start, end, replacement in sorted(edits, key=lambda e: (e[0], e[1]), reverse=True):
        source = source[:start] + replacement.encode('utf-8') + source[end:]
    return source


def python_files(app_dir: Path) -> list[Path]:
    """App Python files: all but dependencies, tests, local-* scratch, and dot/build folders."""
    files = []
    for path in sorted(app_dir.rglob('*.py')):
        rel = path.relative_to(app_dir).parts
        if rel[0].startswith('local'):  # developer scratch (local-*), never shipped
            continue
        if any(p in SKIP_DIRS or p.startswith(('.', 'lib_')) for p in rel[:-1]):
            continue
        files.append(path)
    return files


# -- config edits --------------------------------------------------------------------------------


def plan_requirements(app_dir: Path) -> tuple[str | None, list[str], list[str]]:
    """Return (new requirements.txt text or None, changes, flags)."""
    req = app_dir / 'requirements.txt'
    if not req.is_file():
        return None, [], ['requirements.txt: missing — add tcex>=5.0.0,<5.1.0']
    lines = req.read_text(encoding='utf-8').splitlines(keepends=True)
    out, changes, flags, found = [], [], [], False
    for line in lines:
        newline = '\n' if line.endswith('\n') else ''
        if TCEX_LINE_RE.match(line):
            found = True
            if line.strip() != TARGET_TCEX_PIN:
                changes.append(f'requirements.txt: {line.strip()} -> {TARGET_TCEX_PIN}')
            out.append(TARGET_TCEX_PIN + newline)
        elif PYDANTIC_V1_PIN_RE.match(line):
            changes.append(f'requirements.txt: remove {line.strip()} (tcex 5 needs pydantic 2)')
        else:
            if re.match(r'^\s*pydantic', line, re.I):
                flags.append(f'requirements.txt: {line.strip()} — check it allows pydantic 2')
            out.append(line)
    if not found:
        changes.append(f'requirements.txt: add {TARGET_TCEX_PIN}')
        if out and not out[-1].endswith('\n'):
            out[-1] += '\n'
        out.append(TARGET_TCEX_PIN + '\n')
    text = ''.join(out)
    return (text if changes else None), changes, flags


def plan_app_spec(app_dir: Path) -> tuple[str | None, list[str], list[str]]:
    """Return (new app_spec.yml text or None, changes, flags)."""
    spec = app_dir / 'app_spec.yml'
    if not spec.is_file():
        return None, [], ['app_spec.yml: missing — migrate to TcEx 4 first (tcex:migrate-to-v4)']
    text = spec.read_text(encoding='utf-8')
    match = SDK_VERSION_RE.search(text)
    if match is None:
        new = text.rstrip('\n') + f'\nsdkVersion: {TARGET_SDK_VERSION}\n'
        return new, [f'app_spec.yml: add sdkVersion: {TARGET_SDK_VERSION}'], []
    current = match.group('value').strip('\'"')
    if current.split('.')[0] == '5':
        return None, [], []
    note = ''
    if current.split('.')[0] != '4':
        evidence = _tcex4_evidence(app_dir)
        if not evidence:
            return None, [], [f'app_spec.yml: sdkVersion {current} — migrate to TcEx 4 first']
        note = f' (app_spec.yml was stale; the app is on TcEx 4 per {evidence})'
    new = SDK_VERSION_RE.sub(lambda m: m.group('lead') + TARGET_SDK_VERSION, text, count=1)
    return new, [f'app_spec.yml: sdkVersion {current} -> {TARGET_SDK_VERSION}{note}'], []


def _tcex4_evidence(app_dir: Path) -> str:
    """Name what shows the app is on TcEx 4 when app_spec.yml's sdkVersion says otherwise."""
    install = app_dir / 'install.json'
    if install.is_file():
        try:
            if str(
                json.loads(install.read_text(encoding='utf-8')).get('sdkVersion', '')
            ).startswith('4.'):
                return 'install.json sdkVersion'
        except json.JSONDecodeError:
            pass
    if any((app_dir / 'deps').glob('tcex-4.*.dist-info')):
        return 'deps/tcex'
    return ''


def test_gate(app_dir: Path) -> dict[str, Any]:
    """Whether the app's tests are on the plugin harness (the gate for --apply)."""
    tests = app_dir / 'tests'
    legacy = sorted({p.parent.parent.name for p in tests.glob('*/profiles.d/*.json')})
    harness = (tests / '_tcex.py').is_file()
    modules = sorted(p.name for p in tests.glob('test_*.py')) if tests.is_dir() else []
    if legacy:
        status, detail = (
            'blocked',
            'tests are still tcex-app-testing profiles (tcex:test-migrate)',
        )
    elif not harness:
        status, detail = 'blocked', 'no tests/_tcex.py: create tests first (tcex:tester)'
    elif not modules:
        status, detail = 'blocked', 'the harness is there but there are no tests/test_*.py modules'
    else:
        status, detail = 'ready', f'{len(modules)} test modules on the plugin harness'
    return {'status': status, 'detail': detail, 'legacy_features': legacy, 'modules': modules}


def cli_version() -> str | None:
    """Version of tcex-cli in the interpreter running this script (the app's .venv)."""
    try:
        return importlib.metadata.version('tcex-cli')
    except importlib.metadata.PackageNotFoundError:
        return None


# -- phases --------------------------------------------------------------------------------------


def phase_plan(app_dir: Path, reporter: Reporter, *, apply: bool, skip_gate: bool) -> None:
    """Preview (default) or apply the mechanical edits."""
    gate = test_gate(app_dir)
    req_text, req_changes, req_flags = plan_requirements(app_dir)
    spec_text, spec_changes, spec_flags = plan_app_spec(app_dir)
    lock = app_dir / 'requirements.lock'
    old_test_deps = [p for p in OLD_TEST_DEPS if (app_dir / p).exists()]
    results = [r for p in python_files(app_dir) if (r := plan_python(app_dir, p))]
    changes = req_changes + (['requirements.lock: remove'] if lock.is_file() else []) + spec_changes
    changes += [
        f'{p}: remove (tcex-app-testing needs pydantic<2; `tcex deps` would fail building '
        'deps_tests/ for TcEx 5)'
        for p in old_test_deps
    ]
    changes += [c for r in results for c in r.changes]
    flags = req_flags + spec_flags + [f for r in results for f in r.flags]
    cli = cli_version()

    reporter.rule(f'TcEx 4 -> 5 (Pydantic 1 -> 2) — {app_dir}')
    (reporter.success if gate['status'] == 'ready' else reporter.warning)(
        f'Test gate: {gate["status"]} — {gate["detail"]}'
    )
    for change in changes:
        reporter.info(f'change: {change}')
    for flag in flags:
        reporter.warning(f'manual: {flag}')
    if cli is None or not cli.startswith('2.'):
        reporter.warning(
            f'tcex-cli in .venv is {cli or "missing"}; TcEx 5 pairs with {TARGET_CLI_PIN} '
            '(install it with the tcex:setup skill)'
        )

    written: list[str] = []
    exit_code = 0
    if apply:
        if gate['status'] != 'ready' and not skip_gate:
            reporter.error('Not applied: the test gate is not ready (see above).')
            exit_code = 1
        else:
            if gate['status'] != 'ready':
                reporter.warning('Applying without the test gate (--skip-test-gate).')
            if req_text is not None:
                (app_dir / 'requirements.txt').write_text(req_text, encoding='utf-8')
                written.append('requirements.txt')
            if lock.is_file():
                lock.unlink()
                written.append('requirements.lock (removed)')
            for rel in old_test_deps:
                target = app_dir / rel
                if target.is_dir():
                    shutil.rmtree(target)
                else:
                    target.unlink()
                written.append(f'{rel} (removed)')
            if spec_text is not None:
                (app_dir / 'app_spec.yml').write_text(spec_text, encoding='utf-8')
                written.append('app_spec.yml')
            for result in results:
                if result.edits:
                    path = app_dir / result.path
                    path.write_bytes(apply_edits(path.read_bytes(), result.edits))
                    written.append(result.path)
            reporter.success(
                f'Wrote {len(written)} files. Next: install {TARGET_CLI_PIN} if needed, '
                'then --deps, then --verify.'
            )
    else:
        reporter.info(f'Preview only: {len(changes)} changes, {len(flags)} manual items.')

    reporter.emit_result(
        {
            'app_dir': str(app_dir),
            'applied': apply and exit_code == 0,
            'test_gate': gate,
            'tcex_cli': {'installed': cli, 'target': TARGET_CLI_PIN},
            'changes': changes,
            'manual': flags,
            'written': written,
        },
        exit_code=exit_code,
    )


def phase_deps(app_dir: Path, reporter: Reporter) -> None:
    """Run `tcex deps` from .venv with PYTHONPATH removed; log to .claude/cache/migrate-to-v5."""
    tcex = app_dir / '.venv' / 'bin' / 'tcex'
    if not tcex.is_file():
        reporter.error('No .venv/bin/tcex — install tcex-cli with the tcex:setup skill.')
        reporter.emit_result(
            {'app_dir': str(app_dir), 'ok': False, 'error': 'no tcex'}, exit_code=1
        )
    log = app_dir / '.claude' / 'cache' / 'migrate-to-v5' / 'deps.log'
    log.parent.mkdir(parents=True, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k != 'PYTHONPATH'}
    reporter.step('tcex deps (PYTHONPATH removed)')
    with log.open('w', encoding='utf-8') as handle:
        completed = subprocess.run(
            [str(tcex), 'deps'],
            cwd=app_dir,
            env=env,
            stdout=handle,
            stderr=subprocess.STDOUT,
            check=False,
        )
    tail = '\n'.join(log.read_text(encoding='utf-8', errors='replace').splitlines()[-15:])
    ok = completed.returncode == 0
    (reporter.success if ok else reporter.error)(f'tcex deps exit {completed.returncode}')
    reporter.line(tail)
    if ok:
        reporter.info('Next: --verify.')
    reporter.emit_result(
        {
            'app_dir': str(app_dir),
            'ok': ok,
            'exit_code': completed.returncode,
            'log': str(log),
            'log_tail': tail,
        },
        exit_code=0 if ok else 1,
    )


VERIFY_CODE = r"""
import importlib, importlib.metadata as md, json, sys, traceback
sys.path[:0] = ['deps', '.']
report = {}
for dist in ('tcex', 'pydantic'):
    try:
        report[dist] = md.version(dist)
    except md.PackageNotFoundError:
        report[dist] = None
errors = {}
for module in ('app_inputs', 'app'):
    try:
        importlib.import_module(module)
    except Exception:
        errors[module] = '\n'.join(traceback.format_exc().strip().splitlines()[-6:])
report['import_errors'] = errors
print(json.dumps(report))
"""


def phase_verify(app_dir: Path, reporter: Reporter) -> None:
    """Import tcex, pydantic, app_inputs and app with deps/ first, as production does."""
    if not (app_dir / 'deps').is_dir():
        reporter.error('No deps/ — run `tcex deps` first.')
        reporter.emit_result(
            {'app_dir': str(app_dir), 'ok': False, 'error': 'no deps'}, exit_code=1
        )
    completed = subprocess.run(  # noqa: S603
        [sys.executable, '-I', '-c', VERIFY_CODE],
        cwd=app_dir,
        capture_output=True,
        text=True,
        check=False,
    )
    try:
        report = json.loads(completed.stdout.strip().splitlines()[-1])
    except (IndexError, json.JSONDecodeError):
        report = {'tcex': None, 'pydantic': None, 'import_errors': {'*': completed.stderr[-2000:]}}
    problems = []
    if not str(report.get('tcex') or '').startswith('5.'):
        problems.append(f'deps/ holds tcex {report.get("tcex")}, not 5.x — re-run `tcex deps`')
    if not str(report.get('pydantic') or '').startswith('2.'):
        problems.append(f'deps/ holds pydantic {report.get("pydantic")}, not 2.x')
    problems += [f'import {m} failed:\n{tb}' for m, tb in report['import_errors'].items()]

    reporter.rule(f'TcEx 5 verify — {app_dir}')
    reporter.info(f'deps/: tcex {report.get("tcex")}, pydantic {report.get("pydantic")}')
    for problem in problems:
        reporter.error(problem)
    if not problems:
        reporter.success('app_inputs and app import under deps/. Next: run the test suite.')
    reporter.emit_result(
        {'app_dir': str(app_dir), 'ok': not problems, **report, 'problems': problems},
        exit_code=0 if not problems else 1,
    )


def main() -> None:
    """Parse arguments and run a phase."""
    parser = argparse.ArgumentParser(description='Mechanical TcEx 4 -> 5 migration.')
    parser.add_argument('--apply', action='store_true', help='write the changes')
    parser.add_argument('--deps', action='store_true', help='run tcex deps without PYTHONPATH')
    parser.add_argument('--verify', action='store_true', help='import-check under deps/')
    parser.add_argument(
        '--skip-test-gate', action='store_true', help='apply although tests are not ready'
    )
    parser.add_argument('--app-dir', type=Path, default=None, help='app root (default: cwd)')
    parser.add_argument('--output', choices=OutputMode.choices(), default=OutputMode.AUTO.value)
    parser.add_argument('--json', action='store_true', help='alias for --output json')
    args = parser.parse_args()

    app_dir = (args.app_dir or Path.cwd()).resolve()
    if not (app_dir / 'install.json').is_file() and not (app_dir / 'app_spec.yml').is_file():
        sys.stderr.write(f'Error: {app_dir} is not a TcEx app root.\n')
        sys.exit(1)
    reporter = Reporter.from_mode(OutputMode.JSON if args.json else OutputMode.parse(args.output))
    if args.deps:
        phase_deps(app_dir, reporter)
    if args.verify:
        phase_verify(app_dir, reporter)
    phase_plan(app_dir, reporter, apply=args.apply, skip_gate=args.skip_test_gate)


if __name__ == '__main__':
    main()
