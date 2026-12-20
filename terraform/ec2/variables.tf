variable "instance_name" {
  description = "Name tag, from the Jira ticket"
  type        = string

  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9-]{2,39}$", var.instance_name))
    error_message = "instance_name: 3-40 chars, lowercase letters, digits and hyphens, not starting with a hyphen."
  }
}

variable "instance_type" {
  description = "EC2 instance type, from the Jira ticket"
  type        = string

  validation {
    condition = contains([
      "t3.micro", "t3.small", "t3.medium", "t3.large",
      "m6i.large", "m6i.xlarge",
      "c6i.large", "c6i.xlarge",
      "r6i.large",
    ], var.instance_type)
    error_message = "instance_type is not in the approved list."
  }
}

variable "jira_ticket" {
  description = "Jira issue key, e.g. OPS-123"
  type        = string

  validation {
    condition     = can(regex("^[A-Z][A-Z0-9]+-[0-9]+$", var.jira_ticket))
    error_message = "jira_ticket must look like OPS-123."
  }
}

# Set by the workflow (TF_VAR_*), never by the ticket or by Claude.
variable "region" {
  type = string
}

variable "subnet_id" {
  type = string
}

variable "security_group_ids" {
  type = list(string)
}

variable "root_volume_gb" {
  type    = number
  default = 20
}
