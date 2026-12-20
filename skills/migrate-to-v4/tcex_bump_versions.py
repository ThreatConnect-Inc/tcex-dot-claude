#!/usr/bin/env python3
"""Step 3 of the TcEx 2/3 -> 4 migration: update versions + release notes in ``app_spec.yml``.

Sets the three migration-prerequisite fields and adds a release-notes entry:

* ``languageVersion: '3.11'``  (TcEx 4 tooling validates this against the running interpreter)
* ``sdkVersion: '4.0.0'``      (``tcex deps`` builds ``deps/`` only when sdkVersion >= 4.0.0;
                                otherwise it builds the legacy ``lib_latest/``)
* ``programVersion``           bumped one PATCH level (a migration ships as a new release)
* ``releaseNotes``             a new entry for the bumped version

``app_spec.yml`` is the human-authored source of truth (NOT a hook-protected generated file),
so editing it here is allowed. To keep the ``git diff`` reviewable at the gate, edits are
**targeted and line-anchored** -- only the changed scalar lines (and an appended releaseNotes
block) are rewritten; every other line stays byte-identical. We deliberately do NOT do a full
YAML round-trip (``ruamel.yaml`` is not installed and a PyYAML round-trip reflows comments and
key order).

``sdkVersion`` is **inserted** (next to ``languageVersion``) when the file has no such line --
a reverse-generated TcEx 2/3 spec frequently lacks it.

Idempotent: re-running detects values already set and only bumps ``programVersion`` when a
releaseNotes entry for the target version does not already exist.

Usage:
    .venv/bin/python <plugin root>/skills/migrate-to-v4/tcex_bump_versions.py [OPTIONS]

This script imports the shared reporter from ``scripts/skill_io.py`` at the plugin root (do not delete it).
"""

from __future__ import annotations

# standard library
import re
import sys
from pathlib import Path
from typing import Annotated

import typer

# Shared helper lives in <plugin root>/scripts — see scripts/README.md (do not delete).
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
from skill_io import OutputMode, Reporter

APP_SPEC = 'app_spec.yml'
TARGET_LANGUAGE_VERSION = '3.11'
TARGET_SDK_VERSION = '4.0.0'

# top-level scalar lines look like:  key: value   (no leading indent)
_LANG_RE = re.compile(r'^(languageVersion:\s*).*$', re.MULTILINE)
_SDK_RE = re.compile(r'^(sdkVersion:\s*).*$', re.MULTILINE)
_PROG_RE = re.compile(
    r"^(programVersion:\s*)['\"]?([0-9]+\.[0-9]+\.[0-9]+)['\"]?\s*$", re.MULTILINE
)


def _patch_bump(version: str) -> str:
    """Return ``version`` with its PATCH component incremented by one."""
    major, minor, patch = version.split('.')
    return f'{major}.{minor}.{int(patch) + 1}'


def _set_scalar(text: str, pattern: re.Pattern[str], value: str) -> tuple[str, bool]:
    """Replace a top-level scalar line if present. Returns ``(text, matched)``."""
    if pattern.search(text):
        return pattern.sub(rf"\g<1>'{value}'", text, count=1), True
    return text, False


def _already_set(text: str, pattern: re.Pattern[str], value: str) -> bool:
    """True when the scalar line exists and already holds the target value (quoted or not)."""
    match = pattern.search(text)
    if not match:
        return False
    current = text[match.start() : match.end()].split(':', 1)[1].strip().strip('\'"')
    return current == value


def _apply_versions(text: str, changes: list[str]) -> str:
    """Set languageVersion and sdkVersion (inserting sdkVersion when absent). Records changes."""
    # languageVersion
    before_lang = text
    text, _ = _set_scalar(text, _LANG_RE, TARGET_LANGUAGE_VERSION)
    if text != before_lang:
        changes.append(f'languageVersion -> {TARGET_LANGUAGE_VERSION}')

    # sdkVersion -- replace if present, else insert right after languageVersion
    before_sdk = text
    text, matched = _set_scalar(text, _SDK_RE, TARGET_SDK_VERSION)
    if matched:
        if text != before_sdk:
            changes.append(f'sdkVersion -> {TARGET_SDK_VERSION}')
        return text

    lang_line = _LANG_RE.search(text)
    insertion = f"sdkVersion: '{TARGET_SDK_VERSION}'"
    if lang_line:
        end = lang_line.end()
        text = text[:end] + '\n' + insertion + text[end:]
    else:
        text = insertion + '\n' + text
    changes.append(f'sdkVersion inserted = {TARGET_SDK_VERSION}')
    return text


def _bump_program_version(
    text: str, changes: list[str], reporter: Reporter
) -> tuple[str, str | None]:
    """Patch-bump programVersion. Returns ``(text, new_version)``; new_version is None if absent."""
    prog = _PROG_RE.search(text)
    if not prog:
        reporter.warning('no programVersion found; cannot patch-bump or add releaseNotes.')
        return text, None
    current = prog.group(2)
    new_version = _patch_bump(current)
    text = _PROG_RE.sub(rf"\g<1>'{new_version}'", text, count=1)
    changes.append(f'programVersion {current} -> {new_version}')
    return text, new_version


