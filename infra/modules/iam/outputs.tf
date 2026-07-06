output "service_account_emails" {
  value       = { for k, v in google_service_account.agents : k => v.email }
  description = "Map of service account emails"
}
