"""Shared output and reporting helper for the `.claude` skill scripts.

IMPORTANT — DO NOT DELETE. This module is imported at runtime by the Python scripts under
`.claude/skills/` (each adds this directory to ``sys.path`` and imports ``skill_io``). It is a
library, not a command, so it has no ``__main__`` block and will look "unused" to a casual
search. See ``.claude/scripts/README.md`` for the full list of consumers.

Design constraints (deliberate):

* **Import-safe with the standard library only.** Nothing here imports a third-party package at
  module load. ``rich`` is imported lazily, inside the human-rendering path, with a graceful
  fallback to plain text when it is not installed. ``typer`` is never imported here. This lets
  the pre-virtualenv bootstrap scripts (``tcex_init.py`` and ``tcex_briefing.py``, which run with
  a bare ``python3`` before a ``.venv`` exists) import this module safely.
* **Two audiences, one flag.** Scripts expose ``--output auto|human|json|plain``. Humans get
  professional, colored output; agents get plain text or a single JSON object on stdout.

Typical use (``output_mode`` is an ``OutputMode``)::

    reporter = Reporter.from_mode(output_mode)
    # The next two render in human/plain mode and are silent in JSON mode:
    reporter.step('Checking the configuration')
    reporter.table('Results', ['File', 'Status'], rows)
    # In JSON mode this prints the payload; in human/plain mode it just exits:
    reporter.emit_result(payload, exit_code=0)

In JSON mode the incremental messages are written to stderr so that stdout stays a single,
parseable JSON object emitted by ``emit_result``.
"""

from __future__ import annotations

import json
import sys
from enum import Enum
from typing import IO, Any, NoReturn


class OutputMode(str, Enum):  # noqa: UP042  (str+Enum, not StrEnum: StrEnum is 3.11+; the
    # bootstrap scripts import this under whatever system python3 exists pre-venv, possibly <3.11)
    """How a script renders its output.

    * ``auto``  — rich and colored when stdout is a terminal and ``rich`` is installed,
      otherwise plain text. The sensible default for both humans and agents.
    * ``human`` — force the rich, colored rendering (falls back to plain if ``rich`` is absent).
    * ``json``  — emit a single JSON object on stdout; progress messages go to stderr.
    * ``plain`` — force plain, uncolored text.
    """

    AUTO = 'auto'
    HUMAN = 'human'
    JSON = 'json'
    PLAIN = 'plain'

    @classmethod
    def parse(cls, value: str) -> OutputMode:
        """Parse a string into an OutputMode (case-insensitive); raise ValueError if unknown."""
        try:
            return cls(value.lower())
        except ValueError:
            choices = ', '.join(mode.value for mode in cls)
            raise ValueError(f'invalid output mode {value!r}; choose from: {choices}') from None

    @classmethod
    def choices(cls) -> list[str]:
        """Return the valid mode strings, for argparse ``choices=``."""
        return [mode.value for mode in cls]


# Per-status presentation: a plain-text marker and a rich color.
_STATUS_STYLE: dict[str, tuple[str, str]] = {
    'info': ('•', 'cyan'),
    'success': ('✓', 'green'),
    'warning': ('!', 'yellow'),
    'error': ('✗', 'red'),
    'step': ('▸', 'bold cyan'),
}


def _rich_console_or_none(stream: IO[str]) -> Any | None:
    """Return a ``rich.Console`` bound to ``stream``, or ``None`` if ``rich`` is unavailable."""
    try:
        # Lazy by design: keeps this module import-safe pre-venv when rich is absent.
        from rich.console import Console  # noqa: PLC0415
    except ImportError:
        return None
    return Console(file=stream, highlight=False)


