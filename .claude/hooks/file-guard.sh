#!/usr/bin/env bash
# PreToolUse hook for Write/Edit: Claude may only write the tfvars and the result file.
set -euo pipefail

input="$(cat)"
path="$(jq -r '.tool_input.file_path // ""' <<<"$input")"
root="$(cd "${CLAUDE_PROJECT_DIR:-.}" && pwd)"

# Normalise to a path relative to the repo root.
rel="${path#"$root"/}"
rel="${rel#./}"

case "$rel" in
  terraform/ec2/terraform.tfvars|request/result.json) exit 0 ;;
  *) echo "BLOCKED by file-guard: may only write terraform/ec2/terraform.tfvars or request/result.json (got: $rel)" >&2; exit 2 ;;
esac
