mock_provider "google" {
  # The provider checks this format, which a random mocked value does not have.
  mock_resource "google_service_account" {
    defaults = { name = "projects/example-project/serviceAccounts/mock-account@example-project.iam.gserviceaccount.com" }
  }
}

variables {
  project_id = "example-project"
  owner_id   = "1234567"
  targets = {
    github                     = { repository_id = "111" }
    "a-target-of-24-character" = { repository_id = "222" }
  }
}

run "conditions" {
  command = plan

  assert {
    condition     = google_iam_workload_identity_pool_provider.github["plan"].attribute_condition == <<-EOT
      assertion.repository_owner_id == '1234567' &&
      assertion.job_workflow_ref.split('@')[0] == 'kinskiwu/iac-shared-workflows/.github/workflows/plan.yml' &&
      assertion.ref == 'refs/heads/main' &&
      (assertion.event_name == 'schedule' ||
       (assertion.event_name == 'issue_comment' && assertion.actor_id == '1234567')) &&
      assertion.run_attempt == '1'
    EOT
    error_message = "The plan pool trusts the wrong runs."
  }

  assert {
    condition     = google_iam_workload_identity_pool_provider.github["apply"].attribute_condition == <<-EOT
      assertion.repository_owner_id == '1234567' &&
      assertion.job_workflow_ref.split('@')[0] == 'kinskiwu/iac-shared-workflows/.github/workflows/apply.yml' &&
      assertion.ref == 'refs/heads/main' &&
      assertion.event_name == 'issue_comment' &&
      assertion.actor_id == '1234567' &&
      assertion.run_attempt == '1'
    EOT
    error_message = "The apply pool trusts the wrong runs."
  }

  assert {
    condition = alltrue([
      for role, provider in google_iam_workload_identity_pool_provider.github :
      google_iam_workload_identity_pool.github[role].workload_identity_pool_id == "github-${role}" &&
      provider.workload_identity_pool_id == "github-${role}" &&
      google_iam_workload_identity_pool.github[role].project == "example-project" &&
      provider.project == "example-project" &&
      provider.workload_identity_pool_provider_id == "github" &&
      provider.oidc[0].issuer_uri == "https://token.actions.githubusercontent.com" &&
      provider.attribute_mapping == tomap({
        "google.subject"                = "assertion.sub"
        "attribute.target"              = "assertion.repository_id + ':' + assertion.environment"
        "attribute.repository_owner_id" = "assertion.repository_owner_id"
        "attribute.job_workflow_ref"    = "assertion.job_workflow_ref"
        "attribute.ref"                 = "assertion.ref"
        "attribute.event_name"          = "assertion.event_name"
        "attribute.actor_id"            = "assertion.actor_id"
        "attribute.run_attempt"         = "assertion.run_attempt"
      })
    ])
    error_message = "A pool or provider has the wrong name, issuer or mapping."
  }
}

run "conditions_use_the_given_workflows_repository" {
  command = plan

  variables {
    workflows_repository = "octo-org/workflows"
  }

  assert {
    condition = alltrue([
      for role, provider in google_iam_workload_identity_pool_provider.github :
      strcontains(provider.attribute_condition, "== 'octo-org/workflows/.github/workflows/${role}.yml' &&")
    ])
    error_message = "A condition ignores workflows_repository."
  }
}

