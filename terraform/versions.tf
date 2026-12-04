terraform {
  required_version = ">= 1.6"

  required_providers {
    docker = {
      source  = "kreuzwerker/docker"
      version = "~> 3.6"
    }
  }
}

# Talks to your local Docker daemon. Override with
# `docker_host = "npipe:////.//pipe//docker_engine"` on Windows if needed.
provider "docker" {
  host = var.docker_host
}
