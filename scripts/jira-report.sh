#!/usr/bin/env bash
# Comments the outcome on the Jira ticket and, on success, transitions it.
# Env: ISSUE_KEY JIRA_BASE_URL JIRA_EMAIL JIRA_API_TOKEN RUN_URL
#      JIRA_DONE_TRANSITION_ID (optional)
set -uo pipefail

status="failed"; reason="see workflow run"
if [[ -f request/result.json ]]; then
  status="$(jq -r '.status // "failed"' request/result.json)"
  reason="$(jq -r '.reason // ""' request/result.json)"
elif [[ -f request/jira-request.json ]] && [[ "$(jq -r .approved request/jira-request.json)" != "true" ]]; then
  status="rejected"; reason="$(jq -r .reason request/jira-request.json)"
fi

if [[ "$status" == "deployed" || "$status" == "already_exists" ]]; then
  out="$(terraform -chdir=terraform/ec2 output -json 2>/dev/null || echo '{}')"
  body="EC2 instance ${status/_/ }.
Instance ID: $(jq -r '.instance_id.value // "?"' <<<"$out")
Type: $(jq -r '.instance_type.value // "?"' <<<"$out")
Private IP: $(jq -r '.private_ip.value // "?"' <<<"$out")
AZ: $(jq -r '.availability_zone.value // "?"' <<<"$out")
Run: $RUN_URL"
else
  body="EC2 deployment $status: $reason
Run: $RUN_URL"
fi

auth=(-u "$JIRA_EMAIL:$JIRA_API_TOKEN" -H "Content-Type: application/json")

curl -fsS "${auth[@]}" -X POST \
  --data "$(jq -n --arg b "$body" '{body:$b}')" \
  "$JIRA_BASE_URL/rest/api/2/issue/$ISSUE_KEY/comment" >/dev/null

if [[ "$status" == "deployed" && -n "${JIRA_DONE_TRANSITION_ID:-}" ]]; then
  curl -fsS "${auth[@]}" -X POST \
    --data "$(jq -n --arg id "$JIRA_DONE_TRANSITION_ID" '{transition:{id:$id}}')" \
    "$JIRA_BASE_URL/rest/api/3/issue/$ISSUE_KEY/transitions" >/dev/null
fi

[[ "$status" == "deployed" || "$status" == "already_exists" ]]
