output "dataset_id" {
  value       = google_bigquery_dataset.jaldrishti.dataset_id
  description = "The ID of the BigQuery dataset"
}

output "dataset_name" {
  value       = google_bigquery_dataset.jaldrishti.friendly_name
  description = "Friendly name of the dataset"
}
