#!/usr/bin/env python3
"""Remove leftovers from an app's code, one named task at a time. Previews unless ``--apply``.

Add a task as a function returning ({file: line numbers}, [skipped files]) and list it in TASKS.
Standard library only.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Shared helper lives in <plugin root>/scripts — see scripts/README.md (do not delete).
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import pylint_comments

#: task name -> (what it removes, function(app_dir, apply=bool))
TASKS = {'pylint': ('"# pylint:" comments (ruff does not use them)', pylint_comments.clean)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--task', nargs='+', choices=TASKS, default=list(TASKS))
    parser.add_argument('--apply', action='store_true', help='change the files (default: preview)')
    parser.add_argument('--json', action='store_true', help='machine-readable report')
    parser.add_argument('--app-dir', type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    if not args.app_dir.is_dir():
        sys.stderr.write(f'Error: --app-dir {args.app_dir} is not a directory.\n')
        return 1

    report = {}
    for name in args.task:
        files, skipped = TASKS[name][1](args.app_dir, apply=args.apply)
        report[name] = {'files': files, 'skipped': skipped}

    if args.json:
        print(json.dumps({'applied': args.apply, 'tasks': report}))
        return 0
    for name, result in report.items():
        total = sum(len(rows) for rows in result['files'].values())
        print(f'{name}: {TASKS[name][0]}: {total} in {len(result["files"])} file(s)')
        for file, rows in result['files'].items():
            print(f'  {file}: line {", ".join(map(str, rows))}')
        for file in result['skipped']:
            print(f'  skipped (cannot be read as Python): {file}')
    print('applied' if args.apply else 'preview only; run again with --apply to change the files')
    return 0


if __name__ == '__main__':
    sys.exit(main())
