"""Shared helper: the version of the plugin that is actually running.

A library, not a command. Imported by ``skills/up/tcex_init.py`` and
``skills/checkup/tcex_status.py``. It reads the manifest beside the running code, so it can
differ from what ``claude plugin list`` says is installed until plugins are reloaded.
Standard library only.
"""

from __future__ import annotations

import json
from pathlib import Path

MANIFEST = Path(__file__).resolve().parents[1] / '.claude-plugin' / 'plugin.json'


def running() -> str:
    """Return the running plugin's version, or 'unknown'."""
    try:
        return str(json.loads(MANIFEST.read_text(encoding='utf-8'))['version'])
    except (OSError, ValueError, KeyError, TypeError):
        return 'unknown'
