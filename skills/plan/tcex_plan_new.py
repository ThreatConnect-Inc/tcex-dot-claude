#!/usr/bin/env python3
"""Scaffold a new plan file — the deterministic half of plan creation.

Creates ``.claude/plans/<YYYY-MM>/<YYYYMMDD>_<slug>.md`` (one folder per month) with filled YAML frontmatter and an
empty body skeleton, then reports the path. The agent fills the body — that is the judgment half.

Two plan kinds (``--kind``) share the deterministic file creation but use different body skeletons:

* ``orchestrator`` (default) — an implementation plan (Goal / Approach / Acceptance Criteria);
  used by ``tcex:orchestrator``.
* ``release-review`` — a ``tcex:release-check`` remediation plan (Audit Results / Remediation Steps);
  used by ``tcex:release-reviewer`` for a release review or a standalone self-serve audit.

Why this is a script and not agent prose: the branch is read **directly from ``.git/HEAD``** and
the date from the system clock, so plan preparation **never invokes ``git``** (no hooks, no
fsmonitor, no branch creation). Doing that reliably by hand is exactly the fixed-step, no-judgment
work that belongs in a script.

Run with the project interpreter::

    .venv/bin/python <plugin root>/skills/plan/tcex_plan_new.py \
        --name add_encode_action --prompt "add an Encode action" --affected-areas app_spec,implementation

This script imports the shared reporter from ``scripts/skill_io.py`` at the plugin root (do not delete it).
"""

from __future__ import annotations

# standard library
import re
import sys
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Annotated

import typer

# Shared helper lives in <plugin root>/scripts — see scripts/README.md (do not delete).
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from skill_io import OutputMode, Reporter  # noqa: E402


class PlanKind(str, Enum):
    """Which plan flavor to scaffold — selects the frontmatter and body skeleton."""

    orchestrator = (
        "orchestrator"  # implementation plan (Goal / Approach / Acceptance Criteria)
    )
    release_review = "release-review"  # tcex:release-check remediation plan (Audit Results / Remediation)
    design = "design"  # tcex:architect design doc (git-free frontmatter)


# Orchestrator implementation-plan body. `## Conversation Log` / `## Discovery` are added by the
# agent only when applicable, so they are noted but left out of the empty scaffold.
_ORCHESTRATOR_SKELETON = """\
<!-- Add `## Conversation Log` above Goal when more than one message preceded this plan. -->

## Goal

## Files affected

## Approach / steps

## Open questions / risks

<!-- Add `## Discovery` here when AskUserQuestion was used (one block per question). -->

## Acceptance Criteria

- [ ]

## Human Acceptance Criteria

- [ ]
"""

# tcex:release-check remediation-plan body (a release review, or a standalone self-serve audit).
_RELEASE_REVIEW_SKELETON = """\
# Review — <displayName> v<programVersion>

## Audit Results

| # | Check | Status | Finding |
|:--|:------|:-------|:--------|
| 1 |  |  |  |

## Remediation Steps

<!-- One block per failure: **What to fix** (field / file:line / section) ·
     **Proposed content** (the exact text or value, never vague) · **Why** (one sentence). -->

## Self-Serve Error-Message Fixes

<!-- Inside a release review only: per `file:line`, the exact replacement message string
     (the [Action Required] convention). Omit this section when there are none. -->
"""

# tcex:architect design-doc body.
_DESIGN_SKELETON = """\
# Design: <App or Feature Name>

## Purpose
<!-- One paragraph: what this app does and who uses it. -->

## API Overview
- **Base URL**:
- **Auth method**:
- **Rate limits**:
- **Pagination**:
- **Spec / docs**:

## Credential Parameters
| Param name | Label | Description |
| :--------- | :---- | :---------- |

## Proposed Actions
| tc_action value | Purpose | Primary endpoint |
| :-------------- | :------ | :--------------- |

## Action Detail

### <Action Name>
**Purpose:**
**Endpoint:** `GET /v2/resource/{id}`

**Inputs:**
| Param name | Label | Type | Required | Notes |
| :--------- | :---- | :--- | :------- | :---- |

**Outputs:**
| Variable name | Type | Notes |
| :------------ | :--- | :---- |

<!-- repeat the Action Detail block per action -->

## Data Type Decisions
<!-- Any non-obvious type-mapping choices. -->

## Edge Cases and Limitations

## Authentication Flow

## Open Questions
<!-- Numbered: anything needing user input before implementation. -->
"""

_SKELETON: dict[PlanKind, str] = {
    PlanKind.orchestrator: _ORCHESTRATOR_SKELETON,
    PlanKind.release_review: _RELEASE_REVIEW_SKELETON,
    PlanKind.design: _DESIGN_SKELETON,
}


def _branch_from_head(app_dir: Path) -> str:
    """Read the current branch from ``.git/HEAD`` WITHOUT invoking git. 'unknown' on failure.

    A normal checkout's HEAD is ``ref: refs/heads/<branch>``; a detached HEAD holds a raw commit
    SHA (returned as-is). A missing/unreadable HEAD yields ``'unknown'``.
    """
    try:
        text = (app_dir / ".git" / "HEAD").read_text(encoding="utf-8").strip()
    except OSError:
        return "unknown"
    match = re.match(r"ref:\s*refs/heads/(.+)$", text)
    return match.group(1).strip() if match else (text or "unknown")


