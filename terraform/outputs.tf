output "ui_url" {
  description = "Open this in your browser."
  value       = "http://localhost:${var.host_port}"
}

output "image" {
  value = docker_image.app.name
}

output "container_name" {
  value = docker_container.app.name
}
