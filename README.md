# iac-shared-workflows

**Apply only the changes you reviewed.**

Two reusable GitHub Actions workflows run OpenTofu or Terraform from pull request comments. Paste the `/apply` line from a `/plan` reply, and a fresh plan must make the same changes. There is no server to host.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/plan-and-apply-dark.gif">
  <img src="docs/images/plan-and-apply-light.gif" width="880" alt="Illustration of one plan and one apply. You comment /plan, the gate job checks the comment, the run job plans with the branch's code, and the report job replies with the plan and its fingerprint. You read the plan, approve the commit and comment /apply. The gate job checks the approval, and the run job plans again. If the fingerprints match, it applies and plans once more. The report job replies, and you merge.">
</picture>

**Read the diff before you comment `/plan`.** Planning runs the branch's code, with any credentials you gave it, before approval.

## Architecture

- **The job that runs the branch's code can't write to the pull request.** One job for everything would put a write token beside that code.
- **No plan is stored.** Your comment carries the commit and the fingerprint, so there's no saved plan to leak or forge.
- **The fingerprint covers only what changes.** A hash of the whole plan would fail when two sign-ins read an unchanged setting differently.
- **Plan and apply are separate files, not one with a mode input.** Google Cloud can then tell them apart by path.
- **Applies to one target wait in a queue.** GitHub's default keeps one waiting and drops the rest.

The [design](docs/design.md) has the full reasoning.

## Start here

**[Set up a repo](docs/setup.md)** takes one caller file and two GitHub environments per target.

Only the repo owner's comments count, so it fits personal repos as it is. Teams need to [adapt the checks](docs/design.md#who-may-apply).

## Learn more

- [Google Cloud](docs/google-cloud.md): sign in without stored keys
- [Threat model](docs/threat-model.md): what can go wrong, and what stops it
- [Verification](docs/verification.md): what's proven, and what isn't
- [Adding another IaC tool](docs/design.md#adding-another-iac-tool): what carries over, and what doesn't
- [Troubleshooting](docs/troubleshooting.md): what each reply means
- [Changelog](CHANGELOG.md): what each release changes

To work on this repo, [activate mise](https://mise.jdx.dev/getting-started.html), run `mise install`, and run `mise run check` before pushing.

[MIT](LICENSE). OpenTofu is a trademark of The Linux Foundation, and Terraform is a trademark of HashiCorp. Neither is affiliated with this project.
