output "workload_identity_providers" {
  description = "The full provider name to sign in with, for plan and for apply."
  value       = { for role, provider in google_iam_workload_identity_pool_provider.github : role => provider.name }
}

output "service_accounts" {
  description = "The plan and apply service account emails of each target."
  value = {
    for target in keys(var.targets) : target => {
      plan  = google_service_account.target["${target}-plan"].email
      apply = google_service_account.target["${target}-apply"].email
    }
  }
}
