#!/usr/bin/env python3
r"""Validate ``app_inputs.d/*.json`` fixtures for TcEx local runs.

Two deterministic checks, both grounded in ``app_spec.yml``:

1. **Secret-leak check** — every param flagged ``encrypt: true`` in ``app_spec.yml`` must, when
   present in a fixture, be staged in ``stage.kvstore`` as an environment reference
   (``${env.KEY}``) rather than a literal value. A literal staged value for an encrypted param is
   a credential leak and fails the check. Only the encrypted param's own staged value is examined,
   and only when that value is a string — non-string staged values are never coerced.
2. **Alignment check** — the fixture is valid JSON and every **string** value under ``inputs`` that
   is a ``#App:...`` staging reference has a matching key in ``stage.kvstore``.
   ``tc_playbook_out_variables`` (a list of output variables, intentionally unstaged) and any
   non-string input value (e.g. ``KeyValueArray`` payloads) are excluded.

Two modes:

* **Path mode** (default) — validate one or more fixture files on disk. With no paths it globs
  ``app_inputs.d/*.json``::

      .venv/bin/python .../tcex_check_app_inputs.py app_inputs.d/list_items.json
      .venv/bin/python .../tcex_check_app_inputs.py            # globs app_inputs.d/*.json

* **Content mode** (for the PreToolUse hook) — read candidate JSON from stdin, with ``--path`` for
  context in messages. ``--secrets`` restricts the run to the secret-leak check only::

      cat candidate.json | .venv/bin/python .../tcex_check_app_inputs.py \
          --check-content --secrets --path app_inputs.d/list_items.json

Run with the project interpreter (``.venv/bin/python``). Exit ``0`` when clean, non-zero on any
violation. Violation messages are written to stderr so the calling hook can surface them.

This script imports the shared reporter from ``scripts/skill_io.py`` at the plugin root (do not delete it).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import yaml

# Shared helper lives in <plugin root>/scripts — see scripts/README.md (do not delete).
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from skill_io import OutputMode, Reporter

# A staged value is a safe env reference iff the whole string matches this (dot form only;
# the colon form `${env:key}` does NOT resolve at runtime and is treated as a literal leak).
ENV_REF_RE = re.compile(r'^\$\{env\.[A-Za-z_][A-Za-z0-9_]*\}$')

# A `#App:...` staging reference, e.g. `#App:1234:api_token!String`.
APP_REF_RE = re.compile(r'^#App:')


def _find_app_spec(start: Path) -> Path | None:
    """Return the nearest ``app_spec.yml`` at or above ``start`` (a dir or file), else ``None``."""
    base = start if start.is_dir() else start.parent
    for directory in [base, *base.parents]:
        candidate = directory / 'app_spec.yml'
        if candidate.is_file():
            return candidate
    return None


def _encrypted_param_names(app_spec: Path) -> set[str]:
    """Return the set of param names marked ``encrypt: true`` in ``app_spec.yml``."""
    data = yaml.safe_load(app_spec.read_text(encoding='utf-8')) or {}
    encrypted: set[str] = set()
    for section in data.get('sections') or []:
        for param in section.get('params') or []:
            if param.get('encrypt') is True and param.get('name'):
                encrypted.add(str(param['name']))
    return encrypted


def _kvstore(fixture: dict) -> dict:
    """Return the ``stage.kvstore`` mapping from a fixture (empty mapping if absent)."""
    stage = fixture.get('stage')
    if not isinstance(stage, dict):
        return {}
    kvstore = stage.get('kvstore')
    return kvstore if isinstance(kvstore, dict) else {}


def check_secret_leak(fixture: dict, encrypted: set[str], label: str) -> list[str]:
    """Return violation messages for any ``encrypt:true`` param staged with a literal value."""
    violations: list[str] = []
    inputs = fixture.get('inputs')
    if not isinstance(inputs, dict):
        return violations
    kvstore = _kvstore(fixture)

    for name in sorted(encrypted):
        if name not in inputs:
            continue
        ref = inputs[name]
        # The input value is normally the `#App:...` reference whose staged value we inspect.
        staged = kvstore.get(ref) if isinstance(ref, str) else None
        # Some fixtures may inline the value directly on the input; inspect that too.
        candidate = staged if staged is not None else ref
        if not isinstance(candidate, str):
            # Never coerce a non-string staged value (e.g. a KeyValueArray payload).
            continue
        if not ENV_REF_RE.match(candidate):
            location = f'stage.kvstore[{ref!r}]' if staged is not None else f'inputs[{name!r}]'
            violations.append(
                f'{label}: encrypted param {name!r} is staged with a LITERAL value at '
                f'{location} (got {candidate!r}). Route it to an env reference, e.g. '
                f'"${{env.{name.upper()}}}", and set the key in .env.'
            )
    return violations


def check_alignment(fixture: dict, label: str) -> list[str]:
    """Return violation messages for ``#App:`` string inputs missing from ``stage.kvstore``."""
    violations: list[str] = []
    inputs = fixture.get('inputs')
    if not isinstance(inputs, dict):
        return [f'{label}: missing or malformed "inputs" object.']
    kvstore = _kvstore(fixture)

    for name, value in inputs.items():
        if name == 'tc_playbook_out_variables':
            # A list of OUTPUT variables — intentionally not staged.
            continue
        if not isinstance(value, str):
            # KeyValueArray and other structured payloads are not staging references.
            continue
        if APP_REF_RE.match(value) and value not in kvstore:
            violations.append(
                f'{label}: input {name!r} references {value!r} but it is absent from '
                f'stage.kvstore. Add the staged value or correct the reference.'
            )
    return violations


