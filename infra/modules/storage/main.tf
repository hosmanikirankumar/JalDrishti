resource "google_storage_bucket" "raw_landing_zone" {
  name          = "jaldrishti-raw-${var.project_id}"
  location      = var.region
  project       = var.project_id
  force_destroy = var.environment == "dev" ? true : false

  storage_class = "STANDARD"

  uniform_bucket_level_access = true

  public_access_prevention = "enforced"

  lifecycle_rule {
    condition {
      age = 90 # Transition raw data to nearline storage after 90 days
    }
    action {
      type          = "SetStorageClass"
      storage_class = "NEARLINE"
    }
  }
}
