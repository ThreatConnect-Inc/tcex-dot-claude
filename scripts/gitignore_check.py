"""Shared helper: the .gitignore entries the tcex plugin's working files need in an app.

A library, not a command (no ``__main__``). Imported by ``skills/up/tcex_init.py`` (report, and
append on ``--sync-gitignore``) and ``skills/release-check/tcex_check_release.py`` (warn).

Plans, caches, local settings, and the settings backup are per-developer working files: plans end
up in Jira tickets and commit messages, so they are never committed. Standard library only
(``tcex_init.py`` runs before a .venv exists); uses ``git`` when it is available.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

#: entries every app's .gitignore needs (directories end with /)
REQUIRED = (
    '.claude/plans/',
    '.claude/cache/',
    '.claude/settings.local.json',
    '.claude/settings.json.bak',
    'commit-message.txt',
)
HEADER = '# tcex plugin: Claude Code working files (never committed)'


def _git(app_dir: Path, *args: str) -> subprocess.CompletedProcess | None:
    if shutil.which('git') is None or not (app_dir / '.git').exists():
        return None
    return subprocess.run(['git', *args], cwd=app_dir, capture_output=True, text=True, check=False)


def _ignored(app_dir: Path, entry: str) -> bool:
    """True when git (or, without git, a literal .gitignore line) ignores the entry."""
    probe = entry + 'x' if entry.endswith('/') else entry  # a path inside an ignored folder
    # only the repository's own ignore rules count: a developer's global excludes file does not
    # travel with the repo, so teammates would still commit these files
    result = _git(app_dir, '-c', 'core.excludesFile=', 'check-ignore', '-q', '--no-index', probe)
    if result is not None:
        return result.returncode == 0
    gitignore = app_dir / '.gitignore'
    lines = gitignore.read_text(encoding='utf-8').splitlines() if gitignore.is_file() else []
    wanted = {entry, entry.rstrip('/'), '/' + entry, '/' + entry.rstrip('/')}
    return any(line.strip() in wanted for line in lines)


def missing(app_dir: Path) -> list[str]:
    """Required entries the app does not ignore."""
    return [entry for entry in REQUIRED if not _ignored(app_dir, entry)]


def tracked_plans(app_dir: Path) -> list[str]:
    """Files under .claude/plans/ that are already committed (git ls-files)."""
    result = _git(app_dir, 'ls-files', '--', '.claude/plans')
    if result is None or result.returncode != 0:
        return []
    return [line for line in result.stdout.splitlines() if line.strip()]


def append(app_dir: Path, entries: list[str]) -> None:
    """Append the entries to .gitignore under the plugin header (creating the file if needed)."""
    gitignore = app_dir / '.gitignore'
    text = gitignore.read_text(encoding='utf-8') if gitignore.is_file() else ''
    block = '\n'.join([HEADER, *entries]) + '\n'
    separator = (
        '' if not text or text.endswith('\n\n') else ('\n' if text.endswith('\n') else '\n\n')
    )
    gitignore.write_text(text + separator + block, encoding='utf-8')
