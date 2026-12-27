# Run plan and apply on Google Cloud

By the end, `/plan` signs in to Google Cloud and reads its vendor keys from Secret Manager.

**This setup planned and applied in one real project.** The weekly check has not run on its schedule yet. The [live tests](verification.md#live-tests) show each result.

## Before you start

**`/plan` runs pull request code with the plan identity and the plan secret, before any approval.**

- Give the plan account read-only access.
- Give it its own read-only vendor credential.
- Keep write-capable credentials out of the state, because a plan can read it.
- Read the diff before you comment.

## You need

- A repo that is [set up](setup.md), with `main` as its default branch. Google accepts runs on `main` only.
- [OpenTofu](https://opentofu.org/) or [Terraform](https://developer.hashicorp.com/terraform) 1.13 or later, `gcloud`, `gh` and `jq`.
- A Google Cloud billing account.
- The commit SHA of the [v0.2.0 tag](setup.md#4-add-the-workflow) or a later one.

The examples use one target, `github`, which manages GitHub settings in the folder `github/`. Its keys come from two GitHub Apps: a read-only one for plan, and another for apply.

## 1. Create the project

**Pick a project ID and create the project.** The ID has 6 to 30 characters and [cannot be changed](https://docs.cloud.google.com/resource-manager/docs/creating-managing-projects).

```bash
gcloud projects create <project id>
```

```bash
gcloud billing accounts list
```

```bash
gcloud billing projects link <project id> --billing-account=<account id>
```

```bash
gcloud services enable iam.googleapis.com cloudresourcemanager.googleapis.com iamcredentials.googleapis.com sts.googleapis.com secretmanager.googleapis.com storage.googleapis.com --project=<project id>
```

**Expected result:** each command ends without an error.

The [free tier](https://docs.cloud.google.com/free/docs/free-cloud-features) covers 6 active secret versions, which is three targets with one version in each secret. Destroy old versions to stay within it. A [budget alert](https://docs.cloud.google.com/billing/docs/how-to/budgets) warns you about costs, but does not stop them.

## 2. Apply the trust root

The trust root is a small folder of code. It decides which runs get your cloud, and creates each target's state bucket and two secrets. [A picture](design.md#who-can-reach-what) shows how the parts connect.

**Apply this root by hand. Never apply it from these workflows.**

**Create a bucket for its own state.** No workflow account gets a role on it.

```bash
gcloud storage buckets create gs://<project id>-trust-state --project=<project id> --location=us-central1 --uniform-bucket-level-access --public-access-prevention
```

```bash
gcloud storage buckets update gs://<project id>-trust-state --versioning
```

**Save this as `gcp/trust/main.tf`.** Fill in the values in `<>`.

```hcl
terraform {
  required_version = ">= 1.13"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 8.0"
    }
  }

  backend "gcs" {
    bucket = "<project id>-trust-state"
  }
}

locals {
  project_id = "<project id>"

  targets = {
    github = { repository_id = "<numeric GitHub ID of the repo>" }
  }

  accounts = merge(
    { for target in keys(local.targets) : "${target}-plan" => { target = target, role = "plan", state_role = "roles/storage.objectViewer" } },
    { for target in keys(local.targets) : "${target}-apply" => { target = target, role = "apply", state_role = "roles/storage.objectUser" } },
  )

  members = {
    for name, account in local.accounts :
    name => "serviceAccount:${module.gcp_trust.service_accounts[account.target][account.role]}"
  }
}

module "gcp_trust" {
  source = "git::https://github.com/kinskiwu/iac-shared-workflows.git//modules/gcp-trust?ref=<commit SHA>"

  project_id = local.project_id
  owner_id   = "<numeric GitHub ID of the owner>"
  targets    = local.targets
}

resource "google_storage_bucket" "state" {
  for_each = local.targets

  project                     = local.project_id
  name                        = "${local.project_id}-${each.key}-state"
  location                    = "us-central1"
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"

  versioning {
    enabled = true
  }
}

resource "google_storage_bucket_iam_member" "state" {
  for_each = local.accounts

  bucket = google_storage_bucket.state[each.value.target].name
  role   = each.value.state_role
  member = local.members[each.key]
}

resource "google_secret_manager_secret" "vendor" {
  for_each = local.accounts

  project   = local.project_id
  secret_id = each.key

  replication {
    auto {}
  }
}

resource "google_secret_manager_secret_iam_member" "vendor" {
  for_each = local.accounts

  project   = local.project_id
  secret_id = google_secret_manager_secret.vendor[each.key].secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = local.members[each.key]
}

output "workload_identity_providers" {
  value = module.gcp_trust.workload_identity_providers
}

output "service_accounts" {
  value = module.gcp_trust.service_accounts
}
```

**Find the two GitHub IDs.**

```bash
gh api users/<owner> --jq .id
```

```bash
gh api repos/<owner>/<repo> --jq .id
```

**Sign in with your own login, then apply.**

```bash
gcloud auth application-default login
```

```bash
tofu -chdir=gcp/trust init
```

```bash
tofu -chdir=gcp/trust apply
```

**Expected result:** the outputs list two provider names and each target's two service accounts.

**Commit the folder, with its `.terraform.lock.hcl`.**

Each target's accounts get these roles:

| Account | On the state bucket | On its own secret |
|---|---|---|
| `<target>-plan` | [`roles/storage.objectViewer`](https://docs.cloud.google.com/storage/docs/access-control/iam-roles) | [`roles/secretmanager.secretAccessor`](https://docs.cloud.google.com/secret-manager/docs/access-control) |
| `<target>-apply` | `roles/storage.objectUser` | `roles/secretmanager.secretAccessor` |

`objectUser` was enough for real applies, although OpenTofu's docs [ask for Storage Object Admin](https://opentofu.org/docs/language/settings/backends/gcs/).

If a target manages Google Cloud resources, grant those roles here too. Give its plan account read roles only.

**Give no target account a role that changes IAM, the trust pools or the trust state.**

## 3. Store the two secrets

A secret holds one JSON object. Each name becomes an environment variable for the run.

**Create the two GitHub Apps.**

1. [Register each App](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/registering-a-github-app) on your account. Give the plan App read-only permissions. Give the apply App write access to what the target manages, and nothing else.
2. [Generate a private key](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/managing-private-keys-for-github-apps) for each App, and note its App ID.
3. [Install both](https://docs.github.com/en/apps/using-github-apps/installing-your-own-github-app) on your account.

**Find each App's installation ID.** Open https://github.com/settings/installations. Select **Configure** beside the App. The ID is the number at the end of the page's address.

**Add the plan App's keys.** The command asks for the installation ID. `jq` builds the JSON, so the private key needs no editing.

```bash
( printf 'Installation ID: ' && read -r installation && [[ $installation =~ ^[0-9]+$ ]] && payload=$(jq -n --arg id <app id> --arg installation "$installation" --rawfile key <key.pem> '{GITHUB_APP_ID: $id, GITHUB_APP_INSTALLATION_ID: $installation, GITHUB_APP_PEM_FILE: $key}') && printf '%s' "$payload" | gcloud secrets versions add github-plan --data-file=- --project=<project id> )
```

**Add the apply App's keys** the same way, to `github-apply`.

**Expected result:** `gcloud` [reports a new version](https://docs.cloud.google.com/secret-manager/docs/add-secret-version) each time.

**If it ends with no message:** the ID wasn't a number, and nothing was stored. Run it again.

**Delete both downloaded key files from your computer.** GitHub can issue a new key if you need one.

**Point the provider at these variables.** The empty `app_auth` block makes the GitHub provider [read them](https://github.com/integrations/terraform-provider-github/blob/v6.13.0/docs/index.md).

```hcl
provider "github" {
  owner = "<owner>"
  app_auth {}
}
```

Follow these rules for every secret:

- **Keep public names such as `GITHUB_OWNER` out.** Every value is masked, and GitHub withholds a plan text that holds one.
- **Store a JSON value on one line.** The runner [masks each line](https://github.com/actions/runner/blob/main/src/Runner.Worker/ActionCommandManager.cs), so a line such as `{` withholds every plan text.
- **Expect some values to show.** A value with a quote or a backslash can slip past the mask. So can one that is split, hashed or re-encoded.
- **Use allowed names only.** A name holds letters, digits and `_`, and does not start with a digit.
- **Avoid reserved names.** `PATH`, `HOME`, `BASH_ENV`, `ENV` and `NODE_OPTIONS` are refused. So are names that start with `LD_`, `RUNNER_`, `ACTIONS_`, `GOOGLE_` or `CLOUDSDK_`.

## 4. Give the target its state bucket

**Add this to `github/`.**

```hcl
terraform {
  backend "gcs" {
    bucket = "<project id>-github-state"
  }
}
```

**Run `init` once with your own login, before the first `/plan`.**

```bash
tofu -chdir=github init
```

**Expected result:** `init` ends without an error, and the bucket holds `default.tfstate`.

With no state yet, `init` locks the bucket and writes an empty state. [OpenTofu](https://github.com/opentofu/opentofu/blob/v1.13.13/internal/backend/remote-state/gcs/backend_state.go) and [Terraform](https://github.com/hashicorp/terraform/blob/v1.17.3/internal/backend/remote-state/gcs/backend_state.go) both do this. The plan account cannot write.

**Commit `.terraform.lock.hcl`.**

The sign-in [writes a `gha-creds-*.json` file](https://github.com/google-github-actions/auth/blob/v3.1.0/README.md) into the checkout.

**If your code hashes or packages the repository's top folder, exclude `gha-creds-*.json`.** Otherwise every apply stops as stale.

## 5. Add the inputs to your caller

Each workflow takes three optional inputs:

| Input | Value |
|---|---|
| `workload_identity_provider` | The `plan` or `apply` name from the `workload_identity_providers` output |
| `service_account` | The target's `plan` or `apply` email from the `service_accounts` output |
| `secret` | `projects/<project id>/secrets/<target>-plan/versions/latest`, or `<target>-apply` |

**Replace `.github/workflows/iac.yml` with this.** Fill in the values in `<>`. [Check the commit you pin](setup.md#check-the-pinned-commit), then merge the file into `main`.

```yaml
name: iac

on:
  issue_comment: # zizmor: ignore[dangerous-triggers] each called workflow's gate job checks the commenter
    types: [created]
  schedule:
    - cron: "23 6 * * 1" # Mondays, 06:23 UTC

permissions: {}

# No concurrency here: a stranger's comment could then cancel or displace the owner's run.
jobs:
  plan:
    name: plan
    if: github.event_name == 'schedule' || (github.event.issue.pull_request && startsWith(github.event.comment.body, '/plan'))
    strategy:
      fail-fast: false
      matrix:
        target: [github]
    permissions:
      contents: read # check out the planned commit
      id-token: write # token for the plan identity
      pull-requests: write # post the reply
    uses: kinskiwu/iac-shared-workflows/.github/workflows/plan.yml@<commit sha> # v0.2.0
    with:
      target: ${{ matrix.target }}
      root: ${{ matrix.target }}
      workload_identity_provider: projects/<project number>/locations/global/workloadIdentityPools/github-plan/providers/github
      service_account: ${{ matrix.target }}-plan@<project id>.iam.gserviceaccount.com
      secret: projects/<project id>/secrets/${{ matrix.target }}-plan/versions/latest

  apply:
    name: apply
    if: github.event.issue.pull_request && startsWith(github.event.comment.body, '/apply')
    strategy:
      # One target's failure must not cancel another target in the middle of an apply.
      fail-fast: false
      matrix:
        target: [github]
    permissions:
      contents: read # check out the reviewed commit
      id-token: write # token for the apply identity
      pull-requests: write # post the reply
    uses: kinskiwu/iac-shared-workflows/.github/workflows/apply.yml@<commit sha> # v0.2.0
    with:
      target: ${{ matrix.target }}
      root: ${{ matrix.target }}
      workload_identity_provider: projects/<project number>/locations/global/workloadIdentityPools/github-apply/providers/github
      service_account: ${{ matrix.target }}-apply@<project id>.iam.gserviceaccount.com
      secret: projects/<project id>/secrets/${{ matrix.target }}-apply/versions/latest
```

The pool names hold the project number, not its ID. Keep the two [environments](setup.md#2-create-two-environments-per-target) for each target, because Google matches their names.

If your repository allows only selected actions, [its Actions settings](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository) must allow these workflows and the actions they use.

## Check it

**Open a pull request that changes `github/`, then comment `/plan github`.**

**Expected result:** an eyes reaction, then a reply with the plan.

**If the run fails instead:**

| The log shows | Cause | Fix |
|---|---|---|
| `writing "gs://…/default.tflock" failed` | The state does not exist, and the plan account cannot create it | Run step 4's `init` |
| `The secret … could not be read` | The name is wrong, the secret has no version, or the account lacks the role | Compare the `secret` input with steps 2 and 3 |
| `must hold one JSON object of non-empty strings` | The payload has another shape | Add a new version as step 3 shows |
| `holds a name that is not allowed` | A name is reserved or malformed | Rename it, then add a new version |
| `failed to create OAuth token from GitHub App`, with `Not Found` | The secret likely holds a wrong installation ID | Add a new version as step 3 shows |

## The weekly check

The `schedule` in the caller plans each target on `main`. **It fails with `Drift: <target> has changes`** when live settings differ from the code.

- **It runs whatever is on `main`, with the plan identity and no comment.** Read [the gap this leaves](threat-model.md#who-can-run-the-workflows) if `main` needs no approval.
- GitHub [notifies whoever last changed the `cron` line](https://docs.github.com/en/actions/concepts/workflows-and-actions/notifications-for-workflow-runs).
- Do not re-run a failed check. The trust conditions refuse a re-run, though [that test is open](verification.md#not-proven). Comment `/plan` on a pull request, or wait a week.
- In a public repo, GitHub [disables a schedule](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) after 60 days without activity.

## Add a target

1. Add one entry to `targets` in `gcp/trust/main.tf`, then apply it.
2. Create its two environments, its two secret versions and its state.
3. Add its name to both matrices in `iac.yml`.

## What you learned

- Google decides which workflow, branch, event and person get an account.
- The plan account reads, and only the apply account writes.
- The trust root stays in your hands.

Next: read the [threat model](threat-model.md).
