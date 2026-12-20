"""Detect-and-merge logic for an app's ``.claude/settings.json``.

IMPORTANT — DO NOT DELETE. This module is imported at runtime by
``skills/project-init/tcex_init.py`` and ``skills/env-check/tcex_status.py`` (each adds this
directory to ``sys.path`` and imports ``settings_merge``). It is a library, not a command, so it
has no ``__main__`` block and will look "unused" to a casual search. See ``scripts/README.md``.

Ownership model: the plugin owns ``<app>/.claude/settings.json``; developers put their own
settings in ``.claude/settings.local.json``, which Claude Code layers on top. A developer may
still have edited ``settings.json``, so a template change is **merged** in, never copied over.

The merge is three-way:

* **base** — the template the plugin last applied, recorded in
  ``<app>/.claude/tcex-settings-base.json`` (the baseline);
* **project** — the app's current ``.claude/settings.json``;
* **template** — the plugin's current ``templates/settings.json``.

Rules (recursive over objects):

* Objects merge key by key.
* Arrays of scalars are sets with order preserved: the project's entries, minus entries that
  are in base but no longer in template, plus template entries not already present (appended
  in template order). An entry only the project has is always kept.
* Any other value (scalars, arrays holding objects or arrays, mismatched types) is opaque:
  equal to the template — nothing; equal to base — take the template value (``update``);
  different from both — ``conflict``, where the template value wins and the change is reported.
* A key in base that the template dropped is removed when the project still equals base, and
  otherwise kept and reported (``kept``).
* A key or entry only the project has is kept and never reported.
* A key or entry that base and template both have but the project lacks is restored (``add``,
  with a note), because the plugin owns the file.

Without a baseline (``base`` is ``None``) the merge is two-way against an empty base: additive
only. Nothing is ever removed, and every differing opaque value is a conflict.

Design constraints: **standard library only** (the consumers run under a bare ``python3`` before
a ``.venv`` exists), and **read-only** — nothing here writes a file. The caller does the writes,
inside the app's ``.claude/`` directory only.
"""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

ADD = 'add'
UPDATE = 'update'
REMOVE = 'remove'
CONFLICT = 'conflict'
KEPT = 'kept'

# Display order: what overrides a developer's value first, informational entries last.
KIND_ORDER = (CONFLICT, UPDATE, ADD, REMOVE, KEPT)

BASELINE_PRESENT = 'present'
BASELINE_MISSING = 'missing'
BASELINE_INVALID = 'invalid'

SETTINGS_NAME = 'settings.json'
BASELINE_NAME = 'tcex-settings-base.json'
BACKUP_NAME = 'settings.json.bak'

# Testing aid: a path to use in place of the plugin's templates/settings.json.
TEMPLATE_ENV = 'TCEX_SETTINGS_TEMPLATE'

NOTE_RESTORED = 'restored: the project removed it, but the plugin still manages it'
NOTE_KEPT = 'developer-modified, no longer managed by the plugin'
NOTE_CONFLICT = 'overrides a value changed in this project'

_MISSING: Any = object()


# ---------------------------------------------------------------------------
# Pure merge
# ---------------------------------------------------------------------------


def _fingerprint(value: Any) -> str:
    """Return a canonical form for equality: type-strict (1 != true) and key-order blind."""
    return json.dumps(value, sort_keys=True)


def _same(left: Any, right: Any) -> bool:
    return _fingerprint(left) == _fingerprint(right)


def _is_scalar_list(value: Any) -> bool:
    return isinstance(value, list) and not any(isinstance(item, (dict, list)) for item in value)


def _join(path: str, key: str) -> str:
    """Append ``key`` to a dotted location, quoting keys that would be ambiguous."""
    if not key or any(char in key for char in '.[] "'):
        part = f'[{json.dumps(key)}]'
        return f'{path}{part}' if path else part
    return f'{path}.{key}' if path else key


