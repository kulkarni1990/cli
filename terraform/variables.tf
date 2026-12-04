variable "anthropic_api_key" {
  description = "Anthropic API key. Pass via TF_VAR_anthropic_api_key instead of a file."
  type        = string
  sensitive   = true
}

variable "docker_host" {
  description = "Docker daemon address."
  type        = string
  default     = "unix:///var/run/docker.sock"
}

variable "app_name" {
  description = "Name used for the image, container and network."
  type        = string
  default     = "claude-chatbot"
}

variable "host_port" {
  description = "Port on your machine where the UI is served."
  type        = number
  default     = 8000
}

variable "claude_model" {
  type    = string
  default = "claude-opus-5-5"
}

variable "claude_effort" {
  description = "low | medium | high | xhigh | max"
  type        = string
  default     = "medium"

  validation {
    condition     = contains(["low", "medium", "high", "xhigh", "max"], var.claude_effort)
    error_message = "claude_effort must be one of low, medium, high, xhigh, max."
  }
}

variable "claude_max_tokens" {
  type    = number
  default = 64000
}

variable "system_prompt" {
  description = "Optional system prompt override. Empty keeps the app default."
  type        = string
  default     = ""
}
