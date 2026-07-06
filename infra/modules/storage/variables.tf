variable "project_id" {
  type        = string
  description = "The GCP Project ID"
}

variable "region" {
  type        = string
  description = "The region to provision resources in"
  default     = "asia-south1"
}

variable "environment" {
  type        = string
  description = "Environment name (dev, demo, prod)"
  default     = "dev"
}