def _change(path: str, kind: str, old: Any, new: Any, note: str = '') -> dict[str, Any]:
    """Build one change record. ``old`` is the project's value, ``new`` the merged value."""
    return {'path': path, 'kind': kind, 'old': old, 'new': new, 'note': note}


def _merge_list(
    base: list[Any], project: list[Any], template: list[Any], path: str, changes: list[dict]
) -> list[Any]:
    """Merge two arrays of scalars as ordered sets."""
    base_keys = {_fingerprint(item) for item in base}
    template_keys = {_fingerprint(item) for item in template}
    location = f'{path}[]'
    merged: list[Any] = []
    seen: set[str] = set()
    for item in project:
        key = _fingerprint(item)
        if key in base_keys and key not in template_keys:
            changes.append(_change(location, REMOVE, item, None))
            continue
        merged.append(item)
        seen.add(key)
    for item in template:
        key = _fingerprint(item)
        if key in seen:
            continue
        seen.add(key)
        merged.append(item)
        note = NOTE_RESTORED if key in base_keys else ''
        changes.append(_change(location, ADD, None, item, note))
    return merged


def _merge_object(
    base: dict[str, Any],
    project: dict[str, Any],
    template: dict[str, Any],
    path: str,
    changes: list[dict],
) -> dict[str, Any]:
    """Merge one object level; key order is the project's, with new keys appended."""
    merged: dict[str, Any] = dict(project)
    for key, template_value in template.items():
        location = _join(path, key)
        base_value = base.get(key, _MISSING)
        if key not in project:
            merged[key] = copy.deepcopy(template_value)
            note = NOTE_RESTORED if base_value is not _MISSING else ''
            changes.append(_change(location, ADD, None, template_value, note))
            continue
        project_value = project[key]
        if isinstance(project_value, dict) and isinstance(template_value, dict):
            sub_base = base_value if isinstance(base_value, dict) else {}
            merged[key] = _merge_object(sub_base, project_value, template_value, location, changes)
        elif _is_scalar_list(project_value) and _is_scalar_list(template_value):
            sub_base = base_value if _is_scalar_list(base_value) else []
            merged[key] = _merge_list(sub_base, project_value, template_value, location, changes)
        elif _same(project_value, template_value):
            continue
        elif base_value is not _MISSING and _same(project_value, base_value):
            merged[key] = copy.deepcopy(template_value)
            changes.append(_change(location, UPDATE, project_value, template_value))
        else:
            merged[key] = copy.deepcopy(template_value)
            changes.append(
                _change(location, CONFLICT, project_value, template_value, NOTE_CONFLICT)
            )

    for key, base_value in base.items():
        if key in template or key not in project:
            continue
        location = _join(path, key)
        if _same(project[key], base_value):
            del merged[key]
            changes.append(_change(location, REMOVE, base_value, None))
        else:
            changes.append(_change(location, KEPT, project[key], project[key], NOTE_KEPT))
    return merged


