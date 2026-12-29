#!/usr/bin/env bash
# PreToolUse hook — block literal secret values in app_inputs.d/*.json test fixtures.
#
# Wired by the tcex plugin's hooks/hooks.json. Claude Code runs this before Write / Edit /
# MultiEdit (restricted by the matcher) in every project where the plugin is enabled, so it does
# nothing unless the project is a TcEx app (see lib.sh). In a TcEx app it blocks
# any attempt to stage a LITERAL value for a parameter marked `encrypt: true` in app_spec.yml
# inside an app_inputs.d/*.json fixture. Such values must live in .env and be referenced as
# ${env.KEY}. This is the deterministic guarantee behind the tcex:app-inputs-run-gen convention.
#
# Scope: only files matching */app_inputs.d/*.json, in a TcEx app project. Everything else exits
# 0 silently.
#
# Paths: the app's interpreter and app_spec.yml come from the project root; the validator
# (tcex_check_app_inputs.py) ships with the plugin and is located under the plugin root.
#
# Coverage:
#   - Write: the full candidate file (.tool_input.content) is validated as JSON by
#     tcex_check_app_inputs.py (authoritative).
#   - Edit / MultiEdit: only the replacement text (.tool_input.new_string) is available, not the
#     full post-edit file, so a best-effort textual scan of the fragment is performed. A literal
#     secret introduced by an edit whose new_string does not contain the variable key on the same
#     line can slip past; the on-disk validator (run by the skill / manually) is the backstop.
#
# Fail-visible (security control): when the target IS in scope but the guard cannot run (missing
# .venv python, missing app_spec.yml, unreadable content), it prints a loud WARNING to stderr and
# exits 0 — it never silently passes an in-scope write. (If jq itself is missing we cannot even
# determine scope, so we exit 0 silently, matching protect-generated-config.sh.)
#
# Input: hook JSON on stdin. Requires jq.

set -u

command -v jq >/dev/null 2>&1 || exit 0

# Shared helpers (project-root resolution + the TcEx-app guard). Fail open if unavailable.
# shellcheck source=hooks/lib.sh
. "$(dirname "${BASH_SOURCE[0]}")/lib.sh" 2>/dev/null || exit 0

payload="$(cat)"

# Not a TcEx app: nothing to guard.
project_dir="$(tcex_project_dir "$payload")"
tcex_is_app "$project_dir" || exit 0

file_path="$(printf '%s' "$payload" | jq -r '.tool_input.file_path // empty' 2>/dev/null)"
[ -n "$file_path" ] || exit 0

# In scope? Only app_inputs.d/*.json.
case "$file_path" in
  */app_inputs.d/*.json|app_inputs.d/*.json) ;;
  *) exit 0 ;;
esac

py="$project_dir/.venv/bin/python"
script="$(tcex_plugin_root)/skills/app-inputs-run-gen/tcex_check_app_inputs.py"
spec="$project_dir/app_spec.yml"

warn() {
  printf '%s\n' "WARNING: secret guard (guard-fixture-secrets.sh) could not run on ${file_path}: $1 — literal-secret protection did NOT run for this write." >&2
}

[ -x "$py" ] || { warn "missing interpreter $py"; exit 0; }
[ -f "$script" ] || { warn "missing validator $script"; exit 0; }
[ -f "$spec" ] || { warn "missing $spec"; exit 0; }

tool_name="$(printf '%s' "$payload" | jq -r '.tool_name // empty' 2>/dev/null)"

block() {
  printf '%s\n' \
    "Blocked: ${file_path} stages a LITERAL value for a parameter marked 'encrypt: true' in app_spec.yml. Sensitive values must NOT be written into app_inputs.d fixtures — put the value in .env and reference it as \${env.KEY} (dot form, e.g. \${env.VAULT_TOKEN}). Details:" \
    "$1" >&2
  exit 2
}

case "$tool_name" in
  Write)
    content="$(printf '%s' "$payload" | jq -r '.tool_input.content // empty' 2>/dev/null)"
    if [ -z "$content" ]; then
      warn "empty/unreadable .tool_input.content"
      exit 0
    fi
    out="$(printf '%s' "$content" | "$py" "$script" --check-content --secrets --path "$file_path" 2>&1)"
    rc=$?
    [ "$rc" -eq 0 ] || block "$out"
    ;;
  Edit|MultiEdit)
    frag="$(printf '%s' "$payload" | jq -r '
      .tool_input.new_string // ([.tool_input.edits[]?.new_string] | join("\n")) // empty
    ' 2>/dev/null)"
    [ -n "$frag" ] || exit 0
    # Best-effort: flag an encrypt:true variable assigned a non-${env.} literal in the fragment.
    out="$(SPEC="$spec" FRAG="$frag" FILE="$file_path" "$py" - <<'PY' 2>&1
import os, re, sys
try:
    import yaml
except Exception as e:  # noqa: BLE001
    print(f"PyYAML unavailable: {e}", file=sys.stderr); sys.exit(0)  # fail-visible handled by caller
try:
    spec = yaml.safe_load(open(os.environ["SPEC"], encoding="utf-8")) or {}
except Exception as e:  # noqa: BLE001
    print(f"could not parse app_spec.yml: {e}", file=sys.stderr); sys.exit(0)

# Collect every encrypt:true parameter name anywhere in app_spec.yml, robustly.
enc = set()
def walk(o):
    if isinstance(o, dict):
        if o.get("encrypt") is True and isinstance(o.get("name"), str):
            enc.add(o["name"])
        for v in o.values():
            walk(v)
    elif isinstance(o, list):
        for v in o:
            walk(v)
walk(spec)
if not enc:
    sys.exit(0)

frag = os.environ["FRAG"]
violations = []
for name in sorted(enc):
    # Match a staged kvstore assignment: "#App:<id>:<name>!<Type>": "<value>"
    pat = re.compile(r'"#App:\d+:' + re.escape(name) + r'![A-Za-z0-9]+"\s*:\s*"([^"]*)"')
    for m in pat.finditer(frag):
        val = m.group(1)
        if not re.fullmatch(r'\$\{env\.[A-Za-z_][A-Za-z0-9_]*\}', val):
            violations.append(f'  - param "{name}" staged with literal value (not ${{env.KEY}})')
if violations:
    print("\n".join(violations))
    sys.exit(2)
sys.exit(0)
PY
)"
    rc=$?
    [ "$rc" -eq 2 ] && block "$out"
    ;;
  *)
    exit 0
    ;;
esac

exit 0