# indent of the first sequence item under an existing `releaseNotes:` header
_RN_ITEM_INDENT_RE = re.compile(r'^releaseNotes:[ \t]*\n([ \t]*)-[ \t]', re.MULTILINE)


def _release_note_entry(new_version: str, indent: str) -> str:
    """Render one releaseNotes item at ``indent`` (spec-tool ``notes``-first order)."""
    return (
        f'{indent}- notes:\n'
        f"{indent}  - 'Migrated the App to the TcEx 4 framework.'\n"
        f"{indent}  version: '{new_version}'\n"
    )


def _append_release_notes(text: str, new_version: str, changes: list[str]) -> str:
    """Add a releaseNotes entry for ``new_version`` (under an existing header or appended).

    The new entry is emitted at the **same indentation** as the existing sequence items so it never
    mixes 0-indent and 2-indent items under one ``releaseNotes:`` key -- mixed indentation is
    invalid YAML and made ``tcex spec-tool`` fail ("did not find expected key"). When the header has
    no items yet (or is absent), fall back to spec-tool's canonical 0-indent style.
    """
    if re.search(r'^releaseNotes:[ \t]*$', text, re.MULTILINE):
        item = _RN_ITEM_INDENT_RE.search(text)
        indent = item.group(1) if item is not None else ''
        new_entry = _release_note_entry(new_version, indent)
        # prepend the new entry under the existing releaseNotes: header
        text = re.sub(
            r'^(releaseNotes:[ \t]*\n)',
            lambda m: m.group(1) + new_entry,
            text,
            count=1,
            flags=re.MULTILINE,
        )
    else:
        text = text.rstrip('\n') + '\n' + 'releaseNotes:\n' + _release_note_entry(new_version, '')
    changes.append(f'releaseNotes += {new_version}')
    return text


def bump(app_dir: Path, *, apply: bool, reporter: Reporter) -> tuple[int, list[str]]:
    """Apply the version/release-notes edits to ``app_spec.yml``.

    Args:
        app_dir: Root directory of the app.
        apply: When True, write the changes; when False, preview them (default).
        reporter: Reporter for human/progress output.

    Returns:
        A ``(exit_code, changes)`` pair.
    """
    spec = app_dir / APP_SPEC
    if not spec.is_file():
        reporter.error(f'{APP_SPEC} not found in {app_dir}; run tcex_bootstrap_app_spec.py first.')
        return 2, []

    original = spec.read_text(encoding='utf-8')
    changes: list[str] = []

    # Idempotency signal: the migration version work is "already done" when BOTH prerequisites
    # are already at target. On a legacy app languageVersion is e.g. 3.6, so the first run does
    # the bump; a re-run finds 3.11 + 4.0.0 and must NOT keep bumping programVersion.
    prereqs_already_met = bool(
        _already_set(original, _LANG_RE, TARGET_LANGUAGE_VERSION)
        and _already_set(original, _SDK_RE, TARGET_SDK_VERSION)
    )

    text = _apply_versions(original, changes)

    # programVersion -- patch bump (only when the migration version work has not run yet)
    new_version: str | None = None
    if prereqs_already_met:
        reporter.info(
            'languageVersion/sdkVersion already at target; not re-bumping programVersion.'
        )
    else:
        text, new_version = _bump_program_version(text, changes, reporter)

    # releaseNotes entry for the bumped version (appended)
    if new_version:
        text = _append_release_notes(text, new_version, changes)

    if not changes:
        reporter.info('nothing to change (versions already set).')
        return 0, []

    reporter.step('Planned changes:')
    for change in changes:
        reporter.info(f'  - {change}')

    if not apply:
        reporter.info('preview only - pass --apply to write the changes.')
        return 0, changes

    spec.write_text(text, encoding='utf-8')
    reporter.success(f'written {APP_SPEC}')
    return 0, changes


app = typer.Typer(add_completion=False, help=__doc__)


@app.command()
def main(
    app_dir: Annotated[
        Path | None, typer.Option('--app-dir', help='Root directory of the app (default: cwd).')
    ] = None,
    apply: Annotated[
        bool, typer.Option('--apply', help='Write the changes (default: preview only).')
    ] = False,
    output: Annotated[
        OutputMode,
        typer.Option('--output', case_sensitive=False, help='Output mode for the report.'),
    ] = OutputMode.AUTO,
) -> None:
    """Update versions and release notes in app_spec.yml for the TcEx 4 migration."""
    resolved = (app_dir or Path.cwd()).resolve()
    if not resolved.is_dir():
        typer.echo(f'Error: --app-dir {resolved} is not a directory.', err=True)
        raise typer.Exit(1)

    reporter = Reporter.from_mode(output)
    exit_code, changes = bump(resolved, apply=apply, reporter=reporter)
    payload = {'app_dir': str(resolved), 'changes': changes, 'applied': apply}
    reporter.emit_result(payload, exit_code=exit_code)


if __name__ == '__main__':
    app()