def _validate_fixture(
    fixture: dict, encrypted: set[str], label: str, *, secrets_only: bool
) -> list[str]:
    """Run the configured checks against one parsed fixture and return all violations."""
    violations = check_secret_leak(fixture, encrypted, label)
    if not secrets_only:
        violations += check_alignment(fixture, label)
    return violations


def _run_content_mode(args: argparse.Namespace, reporter: Reporter) -> int:
    """Validate JSON read from stdin (hook content mode). Returns the process exit code."""
    label = args.path or '<stdin>'
    raw = sys.stdin.read()
    try:
        fixture = json.loads(raw)
    except json.JSONDecodeError as exc:
        reporter.error(f'{label}: invalid JSON ({exc}).')
        return 1
    if not isinstance(fixture, dict):
        reporter.error(f'{label}: top-level JSON must be an object.')
        return 1

    context = Path(args.path) if args.path else Path.cwd()
    app_spec = _find_app_spec(context)
    if app_spec is None:
        reporter.error(f'{label}: could not locate app_spec.yml to read encrypt:true params.')
        return 1
    encrypted = _encrypted_param_names(app_spec)

    violations = _validate_fixture(fixture, encrypted, label, secrets_only=args.secrets)
    for message in violations:
        reporter.error(message)
    return 1 if violations else 0


def _run_path_mode(args: argparse.Namespace, reporter: Reporter) -> int:
    """Validate one or more fixture files on disk. Returns the process exit code."""
    if args.paths:
        paths = [Path(p) for p in args.paths]
    else:
        paths = sorted(Path('app_inputs.d').glob('*.json'))
    if not paths:
        reporter.info('No fixtures to validate (no paths given and app_inputs.d/*.json is empty).')
        return 0

    exit_code = 0
    for path in paths:
        label = str(path)
        if not path.is_file():
            reporter.error(f'{label}: file not found.')
            exit_code = 1
            continue
        try:
            fixture = json.loads(path.read_text(encoding='utf-8'))
        except json.JSONDecodeError as exc:
            reporter.error(f'{label}: invalid JSON ({exc}).')
            exit_code = 1
            continue
        if not isinstance(fixture, dict):
            reporter.error(f'{label}: top-level JSON must be an object.')
            exit_code = 1
            continue

        app_spec = _find_app_spec(path)
        if app_spec is None:
            reporter.error(f'{label}: could not locate app_spec.yml.')
            exit_code = 1
            continue
        encrypted = _encrypted_param_names(app_spec)

        violations = _validate_fixture(fixture, encrypted, label, secrets_only=args.secrets)
        if violations:
            exit_code = 1
            for message in violations:
                reporter.error(message)
        else:
            reporter.success(f'{label}: OK')
    return exit_code


def _parse_args(argv: list[str]) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description='Validate app_inputs.d/*.json fixtures for secret leaks and stage alignment.'
    )
    parser.add_argument(
        'paths',
        nargs='*',
        help='Fixture path(s) to validate. Default: glob app_inputs.d/*.json.',
    )
    parser.add_argument(
        '--check-content',
        action='store_true',
        help='Read candidate JSON from stdin instead of files (for the PreToolUse hook).',
    )
    parser.add_argument(
        '--path',
        default=None,
        help='Context path for --check-content (used in messages and to locate app_spec.yml).',
    )
    parser.add_argument(
        '--secrets',
        action='store_true',
        help='Run only the secret-leak check (skip the input/stage alignment check).',
    )
    parser.add_argument(
        '--output',
        type=OutputMode.parse,
        default=OutputMode.AUTO,
        help=f'Output mode for the report ({", ".join(OutputMode.choices())}).',
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Entry point. Returns the process exit code (0 clean, non-zero on any violation/error)."""
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    # Route progress/violation messages to stderr so a calling hook can surface them cleanly.
    reporter = Reporter.from_mode(args.output, stream=sys.stderr)
    if args.check_content:
        return _run_content_mode(args, reporter)
    return _run_path_mode(args, reporter)


if __name__ == '__main__':
    sys.exit(main())