run "bindings" {
  override_resource {
    target = google_iam_workload_identity_pool_provider.github["plan"]
    values = { name = "projects/9/locations/global/workloadIdentityPools/github-plan/providers/github" }
  }

  override_resource {
    target = google_iam_workload_identity_pool_provider.github["apply"]
    values = { name = "projects/9/locations/global/workloadIdentityPools/github-apply/providers/github" }
  }

  override_resource {
    target = google_iam_workload_identity_pool.github["plan"]
    values = { name = "projects/9/locations/global/workloadIdentityPools/github-plan" }
  }

  override_resource {
    target = google_iam_workload_identity_pool.github["apply"]
    values = { name = "projects/9/locations/global/workloadIdentityPools/github-apply" }
  }

  override_resource {
    target = google_service_account.target["github-plan"]
    values = {
      name  = "projects/example-project/serviceAccounts/github-plan@example-project.iam.gserviceaccount.com"
      email = "github-plan@example-project.iam.gserviceaccount.com"
    }
  }

  override_resource {
    target = google_service_account.target["github-apply"]
    values = {
      name  = "projects/example-project/serviceAccounts/github-apply@example-project.iam.gserviceaccount.com"
      email = "github-apply@example-project.iam.gserviceaccount.com"
    }
  }

  override_resource {
    target = google_service_account.target["a-target-of-24-character-plan"]
    values = {
      name  = "projects/example-project/serviceAccounts/a-target-of-24-character-plan@example-project.iam.gserviceaccount.com"
      email = "a-target-of-24-character-plan@example-project.iam.gserviceaccount.com"
    }
  }

  override_resource {
    target = google_service_account.target["a-target-of-24-character-apply"]
    values = {
      name  = "projects/example-project/serviceAccounts/a-target-of-24-character-apply@example-project.iam.gserviceaccount.com"
      email = "a-target-of-24-character-apply@example-project.iam.gserviceaccount.com"
    }
  }

  assert {
    condition = { for account, binding in google_service_account_iam_binding.target : account => binding.members } == {
      "github-plan" = toset([
        "principalSet://iam.googleapis.com/projects/9/locations/global/workloadIdentityPools/github-plan/attribute.target/111:github-plan",
      ])
      "github-apply" = toset([
        "principalSet://iam.googleapis.com/projects/9/locations/global/workloadIdentityPools/github-apply/attribute.target/111:github",
      ])
      "a-target-of-24-character-plan" = toset([
        "principalSet://iam.googleapis.com/projects/9/locations/global/workloadIdentityPools/github-plan/attribute.target/222:a-target-of-24-character-plan",
      ])
      "a-target-of-24-character-apply" = toset([
        "principalSet://iam.googleapis.com/projects/9/locations/global/workloadIdentityPools/github-apply/attribute.target/222:a-target-of-24-character",
      ])
    }
    error_message = "An account has the wrong members."
  }

  assert {
    condition = alltrue([
      for account, binding in google_service_account_iam_binding.target :
      binding.role == "roles/iam.workloadIdentityUser" &&
      binding.service_account_id == google_service_account.target[account].name &&
      google_service_account.target[account].account_id == account &&
      google_service_account.target[account].project == "example-project"
    ])
    error_message = "A binding has the wrong role or sits on the wrong account."
  }

  assert {
    condition = output.service_accounts.github == {
      plan  = "github-plan@example-project.iam.gserviceaccount.com"
      apply = "github-apply@example-project.iam.gserviceaccount.com"
    }
    error_message = "The service_accounts output is wrong."
  }

  assert {
    condition = output.workload_identity_providers == {
      plan  = "projects/9/locations/global/workloadIdentityPools/github-plan/providers/github"
      apply = "projects/9/locations/global/workloadIdentityPools/github-apply/providers/github"
    }
    error_message = "The workload_identity_providers output is wrong."
  }
}

run "inputs_refuse_a_login_as_owner_id" {
  command = plan

  variables {
    owner_id = "octocat"
  }

  expect_failures = [var.owner_id]
}

run "inputs_refuse_an_uppercase_target" {
  command = plan

  variables {
    targets = { GitHub = { repository_id = "111" } }
  }

  expect_failures = [var.targets]
}

run "inputs_refuse_a_25_character_target" {
  command = plan

  variables {
    targets = { "a-target-of-25-characters" = { repository_id = "111" } }
  }

  expect_failures = [var.targets]
}

run "inputs_refuse_a_non_numeric_repository_id" {
  command = plan

  variables {
    targets = { github = { repository_id = "octocat/infra" } }
  }

  expect_failures = [var.targets]
}

run "inputs_refuse_a_quote_in_owner_id" {
  command = plan

  variables {
    owner_id = "1' || true || '1"
  }

  expect_failures = [var.owner_id]
}

run "inputs_refuse_a_quote_in_repository_id" {
  command = plan

  variables {
    targets = { github = { repository_id = "1' || true || '1" } }
  }

  expect_failures = [var.targets]
}

run "inputs_refuse_a_quote_as_workflows_repository" {
  command = plan

  variables {
    workflows_repository = "x' || true || 'x"
  }

  expect_failures = [var.workflows_repository]
}

run "inputs_refuse_a_quote_inside_workflows_repository" {
  command = plan

  variables {
    workflows_repository = "a/b' || true || 'a/b"
  }

  expect_failures = [var.workflows_repository]
}
