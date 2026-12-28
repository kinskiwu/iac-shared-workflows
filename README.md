# iac-shared-workflows

Run [OpenTofu](https://opentofu.org/) or [Terraform](https://developer.hashicorp.com/terraform) from pull request comments with two reusable GitHub Actions workflows. There is no server to host.

**Comment `/plan`, review the reply, then paste its `/apply` line.**

## Under the hood

- **A changed plan stops the apply.** A fresh plan must match the changes you reviewed.
- **One apply at a time.** Applies to the same folder queue up and take the state lock.
- **Optional Google Cloud access.** A short-lived token replaces stored keys through the [trust module](modules/gcp-trust).
- **Separate identities.** On Google Cloud, a plan can't read the admin key.

**Read the diff before you comment `/plan`.**

Planning runs pull request code before approval. That code runs in [a separate job without a GitHub write token](docs/design.md#2-split-each-command-into-three-jobs). It can still read the state and the plan credential.

## What it looks like

My private `iac-infra` repo uses these workflows to manage my GitHub repos. I commented `/plan github`, where `github` names a folder of code. The shortened reply:

```diff
Plan: github @ c01d2c9
12 to add, 11 to change, 1 to destroy.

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

**Follow [Set up a repo](docs/setup.md) to get your first `/plan` reply.**

The current setup accepts commands from the repo owner. For teams, adapt command authorization and review checks in your own copy of the workflows. They can accept approved users, [GitHub teams](https://docs.github.com/en/organizations/organizing-members-into-teams/about-teams), or other groups.

If you use Google Cloud, adapt its trust rules too. See [authorization decisions](docs/design.md#who-may-apply).

## Learn more

- [Google Cloud](docs/google-cloud.md): sign in, and load API keys for the services you manage
- [Design](docs/design.md): the decisions, and why not a tool like Atlantis
- [Threat model](docs/threat-model.md): what can go wrong and what stops it
- [Verification](docs/verification.md): what's tested, and what isn't
- [Troubleshooting](docs/troubleshooting.md): what each reply means
- [Changelog](CHANGELOG.md): what each release changes

To work on this repo, [activate mise](https://mise.jdx.dev/getting-started.html) and run `mise install` once. Run `mise run check` before pushing.

[MIT](LICENSE)
