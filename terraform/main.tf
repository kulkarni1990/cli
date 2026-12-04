locals {
  app_dir = abspath("${path.module}/..")

  # Rebuild the image whenever app code, dependencies or the Dockerfile change.
  source_files = concat(
    tolist(fileset(local.app_dir, "app/**")),
    ["Dockerfile", "requirements.txt"],
  )
  source_hash = sha1(join("", [for f in sort(local.source_files) : filesha1("${local.app_dir}/${f}")]))

  env = concat(
    [
      "ANTHROPIC_API_KEY=${var.anthropic_api_key}",
      "CLAUDE_MODEL=${var.claude_model}",
      "CLAUDE_EFFORT=${var.claude_effort}",
      "CLAUDE_MAX_TOKENS=${var.claude_max_tokens}",
    ],
    var.system_prompt == "" ? [] : ["SYSTEM_PROMPT=${var.system_prompt}"],
  )
}

resource "docker_image" "app" {
  name = "${var.app_name}:${substr(local.source_hash, 0, 12)}"

  build {
    context    = local.app_dir
    dockerfile = "Dockerfile"
  }

  triggers = {
    source_hash = local.source_hash
  }

  keep_locally = true
}

resource "docker_network" "app" {
  name = "${var.app_name}-net"
}

resource "docker_container" "app" {
  name    = var.app_name
  image   = docker_image.app.image_id
  restart = "unless-stopped"
  env     = local.env

  ports {
    internal = 8000
    external = var.host_port
  }

  networks_advanced {
    name = docker_network.app.id
  }

  healthcheck {
    test     = ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/healthz')"]
    interval = "30s"
    timeout  = "5s"
    retries  = 3
  }

  # Conversation memory lives in the container, so run exactly one.
  must_run = true
}
