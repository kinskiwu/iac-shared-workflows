# gcp-trust

This module decides which GitHub runs Google Cloud accepts. [A picture](../../docs/design.md#who-can-reach-what) shows how a run gets in, and the [Google Cloud guide](../../docs/google-cloud.md) shows the whole setup. It creates:

- Pools `github-plan` and `github-apply`, each with one provider named `github`.
- Service accounts `<target>-plan` and `<target>-apply` for each target.
- One `roles/iam.workloadIdentityUser` binding per account.

It grants no other role and creates no key. Grant each account its bucket and secret roles in your own root.

**An apply removes other members that hold that role without an IAM condition.** The module owns the whole role on each account.

[`main.tf`](main.tf) holds the two trust conditions. In one real project, workflows signed in through both pools, and the plan pool refused a `push` run from another branch.

## Who applies it

**A person applies this module by hand. Never apply it from these workflows.** Whoever changes it decides which runs get your cloud.

## You need

- OpenTofu or Terraform 1.13 or later, and `hashicorp/google` 8.0 or later.
- A Google Cloud project with the `cloudresourcemanager`, `iam`, `iamcredentials` and `sts` APIs enabled.

## Example

```hcl
module "gcp_trust" {
  source = "git::https://github.com/kinskiwu/iac-shared-workflows.git//modules/gcp-trust?ref=<commit SHA>"

  project_id = "<project id>"
  owner_id   = "<numeric GitHub ID of the owner>"
  targets = {
    github = { repository_id = "<numeric GitHub ID of the repo>" }
  }
}
```

A target name is the workflows' `target` input. Its repo needs the GitHub environments `<target>-plan` and `<target>`.

Add a second repo as one more `targets` entry. Call the module once per project, because the pool IDs are fixed.

Find the two IDs:

```bash
gh api users/<owner> --jq .id
```

```bash
gh api repos/<owner>/<repo> --jq .id
```

## Inputs

| Input | Meaning |
|---|---|
| `project_id` | The project that holds the pools and service accounts |
| `owner_id` | The owner's numeric GitHub ID |
| `workflows_repository` | The repo that holds the workflows. Default `kinskiwu/iac-shared-workflows` |
| `targets` | A map from target name to `{ repository_id = "<numeric ID>" }` |

A target name is 1 to 24 characters: lowercase letters, digits and inner hyphens, letter first.

## Outputs

| Output | Value |
|---|---|
| `workload_identity_providers` | `{ plan = <provider name>, apply = <provider name> }` |
| `service_accounts` | `{ <target> = { plan = <email>, apply = <email> } }` |

## Deleting a pool

**A deleted pool's ID stays blocked for 30 days.** You cannot create `github-plan` or `github-apply` again in that project until then. You can [undelete a pool](https://docs.cloud.google.com/iam/docs/manage-workload-identity-pools-providers) within those 30 days.
