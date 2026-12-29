# iac-shared-workflows

**Apply only the changes you reviewed.**

Two reusable GitHub Actions workflows run OpenTofu or Terraform from pull request comments. Paste the `/apply` line from a `/plan` reply, and a fresh plan must make the same changes. There is no server to host.

## How it works

Only the repo owner's comments count.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/plan-and-apply-dark.gif">
  <img src="docs/images/plan-and-apply-light.gif" width="880" alt="Illustration of one plan and one apply. You comment /plan, the gate job checks the comment, the run job plans with the branch's code, and the report job replies with the plan and its fingerprint. You read the plan, approve it and comment /apply. The gate job checks the approval, and the run job plans again. If the fingerprints match, it applies, then plans again. The report job replies, and you merge.">
</picture>

**Read the diff before you comment `/plan`.** Planning runs [the branch's code](docs/threat-model.md#pull-request-code), with any credentials you gave it, before approval.

## Architecture

- **The job that runs the branch's code has no GitHub write token.** One job for everything would put one beside that code.
- **No plan file is stored.** A saved plan could leak secrets or be forged. Your comment carries the commit and a fingerprint, a short hash of the changes.
- **The fingerprint covers [only what changes](docs/threat-model.md#the-fingerprint).** A hash of the whole plan would fail when two sign-ins read an unchanged setting differently.
- **You apply before you merge.** A failed apply can be fixed on the same branch.
- **Plan and apply are separate files, not one with a mode input.** If you use Google Cloud, each can have its own identity.
- **Applies to one target, a folder of code, wait in a queue.** GitHub's default keeps one waiting and drops the rest.

The [design](docs/design.md) has the full reasoning, and why not Atlantis.

## Start here

**[Set up a repo](docs/setup.md)** takes a tool pin, a branch rule, one caller file and two GitHub environments per target.

It fits personal repos. Teams need to [adapt the checks](docs/design.md#who-may-apply).

## Learn more

- [Demo](https://github.com/kinskiwu/iac-infra-demo): how I run my own infrastructure on these workflows
- [Google Cloud](docs/google-cloud.md): sign in without stored keys
- [Threat model](docs/threat-model.md): what can go wrong, and what stops it
- [Verification](docs/verification.md): what's proven, and what isn't
- [Adding another IaC tool](docs/design.md#adding-another-iac-tool): what carries over, and what doesn't
- [Troubleshooting](docs/troubleshooting.md): what each reply means
- [Changelog](CHANGELOG.md): what each release changes

To contribute, [activate mise](https://mise.jdx.dev/getting-started.html), run `mise install`, then `mise run check` before pushing.

[MIT](LICENSE). Terraform is a trademark of HashiCorp. This project isn't affiliated with HashiCorp or OpenTofu.
