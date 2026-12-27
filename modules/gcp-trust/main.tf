locals {
  # One pool per role: a principal identifier names a pool and no provider.
  # https://docs.cloud.google.com/iam/docs/principal-identifiers
  conditions = {
    plan  = <<-EOT
      assertion.repository_owner_id == '${var.owner_id}' &&
      assertion.job_workflow_ref.split('@')[0] == '${var.workflows_repository}/.github/workflows/plan.yml' &&
      assertion.ref == 'refs/heads/main' &&
      (assertion.event_name == 'schedule' ||
       (assertion.event_name == 'issue_comment' && assertion.actor_id == '${var.owner_id}')) &&
      assertion.run_attempt == '1'
    EOT
    apply = <<-EOT
      assertion.repository_owner_id == '${var.owner_id}' &&
      assertion.job_workflow_ref.split('@')[0] == '${var.workflows_repository}/.github/workflows/apply.yml' &&
      assertion.ref == 'refs/heads/main' &&
      assertion.event_name == 'issue_comment' &&
      assertion.actor_id == '${var.owner_id}' &&
      assertion.run_attempt == '1'
    EOT
  }

  # Google asks for a mapping of every claim a condition reads.
  # https://github.com/google-github-actions/auth
  condition_claims = ["repository_owner_id", "job_workflow_ref", "ref", "event_name", "actor_id", "run_attempt"]

  # Keyed by service account ID. The environments are the ones plan.yml and apply.yml name.
  accounts = merge(
    { for target, config in var.targets : "${target}-plan" => { role = "plan", attribute = "${config.repository_id}:${target}-plan" } },
    { for target, config in var.targets : "${target}-apply" => { role = "apply", attribute = "${config.repository_id}:${target}" } },
  )
}

resource "google_iam_workload_identity_pool" "github" {
  for_each = local.conditions

  project                   = var.project_id
  workload_identity_pool_id = "github-${each.key}"
}

resource "google_iam_workload_identity_pool_provider" "github" {
  for_each = local.conditions

  project                            = var.project_id
  workload_identity_pool_id          = google_iam_workload_identity_pool.github[each.key].workload_identity_pool_id
  workload_identity_pool_provider_id = "github"
  attribute_condition                = each.value
  attribute_mapping = merge(
    {
      "google.subject"   = "assertion.sub"
      "attribute.target" = "assertion.repository_id + ':' + assertion.environment"
    },
    { for claim in local.condition_claims : "attribute.${claim}" => "assertion.${claim}" },
  )

  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }
}

resource "google_service_account" "target" {
  for_each = local.accounts

  project    = var.project_id
  account_id = each.key
}

# A binding, not a member: an apply removes others who hold this role without an IAM condition.
resource "google_service_account_iam_binding" "target" {
  for_each = local.accounts

  service_account_id = google_service_account.target[each.key].name
  role               = "roles/iam.workloadIdentityUser"
  members = [
    "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github[each.value.role].name}/attribute.target/${each.value.attribute}",
  ]
}
