#!/usr/bin/env bash
# Reads the Jira ticket, checks a manager approved it, and writes
# request/jira-request.json (+ request/APPROVED if the check passes).
#
# Env: ISSUE_KEY JIRA_BASE_URL JIRA_EMAIL JIRA_API_TOKEN
#      JIRA_FIELD_INSTANCE_NAME JIRA_FIELD_INSTANCE_TYPE   (e.g. customfield_10050)
#      JIRA_APPROVED_STATUS (default "Approved")  JIRA_MANAGER_GROUP
set -euo pipefail

: "${ISSUE_KEY:?}" "${JIRA_BASE_URL:?}" "${JIRA_EMAIL:?}" "${JIRA_API_TOKEN:?}"
: "${JIRA_FIELD_INSTANCE_NAME:?}" "${JIRA_FIELD_INSTANCE_TYPE:?}" "${JIRA_MANAGER_GROUP:?}"
APPROVED_STATUS="${JIRA_APPROVED_STATUS:-Approved}"

[[ "$ISSUE_KEY" =~ ^[A-Z][A-Z0-9]+-[0-9]+$ ]] || { echo "bad issue key" >&2; exit 1; }

# Only tickets listed in ALLOWED_ISSUE_KEYS may deploy.
# Comma-separated; exact keys (ABC-123) or a project pattern (ABC-*).
: "${ALLOWED_ISSUE_KEYS:?set ALLOWED_ISSUE_KEYS, e.g. ABC-123}"
allowed_match=false
IFS=',' read -ra allowed <<< "$ALLOWED_ISSUE_KEYS"
for pattern in "${allowed[@]}"; do
  pattern="${pattern//[[:space:]]/}"
  [[ -n "$pattern" && "$ISSUE_KEY" == $pattern ]] && allowed_match=true
done
[[ "$allowed_match" == true ]] || { echo "$ISSUE_KEY is not in ALLOWED_ISSUE_KEYS ($ALLOWED_ISSUE_KEYS)" >&2; exit 4; }

mkdir -p request
rm -f request/APPROVED

jira() {
  curl -fsS -u "$JIRA_EMAIL:$JIRA_API_TOKEN" -H "Accept: application/json" "$JIRA_BASE_URL$1"
}

fields="summary,status,reporter,$JIRA_FIELD_INSTANCE_NAME,$JIRA_FIELD_INSTANCE_TYPE"
issue="$(jira "/rest/api/3/issue/$ISSUE_KEY?fields=$fields&expand=changelog")"

status="$(jq -r '.fields.status.name' <<<"$issue")"

# Select-list fields come back as {"value": ...}; text fields as a string.
val() { jq -r --arg f "$1" '.fields[$f] | if type=="object" then (.value // .name // "") else (. // "") end' <<<"$issue"; }
name="$(val "$JIRA_FIELD_INSTANCE_NAME" | tr -d '[:space:]')"
itype="$(val "$JIRA_FIELD_INSTANCE_TYPE" | tr -d '[:space:]')"

# Who moved the ticket to Approved most recently?
approver_id="$(jq -r --arg s "$APPROVED_STATUS" '
  [.changelog.histories[]
    | select(any(.items[]; .field=="status" and .toString==$s))]
  | sort_by(.created) | last | .author.accountId // empty' <<<"$issue")"
approver_name="$(jq -r --arg s "$APPROVED_STATUS" '
  [.changelog.histories[]
    | select(any(.items[]; .field=="status" and .toString==$s))]
  | sort_by(.created) | last | .author.displayName // empty' <<<"$issue")"
reporter_id="$(jq -r '.fields.reporter.accountId // empty' <<<"$issue")"

approved=false
reason=""
if [[ "$status" != "$APPROVED_STATUS" ]]; then
  reason="ticket status is '$status', not '$APPROVED_STATUS'"
elif [[ -z "$approver_id" ]]; then
  reason="no approval transition found in history"
elif [[ "$approver_id" == "$reporter_id" ]]; then
  reason="requester cannot approve their own ticket"
else
  groups="$(jira "/rest/api/3/user/groups?accountId=$approver_id")"
  if jq -e --arg g "$JIRA_MANAGER_GROUP" 'any(.[]; .name==$g)' <<<"$groups" >/dev/null; then
    approved=true
  else
    reason="approver is not in group '$JIRA_MANAGER_GROUP'"
  fi
fi

jq -n \
  --arg key "$ISSUE_KEY" --arg name "$name" --arg type "$itype" \
  --arg summary "$(jq -r '.fields.summary' <<<"$issue")" \
  --arg by "$approver_name" --argjson ok "$approved" --arg reason "$reason" \
  '{issue_key:$key, instance_name:$name, instance_type:$type,
    summary:$summary, approved:$ok, approved_by:$by, reason:$reason}' \
  > request/jira-request.json

cat request/jira-request.json

if [[ "$approved" == true ]]; then
  touch request/APPROVED
else
  echo "Not approved: $reason" >&2
  exit 3
fi
