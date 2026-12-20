#!/usr/bin/env bash
# PreToolUse hook for Bash. Exit 2 = block; stderr is shown to Claude.
set -euo pipefail

input="$(cat)"
cmd="$(jq -r '.tool_input.command // ""' <<<"$input")"
root="${CLAUDE_PROJECT_DIR:-.}"
tfdir="$root/terraform/ec2"

block() { echo "BLOCKED by terraform-guard: $*" >&2; exit 2; }

# Only Terraform commands are allowed at all in this pipeline.
[[ "$cmd" =~ ^[[:space:]]*terraform[[:space:]] ]] || block "only terraform commands may run here"

# One command at a time: no chaining, pipes, subshells or redirects.
if [[ "$cmd" =~ [\;\&\|\`\<\>] || "$cmd" == *'$('* || "$cmd" == *$'\n'* ]]; then
  block "run one terraform command with no chaining, pipes or redirects"
fi

# Must target the module directory.
[[ "$cmd" =~ ^[[:space:]]*terraform[[:space:]]+-chdir=terraform/ec2[[:space:]] ]] \
  || block "use: terraform -chdir=terraform/ec2 <subcommand>"

sub="$(awk '{print $3}' <<<"$cmd")"

case "$sub" in
  plan|show|output|validate|fmt) ;;
  apply) ;;
  *) block "subcommand '$sub' is not allowed (destroy, import, state, taint, init etc. are off)" ;;
esac

for flag in -auto-approve -target -replace -destroy -refresh-only -lock=false; do
  [[ "$cmd" == *"$flag"* ]] && block "flag $flag is not allowed"
done

if [[ "$sub" == "apply" ]]; then
  # Only a saved plan, by exact form.
  [[ "$cmd" =~ ^[[:space:]]*terraform[[:space:]]+-chdir=terraform/ec2[[:space:]]+apply[[:space:]]+-input=false[[:space:]]+tfplan[[:space:]]*$ ]] \
    || block "apply only as: terraform -chdir=terraform/ec2 apply -input=false tfplan"

  # Approval marker written by the workflow after it checked Jira.
  [[ -f "$root/request/APPROVED" ]] || block "no verified manager approval for this run"

  [[ -f "$tfdir/tfplan" ]] || block "no saved plan; run plan -out=tfplan first"

  # Inspect the saved plan: only creating aws_instance is allowed.
  plan_json="$(terraform -chdir="$tfdir" show -json tfplan)" || block "could not read tfplan"

  bad="$(jq -r '
    [.resource_changes[]?
      | select(.change.actions != ["no-op"] and .change.actions != ["read"])
      | select(.type != "aws_instance" or .change.actions != ["create"])
      | "\(.address) \(.change.actions|join(","))"
    ] | .[]' <<<"$plan_json")"
  [[ -z "$bad" ]] || block "plan does more than create an instance: $bad"

  creates="$(jq '[.resource_changes[]? | select(.change.actions == ["create"])] | length' <<<"$plan_json")"
  [[ "$creates" -le 1 ]] || block "plan creates $creates resources; expected 1"

  # The planned instance must match the approved ticket.
  want_type="$(jq -r .instance_type "$root/request/jira-request.json")"
  want_name="$(jq -r .instance_name "$root/request/jira-request.json")"
  got_type="$(jq -r '[.resource_changes[]? | select(.type=="aws_instance")][0].change.after.instance_type // empty' <<<"$plan_json")"
  got_name="$(jq -r '[.resource_changes[]? | select(.type=="aws_instance")][0].change.after.tags.Name // empty' <<<"$plan_json")"
  if [[ -n "$got_type" ]]; then
    [[ "$got_type" == "$want_type" && "$got_name" == "$want_name" ]] \
      || block "plan ($got_name, $got_type) does not match ticket ($want_name, $want_type)"
  fi
fi

exit 0