def _slugify(name: str) -> str:
    """Lowercase, collapse non-alphanumerics to single underscores, trim. Falls back to 'plan'."""
    return re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_") or "plan"


def _yaml_quote(value: str) -> str:
    """Render a one-line YAML double-quoted scalar (newlines collapsed, quotes/backslashes escaped)."""
    flat = " ".join(value.split())
    return '"' + flat.replace("\\", "\\\\").replace('"', '\\"') + '"'


def run(
    app_dir: Path,
    *,
    name: str,
    prompt: str,
    affected_areas: str,
    requires_spec_regen: bool,
    kind: PlanKind,
    output: OutputMode,
) -> None:
    """Create the plan file and emit its path; exit 0 on success, 1 if the file already exists."""
    reporter = Reporter.from_mode(output)
    now = datetime.now(timezone.utc)

    date_dir = now.strftime("%Y-%m")  # one folder per month; the filename carries the day
    plans_dir = app_dir / ".claude" / "plans" / date_dir
    plan_path = plans_dir / f"{now.strftime('%Y%m%d')}_{_slugify(name)}.md"

    if plan_path.exists():
        reporter.error(f"plan already exists: {plan_path} (choose a different --name)")
        reporter.emit_result(
            {"error": "exists", "plan_path": str(plan_path)}, exit_code=1
        )
        return

    areas = [a.strip() for a in affected_areas.split(",") if a.strip()]
    branch = _branch_from_head(app_dir)
    fm_lines = [
        "---",
        f"date: {now.strftime('%Y-%m-%dT%H:%M:%SZ')}",
        f"prompt: {_yaml_quote(prompt)}",
    ]
    if kind is PlanKind.design:
        # A design doc is git-free: no branch / affected_areas / requires_spec_regen.
        fm_lines.append("type: design")
    else:
        fm_lines += [
            f'branch: "{branch}"',
            f"affected_areas: [{', '.join(areas)}]",
            f"requires_spec_regen: {'true' if requires_spec_regen else 'false'}",
        ]
        # `revision` is bumped by the orchestrator's plan-review rounds; release-review plans are
        # presented directly to the user (no plan-review loop), so they omit it.
        if kind is PlanKind.orchestrator:
            fm_lines.append("revision: 0")
    fm_lines += ["status: draft", "---", "", ""]

    plans_dir.mkdir(parents=True, exist_ok=True)
    plan_path.write_text("\n".join(fm_lines) + _SKELETON[kind], encoding="utf-8")

    reporter.success(f"Created {kind.value} plan scaffold: {plan_path}")
    reporter.info(
        "Fill in the body; the frontmatter (date / status / etc.) is already set."
    )
    payload: dict[str, object] = {"plan_path": str(plan_path), "kind": kind.value}
    if kind is not PlanKind.design:
        payload |= {
            "branch": branch,
            "affected_areas": areas,
            "requires_spec_regen": bool(requires_spec_regen),
        }
    reporter.emit_result(payload, exit_code=0)


app = typer.Typer(add_completion=False, help=__doc__)


@app.command()
def main(
    name: Annotated[
        str,
        typer.Option(
            "--name",
            help="Short descriptive slug for the filename, e.g. add_encode_action.",
        ),
    ],
    prompt: Annotated[
        str,
        typer.Option(
            "--prompt", help="The user's opening request that triggered this plan."
        ),
    ],
    affected_areas: Annotated[
        str,
        typer.Option(
            "--affected-areas",
            help="Comma-separated, e.g. app_spec,implementation,migration.",
        ),
    ] = "",
    requires_spec_regen: Annotated[
        bool,
        typer.Option("--requires-spec-regen", help="Set if app_spec.yml will change."),
    ] = False,
    kind: Annotated[
        PlanKind,
        typer.Option(
            "--kind",
            case_sensitive=False,
            help="Plan flavor: orchestrator (implementation), release-review (remediation), or design.",
        ),
    ] = PlanKind.orchestrator,
    app_dir: Annotated[
        Path | None,
        typer.Option("--app-dir", help="Root directory of the app (default: cwd)."),
    ] = None,
    output: Annotated[
        OutputMode,
        typer.Option(
            "--output", case_sensitive=False, help="Output mode for the report."
        ),
    ] = OutputMode.AUTO,
) -> None:
    """Scaffold a plan file with deterministic frontmatter (date, branch, status) + body skeleton."""
    resolved = (app_dir or Path.cwd()).resolve()
    if not resolved.is_dir():
        typer.echo(f"Error: --app-dir {resolved} is not a directory.", err=True)
        raise typer.Exit(1)
    run(
        resolved,
        name=name,
        prompt=prompt,
        affected_areas=affected_areas,
        requires_spec_regen=requires_spec_regen,
        kind=kind,
        output=output,
    )


if __name__ == "__main__":
    app()