class Reporter:
    """Renders progress messages and final results in the selected output mode.

    Build one with :meth:`from_mode`. Incremental methods (:meth:`info`, :meth:`success`,
    :meth:`warning`, :meth:`error`, :meth:`step`, :meth:`table`, :meth:`rule`) render to stdout
    in ``human``/``plain`` mode and to stderr in ``json`` mode, so JSON-mode stdout carries only
    the object printed by :meth:`emit_result`.
    """

    def __init__(self, mode: OutputMode, *, use_rich: bool, stream: IO[str]) -> None:
        """Low-level constructor; prefer :meth:`from_mode`, which resolves ``auto``."""
        self.mode = mode
        self._use_rich = use_rich
        self._stream = stream
        # The human stream is stderr in JSON mode (keeps stdout clean for the JSON object).
        self._human_stream: IO[str] = sys.stderr if mode is OutputMode.JSON else stream
        self._console = _rich_console_or_none(self._human_stream) if use_rich else None

    @classmethod
    def from_mode(cls, mode: OutputMode, *, stream: IO[str] | None = None) -> Reporter:
        """Create a Reporter, resolving ``auto`` against the terminal and ``rich`` availability."""
        out = stream if stream is not None else sys.stdout
        resolved = mode
        use_rich = False
        if mode is OutputMode.AUTO:
            use_rich = out.isatty() and _rich_console_or_none(out) is not None
            resolved = OutputMode.HUMAN if use_rich else OutputMode.PLAIN
        elif mode is OutputMode.HUMAN:
            use_rich = _rich_console_or_none(out) is not None
        return cls(resolved, use_rich=use_rich, stream=out)

    # -- incremental messages ---------------------------------------------------------------

    def _message(self, status: str, text: str) -> None:
        marker, color = _STATUS_STYLE[status]
        if self._console is not None:
            self._console.print(f'[{color}]{marker}[/] {text}')
        else:
            print(f'{marker} {text}', file=self._human_stream)

    def info(self, text: str) -> None:
        """Report a neutral informational line."""
        self._message('info', text)

    def success(self, text: str) -> None:
        """Report a successful outcome."""
        self._message('success', text)

    def warning(self, text: str) -> None:
        """Report a non-fatal warning."""
        self._message('warning', text)

    def error(self, text: str) -> None:
        """Report an error (does not exit; the caller controls the exit code)."""
        self._message('error', text)

    def step(self, text: str) -> None:
        """Announce the start of a step in a multi-step flow."""
        self._message('step', text)

    def line(self, text: str = '') -> None:
        """Emit a verbatim line with no status marker.

        For pre-formatted output (e.g. a dashboard whose rows carry their own status icons).
        Honors the output mode: in JSON mode it goes to stderr so stdout stays a single object.
        """
        if self._console is not None:
            self._console.print(text, markup=False, highlight=False)
        else:
            print(text, file=self._human_stream)

    def rule(self, title: str = '') -> None:
        """Draw a horizontal separator with an optional title."""
        if self._console is not None:
            self._console.rule(title)
        else:
            line = '=' * 60
            print(f'{line}\n{title}' if title else line, file=self._human_stream)

    def table(self, title: str, columns: list[str], rows: list[list[str]]) -> None:
        """Render a table of string rows under the given column headers."""
        if self._console is not None:
            from rich.table import Table  # noqa: PLC0415  (lazy by design — see module docstring)

            table = Table(title=title or None, show_lines=False)
            for column in columns:
                table.add_column(column)
            for row in rows:
                table.add_row(*row)
            self._console.print(table)
            return

        # Plain-text fallback: simple aligned columns.
        widths = [len(column) for column in columns]
        for row in rows:
            widths = [max(width, len(cell)) for width, cell in zip(widths, row, strict=False)]
        if title:
            print(title, file=self._human_stream)
        header = '  '.join(column.ljust(widths[index]) for index, column in enumerate(columns))
        print(header, file=self._human_stream)
        print('  '.join('-' * width for width in widths), file=self._human_stream)
        for row in rows:
            print(
                '  '.join(cell.ljust(widths[index]) for index, cell in enumerate(row)),
                file=self._human_stream,
            )

    # -- final result -----------------------------------------------------------------------

    def emit_result(self, payload: dict[str, Any], *, exit_code: int) -> NoReturn:
        """Finish the run: in JSON mode print ``payload`` verbatim on stdout, then exit.

        In ``human``/``plain`` mode nothing is printed here (the script has already rendered its
        human output via the incremental methods); the process simply exits with ``exit_code``.
        The ``payload`` is never wrapped or re-keyed, preserving any consumer's JSON contract.
        """
        if self.mode is OutputMode.JSON:
            json.dump(payload, self._stream, indent=2)
            self._stream.write('\n')
            self._stream.flush()
        sys.exit(exit_code)