def merge_settings(
    base: dict[str, Any] | None, project: dict[str, Any], template: dict[str, Any]
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Merge ``template`` into ``project`` and return ``(merged, changes)``.

    ``base`` is the template last applied to the project, or ``None`` when there is no usable
    baseline (two-way, additive only). The inputs are not modified. Each change is a dict with
    ``path`` (a dotted location; ``[]`` marks an array entry), ``kind`` (``add``, ``update``,
    ``remove``, ``conflict`` or ``kept``), ``old`` (the project's value), ``new`` (the merged
    value) and ``note``. A ``kept`` change does not alter the project.
    """
    changes: list[dict[str, Any]] = []
    merged = _merge_object(base or {}, copy.deepcopy(project), template, '', changes)
    return merged, changes


def has_drift(changes: list[dict[str, Any]]) -> bool:
    """Return True when applying the merge would change the project's settings."""
    return any(change['kind'] != KEPT for change in changes)


def count_kinds(changes: list[dict[str, Any]]) -> dict[str, int]:
    """Count the changes per kind (only kinds that occur), in display order."""
    counts = {kind: sum(1 for change in changes if change['kind'] == kind) for kind in KIND_ORDER}
    return {kind: count for kind, count in counts.items() if count}


def summarize(changes: list[dict[str, Any]]) -> str:
    """Return a one-line count such as ``1 conflict, 2 add, 1 remove``."""
    return ', '.join(f'{count} {kind}' for kind, count in count_kinds(changes).items())


def sort_changes(changes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Order changes for display: conflicts first, then update, add, remove, kept."""
    return sorted(changes, key=lambda change: KIND_ORDER.index(change['kind']))


def format_value(value: Any, limit: int = 60) -> str:
    """Render a change value compactly for a table cell (``-`` for none)."""
    if value is None:
        return '-'
    text = json.dumps(value, ensure_ascii=False)
    return text if len(text) <= limit else text[: limit - 1] + '…'


def dump(data: dict[str, Any]) -> str:
    """Serialize settings the way the scaffolder writes them: 2 spaces, trailing newline."""
    return json.dumps(data, indent=2, ensure_ascii=False) + '\n'


# ---------------------------------------------------------------------------
# Read-only inspection of one app
# ---------------------------------------------------------------------------


def template_path(plugin_root: Path) -> Path:
    """Return the settings template: ``$TCEX_SETTINGS_TEMPLATE`` if set, else the plugin's."""
    override = os.environ.get(TEMPLATE_ENV)
    if override:
        return Path(override).expanduser()
    return plugin_root / 'templates' / SETTINGS_NAME


def load_object(path: Path) -> tuple[dict[str, Any] | None, str | None]:
    """Read a JSON object from ``path``. Returns ``(data, problem)``; one of them is None."""
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as ex:
        return None, f'could not be read as JSON ({ex})'
    if not isinstance(data, dict):
        return None, 'is not a JSON object'
    return data, None


def evaluate(claude_dir: Path, template_file: Path) -> dict[str, Any]:
    """Compare an app's settings with the template. Reads only; never writes.

    Returns a dict with:

    * ``template`` / ``template_problem`` — the parsed template, or why it is unusable;
    * ``present`` — whether ``settings.json`` exists;
    * ``project`` / ``project_problem`` — the parsed settings, or why they are unusable;
    * ``baseline`` — ``present``, ``missing`` or ``invalid`` — and ``base`` (dict or None);
    * ``baseline_current`` — True when the baseline equals the template;
    * ``merged``, ``changes``, ``drift`` — the merge preview (``merged`` is None when either
      the settings or the template is unusable, in which case there are no changes).
    """
    state: dict[str, Any] = {
        'template': None,
        'template_problem': None,
        'present': False,
        'project': None,
        'project_problem': None,
        'baseline': BASELINE_MISSING,
        'base': None,
        'baseline_current': False,
        'merged': None,
        'changes': [],
        'drift': False,
    }
    if template_file.is_file():
        state['template'], state['template_problem'] = load_object(template_file)
    else:
        state['template_problem'] = f'was not found ({template_file})'

    baseline_file = claude_dir / BASELINE_NAME
    if baseline_file.is_file():
        base, problem = load_object(baseline_file)
        state['baseline'] = BASELINE_INVALID if problem else BASELINE_PRESENT
        state['base'] = base

    template = state['template']
    if template is not None and state['base'] is not None:
        state['baseline_current'] = _same(state['base'], template)

    settings_file = claude_dir / SETTINGS_NAME
    if not settings_file.is_file():
        return state
    state['present'] = True
    state['project'], state['project_problem'] = load_object(settings_file)

    if template is not None and state['project'] is not None:
        merged, changes = merge_settings(state['base'], state['project'], template)
        state['merged'] = merged
        state['changes'] = changes
        state['drift'] = has_drift(changes)
    return state
