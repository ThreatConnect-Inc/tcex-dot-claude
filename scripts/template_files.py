"""Shared helper: the app template files the plugin packages (under ``templates/app/``).

A library, not a command (no ``__main__``). Imported by ``skills/up/tcex_init.py``, which creates
a missing file, reports a drifted one with its diff, and changes it only with
``--sync-templates``. .gitignore is merged (the app's own entries stay); the others are
replaced. The files come from ``_app_common`` on the ``v3`` branch of
ThreatConnect-Inc/tcex-app-templates. Standard library only (runs before a .venv exists).
"""

from __future__ import annotations

import difflib
import shutil
from pathlib import Path
from typing import NamedTuple

TEMPLATES_DIR = Path(__file__).resolve().parents[1] / 'templates' / 'app'
#: the app's file -> the plugin's copy (stored without the dot, so it is inert in this repo)
FILES = {'.gitignore': 'gitignore', '.pre-commit-config.yaml': 'pre-commit-config.yaml'}
# packaged only where templates/app/ holds them (an organization's own build of the plugin)
FILES['.gitlab-ci.yml'] = 'gitlab-ci.yml'
#: created when missing and never replaced: apps keep their own variants
CREATE_ONLY = frozenset({'.gitlab-ci.yml'})
CUSTOM_MARKER = 'Custom Exclusion'
#: entries of the older app template that a .gitignore merge drops; ``.claude`` hid the
#: committed settings and scripts, the rest is obsolete
RETIRED = frozenset(
    '.angular .c9 .claude .settings *.vim nbproject permutations.json py311.xml dump.rdb '
    'SERVICE_STARTED py36.xml py37.xml py38.xml'.split()
)
BACKUP_DIR = Path('.claude') / 'cache' / 'templates'

MISSING = 'missing'
CURRENT = 'current'
DRIFT = 'drift'
OWN = 'own'  # a CREATE_ONLY file the app has its own version of


class Template(NamedTuple):
    """One packaged file as the app has it."""

    item: str
    state: str
    diff: str


def _pattern(line: str) -> str:
    """Return the ignore pattern on a .gitignore line ('' for a blank line or comment)."""
    line = line.strip()
    return '' if line.startswith('#') else line.rstrip('/')


def merge_gitignore(current: str, template: str) -> str:
    """Return the template followed by everything of the app's own.

    The app's own entries are what it has under the marker, plus any pattern above it that the
    template does not have. RETIRED entries are dropped.
    """
    lines = current.splitlines()
    marker = next((i for i, line in enumerate(lines) if CUSTOM_MARKER in line), None)
    head = lines if marker is None else lines[:marker]
    tail = [] if marker is None else lines[marker + 1 :]
    if tail and tail[0].startswith('#*'):
        tail = tail[1:]
    managed = {_pattern(line) for line in template.splitlines()} | RETIRED
    custom = [line for line in head if _pattern(line) and _pattern(line) not in managed]
    custom += [line for line in tail if not _pattern(line) or _pattern(line) not in managed]
    body = '\n'.join(custom).strip('\n')
    return template.rstrip('\n') + '\n' + (f'{body}\n' if body else '')


def wanted(app_dir: Path, item: str) -> str:
    """Return what the app's copy of ``item`` should hold."""
    template = (TEMPLATES_DIR / FILES[item]).read_text(encoding='utf-8')
    target = app_dir / item
    if item == '.gitignore' and target.is_file():
        return merge_gitignore(target.read_text(encoding='utf-8', errors='replace'), template)
    return template


def report(app_dir: Path) -> list[Template]:
    """Compare each packaged file with the app's copy. Writes nothing."""
    result = []
    for item, name in FILES.items():
        if not (TEMPLATES_DIR / name).is_file():
            continue
        target = app_dir / item
        if not target.is_file():
            result.append(Template(item, MISSING, ''))
            continue
        current = target.read_text(encoding='utf-8', errors='replace').splitlines(keepends=True)
        new = wanted(app_dir, item).splitlines(keepends=True)
        diff = ''.join(difflib.unified_diff(current, new, item, f'plugin/{name}'))
        different = OWN if item in CREATE_ONLY else DRIFT
        result.append(Template(item, different if diff else CURRENT, diff))
    return result


def write(app_dir: Path, item: str) -> str | None:
    """Write the plugin's file into the app. Return the backup's path when one was replaced."""
    target = app_dir / item
    content = wanted(app_dir, item)
    backup = None
    if target.is_file():
        backup = BACKUP_DIR / f'{FILES[item]}.bak'
        (app_dir / backup).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(target, app_dir / backup)
    target.write_text(content, encoding='utf-8')
    return backup.as_posix() if backup else None


def scaffold(
    app_dir: Path, *, sync: list[str] | None = None
) -> tuple[list[Template], list[dict[str, str]]]:
    """Create missing files, and update the drifted ones named by ``sync`` ([] means all).

    Return what was found before writing, and one result row per file.
    """
    found = report(app_dir)
    rows = []
    for template in found:
        if template.state == MISSING:
            write(app_dir, template.item)
            status, detail = 'created', 'copied from the plugin template'
        elif template.state == CURRENT:
            status, detail = 'exists', 'matches the plugin template'
        elif template.state == OWN:
            status, detail = 'exists', "the app's own version differs; left as-is"
        elif sync is not None and (not sync or template.item in sync):
            backup = write(app_dir, template.item)
            status, detail = 'updated', f'previous file saved as {backup}'
        else:
            status, detail = 'drift', 'differs from the plugin template; not changed'
        rows.append({'item': template.item, 'status': status, 'detail': detail})
    return found, rows
