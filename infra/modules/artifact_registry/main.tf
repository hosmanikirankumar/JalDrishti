resource "google_artifact_registry_repository" "jaldrishti_repo" {
  location      = var.region
  repository_id = "jaldrishti"
  description   = "JalDrishti Docker repository for backend and ingestion containers"
  format        = "DOCKER"
  project       = var.project_id

  docker_config {
    immutable_tags = false
  }
}
