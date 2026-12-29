---
name: plan
description: "Scaffold a plan file deterministically. The tcex_plan_new.py script computes the UTC date, derives the branch by reading .git/HEAD directly (never invoking git, so no hooks/fsmonitor/branch creation), creates the monthly .claude/plans/<YYYY-MM>/ directory, and writes the YAML frontmatter (date, prompt, branch, affected_areas, requires_spec_regen, status) plus an empty body skeleton — then prints the path. Three kinds via --kind: orchestrator (implementation plan; tcex:orchestrator), release-review (remediation plan; tcex:release-reviewer), and design (design doc; tcex:architect). The calling agent fills the body. Use when an agent needs to start a new plan or design file."
allowed-tools: Bash(.venv/bin/python ${CLAUDE_SKILL_DIR}/*)
---

# TcEx App Plan — deterministic plan-file scaffold

Creating a plan file has a **deterministic half** (where the file goes, the frontmatter, the
skeleton) and a **judgment half** (what the plan actually says). This skill owns the deterministic
half so the orchestrator never has to do fixed-step work — or risk running `git` — by hand.

## What the script does (deterministic — no judgment, no git)

`tcex_plan_new.py`:

- Computes the UTC **month** (`YYYY-MM` dir), **date** (`YYYYMMDD` filename prefix), and **timestamp** (ISO 8601) from the system clock.
- Derives the **branch** by reading `.git/HEAD` **directly** — `ref: refs/heads/<branch>` → `<branch>`,
  a detached HEAD's raw SHA as-is, or `unknown` if unreadable. It **never invokes `git`** (no
  command, no hook, no fsmonitor, no branch creation) — the whole reason this is a script.
- `mkdir -p`s `.claude/plans/<YYYY-MM>/` and writes `<YYYYMMDD>_<slug>.md` with filled frontmatter
  (`date`, `prompt`, `branch`, `affected_areas`, `requires_spec_regen`, `status: draft`; plus
  `revision: 0` for the orchestrator kind) and an empty body skeleton chosen by `--kind`:
  - **`orchestrator`** (default) → Goal, Files affected, Approach, Open questions, Acceptance
    Criteria, Human Acceptance Criteria.
  - **`release-review`** → Audit Results table, Remediation Steps, Self-Serve Error-Message Fixes
    (the `tcex:release-check` remediation format).
  - **`design`** → git-free frontmatter (`type: design`, no `branch`/`affected_areas`) + the
    `tcex:architect` design-doc skeleton (Purpose, API Overview, Proposed Actions, …).
- Prints the created path (and a JSON object in `--output json`); exits `1` without overwriting if
  the target already exists.

```bash
.venv/bin/python ${CLAUDE_SKILL_DIR}/tcex_plan_new.py \
  --name add_encode_action \
  --prompt "add an Encode action that base64-encodes input" \
  --affected-areas app_spec,implementation \
  --requires-spec-regen
```

| Flag | Required | Meaning |
| :--- | :------- | :------ |
| `--name` | yes | Short slug for the filename (non-alphanumerics collapse to `_`). |
| `--prompt` | yes | The user's opening request (stored verbatim in frontmatter). |
| `--affected-areas` | no | Comma-separated, e.g. `app_spec,implementation,migration`. |
| `--requires-spec-regen` | no | Set when `app_spec.yml` will change. |
| `--kind` | no | `orchestrator` (default), `release-review`, or `design` — selects the body skeleton. |
| `--app-dir` | no | App root (default: cwd). |
| `--output` | no | `auto\|human\|json\|plain`. |

## What the agent does (judgment — stays in the calling agent)

After running the script, the calling agent reads the printed path and fills the body:

- **orchestrator** — the **Goal**, **Files affected**, **Approach / steps**, **Open questions /
  risks**, **Acceptance Criteria**, **Human Acceptance Criteria**, plus `## Conversation Log` and
  `## Discovery` when they apply. Review rounds, the `status: draft → approved` transition, and
  `revision` bumps are the orchestrator's job (see its *Plan Requirement Rule*).
- **design** — the **Purpose**, **API Overview**, **Proposed Actions**, **Action Detail** (inputs/
  outputs per action), **Edge Cases**, **Authentication Flow**, and **Open Questions**, per the
  `tcex:architect`.
- **release-review** — the **Audit Results**, **Remediation Steps**, and (inside a release review)
  the **Self-Serve Error-Message Fixes**, per the `tcex:release-check` skill.

The script writes the shell; the agent writes the substance.
