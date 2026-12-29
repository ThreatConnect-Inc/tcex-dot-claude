"""Pytest configuration for this app.

This file belongs to the app: tcex:test-setup creates it once and never overwrites it. Add
app-specific fixtures here. The harness itself is tests/_tcex.py, managed by the tcex plugin.
"""

from . import _tcex

# deps/ first, then the app root, as in production (before anything imports tcex).
_tcex.setup_sys_path()

# Credentials: the harness loads the app's .env itself, and only for --live runs. Mocked runs
# (the CI suite) never read it. Don't load it here.

# Hand pytest the harness hooks and fixtures (and the names tests import), including any a newer
# harness adds, without editing this file.
globals().update({name: getattr(_tcex, name) for name in _tcex.__all__})
