# Jira → manager approval → Claude + Terraform → EC2

```
Jira ticket (instance name, type)
   │  manager moves it to "Approved"
   ▼
Jira Automation ──POST──► GitHub repository_dispatch (issue key only)
                               │
                               ▼
              GitHub Actions: jira-ec2-deploy.yml
              1. fetch-jira-request.sh  re-reads ticket, checks approver is in
                                        manager group and not the requester
              2. terraform init         state key = ec2/<ISSUE>.tfstate
              3. Claude Code            reads .claude/skills/ec2-deploy/SKILL.md,
                                        writes tfvars, plan, apply
                 hooks (.claude/hooks)  block anything but plan/apply of a saved
                                        plan that creates exactly one matching
                                        aws_instance
              4. jira-report.sh         comments instance ID/IP, transitions ticket
```

The pipeline never trusts the webhook payload: it only takes the issue key
and re-checks status and approver in Jira itself.

## Setup

### 1. Jira
- Add two custom fields to the request issue type: **Instance Name** (text)
  and **Instance Type** (single select with the allowed types). Note their
  IDs (`customfield_XXXXX`).
- Workflow: `Open → Pending Approval → Approved → Done`. Restrict the
  *Approve* transition to the managers group (workflow condition).
- Automation rule:
  - **Trigger:** Issue transitioned → to `Approved`
  - **Condition:** issue type = EC2 Request
  - **Action:** Send web request
    - URL: `https://api.github.com/repos/<owner>/<repo>/dispatches`
    - Method: POST
    - Headers: `Authorization: Bearer <fine-grained PAT, Contents: read & write on this repo>`,
      `Accept: application/vnd.github+json`
    - Body:
      ```json
      {"event_type":"jira-ec2-approved","client_payload":{"issue_key":"{{issue.key}}"}}
      ```

### 2. AWS
- S3 bucket + DynamoDB table (`LockID` string key) for state.
- IAM role trusted by GitHub OIDC for this repo, allowed only:
  `ec2:RunInstances`, `ec2:CreateTags`, `ec2:Describe*`, plus state bucket/table
  access. Add `ec2:TerminateInstances` only if you later add a teardown flow.

### 3. GitHub repo settings
Secrets: `ANTHROPIC_API_KEY`, `JIRA_EMAIL`, `JIRA_API_TOKEN`

Variables:

| Name | Example |
|---|---|
| `JIRA_BASE_URL` | `https://yourco.atlassian.net` |
| `JIRA_FIELD_INSTANCE_NAME` | `customfield_10050` |
| `JIRA_FIELD_INSTANCE_TYPE` | `customfield_10051` |
| `JIRA_MANAGER_GROUP` | `infra-managers` |
| `JIRA_APPROVED_STATUS` | `Approved` |
| `JIRA_DONE_TRANSITION_ID` | `31` (optional) |
| `AWS_REGION` | `ap-south-1` |
| `AWS_DEPLOY_ROLE_ARN` | `arn:aws:iam::123456789012:role/gh-ec2-deploy` |
| `TF_STATE_BUCKET` / `TF_LOCK_TABLE` | `yourco-tfstate` / `tf-locks` |
| `EC2_SUBNET_ID` | `subnet-0abc...` |
| `EC2_SECURITY_GROUP_IDS` | `["sg-0abc..."]` |

Create an environment `aws-prod` (add required reviewers there if you want a
second approval in GitHub too).

## Changing the allowed instance types
Update the list in three places: the Jira select field,
`terraform/ec2/variables.tf`, and `SKILL.md`.
