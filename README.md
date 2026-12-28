# iac-shared-workflows

**Comment `/plan`, read the reply, comment `/apply`.** Two reusable GitHub Actions workflows run [OpenTofu](https://opentofu.org/) or [Terraform](https://developer.hashicorp.com/terraform) from your pull request, with no server to host.

- **A changed plan stops the apply.** It plans again, and goes ahead only if the changes still match the ones you read.
- **One apply at a time.** Applies to the same folder queue up and take the state lock.
- **No stored Google Cloud key.** Signing in there is optional, and uses a short-lived token through [a small trust module](modules/gcp-trust).
- **Separate identities.** On Google Cloud, a plan can't read the admin key.

**The hard part: a plan runs code nobody has approved yet.** So that code gets its own job, and [its GitHub token can't write](docs/design.md#2-split-each-command-into-three-jobs) to the repo or the pull request. It can still read the state and a read-only key, so **read the diff before you comment `/plan`**.

It's built for a repo with one owner. Only that person's comments count, so it doesn't suit a team.

## What it looks like

This is a real change from my private `iac-infra` repo, which manages my GitHub repos. I commented `/plan github`, where `github` names one folder of code. The reply, shortened:

```diff
Plan: github @ c01d2c9
12 to add, 11 to change, 1 to destroy.

  # module.repo["agent-safeguards-archive"].github_repository_ruleset.tags[0] will be destroyed
-   resource "github_repository_ruleset" "tags" {
-       enforcement = "active" -> null
-       name        = "protect-version-tags" -> null
    }

  # module.repo["iac-shared-workflows"].github_repository_ruleset.tags[0] will be created
+   resource "github_repository_ruleset" "tags" {
+       enforcement = "active"
+       name        = "protect-version-tags"
    }

To apply this exact plan, comment:

/apply github c01d2c9… 4e179dc…
```

I pasted the last line back as a comment:

```text
🟢 Applied: github @ c01d2c9
12 added, 11 changed, 1 destroyed. A fresh plan shows no changes.
Merge this pull request now.
```

## How it works

![You comment /plan, read the reply, approve and comment the /apply line. The apply workflow checks the pull request, plans again and compares fingerprints before it applies. Then it plans a third time, and you merge.](docs/images/plan-to-apply.svg)

The fingerprint is the second code in the `/apply` line.

## Architecture

![Your comment starts iac.yml in your repo, which calls plan.yml or apply.yml here. Each has a gate job, a run job and a report job. The run job can sign in to Google Cloud as a plan identity or an apply identity. The report job replies on the pull request.](docs/images/architecture.svg)

The design shows [what each job can touch](docs/design.md#2-split-each-command-into-three-jobs) and [how a run signs in](docs/design.md#google-cloud-access).

## Start here

**Open [Set up a repo](docs/setup.md).** It ends with your first `/plan` reply. You need a repo on a personal account, and GitHub Pro if the repo is private.

## Learn more

- [Google Cloud](docs/google-cloud.md): sign in, and load API keys for the services you manage
- [Design](docs/design.md): the decisions, and why not a tool like Atlantis
- [Threat model](docs/threat-model.md): what can go wrong and what stops it
- [Verification](docs/verification.md): what's tested, and what isn't
- [Troubleshooting](docs/troubleshooting.md): what each reply means
- [Changelog](CHANGELOG.md): what each release changes

To work on this repo, [activate mise](https://mise.jdx.dev/getting-started.html), run `mise install` once, then run `mise run check` before you push.

[MIT](LICENSE)
