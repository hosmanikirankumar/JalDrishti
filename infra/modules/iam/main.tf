locals {
  service_accounts = [
    "sa-ingestion",
    "sa-spark-processing",
    "sa-agent-orchestrator",
    "sa-agent-forecasting",
    "sa-agent-anomaly",
    "sa-agent-advisory",
    "sa-agent-allocation",
    "sa-agent-vision"
  ]
}

# 1. Create the Service Accounts
resource "google_service_account" "agents" {
  for_each     = toset(local.service_accounts)
  account_id   = each.key
  display_name = "JalDrishti ${each.key} Service Account"
  project      = var.project_id
}

# Helper local map to get service account emails
locals {
  emails = { for k, v in google_service_account.agents : k => v.email }
}

# 2. Project-level bindings (BigQuery Job User & Vertex AI User)

# BigQuery Job User (required for running queries)
resource "google_project_iam_member" "bq_job_users" {
  for_each = toset([
    "sa-ingestion",
    "sa-spark-processing",
    "sa-agent-forecasting",
    "sa-agent-anomaly",
    "sa-agent-advisory",
    "sa-agent-allocation",
    "sa-agent-vision"
  ])
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${local.emails[each.key]}"
}

# Vertex AI User (for ML prediction & vision)
resource "google_project_iam_member" "vertex_users" {
  for_each = toset([
    "sa-agent-forecasting",
    "sa-agent-vision"
  ])
  project = var.project_id
  role    = "roles/aiplatform.user"
  member  = "serviceAccount:${local.emails[each.key]}"
}

# 3. GCS Bucket-level bindings (jaldrishti-raw)

# Storage Object Admin (Ingestion and Processing write objects)
resource "google_storage_bucket_iam_member" "gcs_admins" {
  for_each = toset([
    "sa-ingestion",
    "sa-spark-processing"
  ])
  bucket = var.bucket_name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${local.emails[each.key]}"
}

# Storage Object Viewer (Vision agent reads uploaded photos)
resource "google_storage_bucket_iam_member" "gcs_viewers" {
  bucket = var.bucket_name
  role   = "roles/storage.objectViewer"
  member = "serviceAccount:${local.emails["sa-agent-vision"]}"
}

# 4. BigQuery Dataset-level bindings (jaldrishti)

# BigQuery Data Editor (Ingestion, Processing, Advisory, Allocation, Vision write/modify tables)
resource "google_bigquery_dataset_iam_member" "bq_editors" {
  for_each = toset([
    "sa-ingestion",
    "sa-spark-processing",
    "sa-agent-advisory",
    "sa-agent-allocation",
    "sa-agent-vision"
  ])
  dataset_id = var.dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${local.emails[each.key]}"
  project    = var.project_id
}

# BigQuery Data Viewer (Forecasting and Anomaly read tables/views)
resource "google_bigquery_dataset_iam_member" "bq_viewers" {
  for_each = toset([
    "sa-agent-forecasting",
    "sa-agent-anomaly"
  ])
  dataset_id = var.dataset_id
  role       = "roles/bigquery.dataViewer"
  member     = "serviceAccount:${local.emails[each.key]}"
  project    = var.project_id
}
