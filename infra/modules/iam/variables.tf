variable "project_id" {
  type        = string
  description = "The GCP Project ID"
}

variable "bucket_name" {
  type        = string
  description = "The GCS raw landing zone bucket name"
}

variable "dataset_id" {
  type        = string
  description = "The BigQuery dataset ID"
}
