output "bucket_name" {
  value       = google_storage_bucket.raw_landing_zone.name
  description = "The name of the GCS bucket"
}

output "bucket_url" {
  value       = google_storage_bucket.raw_landing_zone.url
  description = "The base URL of the GCS bucket"
}
