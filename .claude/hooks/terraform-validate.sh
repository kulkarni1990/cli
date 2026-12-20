#!/usr/bin/env bash
# PostToolUse hook: after tfvars is written, format and validate the module.
# Exit 2 sends the error back to Claude so it can report it.
set -euo pipefail

input="$(cat)"
path="$(jq -r '.tool_input.file_path // ""' <<<"$input")"
[[ "$path" == *.tfvars || "$path" == *.tf ]] || exit 0

tfdir="${CLAUDE_PROJECT_DIR:-.}/terraform/ec2"

terraform -chdir="$tfdir" fmt >/dev/null

if ! out="$(terraform -chdir="$tfdir" validate -no-color 2>&1)"; then
  echo "terraform validate failed after writing $path:" >&2
  echo "$out" >&2
  exit 2
fi
exit 0
