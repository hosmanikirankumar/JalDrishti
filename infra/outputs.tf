output "storage_bucket_name" {
  value       = module.storage.bucket_name
  description = "The name of the raw GCS bucket"
}

output "bigquery_dataset_id" {
  value       = module.bigquery.dataset_id
  description = "The BigQuery dataset ID"
}

output "artifact_registry_url" {
  value       = module.artifact_registry.repository_url
  description = "The Docker artifact registry URL"
}

output "service_account_emails" {
  value       = module.iam.service_account_emails
  description = "Scoped service account emails"
}
