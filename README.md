# iac-shared-workflows

Plan and apply [OpenTofu](https://opentofu.org/) or [Terraform](https://developer.hashicorp.com/terraform) from pull request comments, with GitHub Actions and nothing else to run.

Comment `/plan` and one reusable workflow replies with the plan. Comment `/apply` and the other applies it, but only if the changes still match the ones you reviewed. Applies to one target queue up and take the state lock, so two can't run at once.

They're built for a repo with one owner. Only that person's comments count, so they don't suit a team.

## What it looks like

Comment `/plan alpha`, where `alpha` is the name you give one folder of code. You get a reply like this:

```text
Plan: alpha @ 3f2a1c9
3 to add, 0 to change, 0 to destroy.

<plan text, collapsed>

To apply this exact plan, comment:

/apply alpha 3f2a1c9d0b6e4a8f7c215d9e3b0a6f4c8d2e1b7a 4d370c49b4b7ff0c
```

Paste the last line back as a new comment to apply it. The two codes are the commit and [the fingerprint](docs/design.md#fingerprint), a hash of the changes.

## How it's built

![Your comment starts iac.yml in your repo, which calls plan.yml or apply.yml here. Each has a gate job, a run job and a report job. The run job can sign in to Google Cloud as a plan identity or an apply identity. The report job replies on the pull request.](docs/images/architecture.svg)

**The hard part: a plan runs code nobody has approved yet.** So that code gets its own job, and [its GitHub token can't write](docs/design.md#2-split-each-command-into-three-jobs) to the repo or the pull request. It can still read the state and a read-only key, so reading the diff first is the real control.

## How a change moves

![You comment /plan, read the reply, approve and comment the /apply line. The apply workflow checks the pull request, plans again and compares fingerprints before it applies. Then it plans a third time, and you merge.](docs/images/plan-to-apply.svg)

The yellow boxes are you. If you opened the pull request, your `/apply` comment counts as the approval.

## Why not Atlantis or OpenTaco

[Atlantis](https://www.runatlantis.io/) is a server to run and patch, and it usually holds credentials to your infrastructure. [OpenTaco](https://docs.opentaco.dev/self-hosting/docker-compose.md) needs several services and databases. In its mode without them, a clashing apply fails instead of waiting its turn.

GitHub Actions already has the parts I needed: the pull request, a queue and a short-lived identity for each run. The choice has two costs. Atlantis and OpenTaco lock a target for one pull request, and mine doesn't. Every bug and security fix is also mine to make. [The full comparison](docs/design.md#why-not-an-existing-tool) covers more options.

## Under the hood

- **No stored Google Cloud key.** Each run signs in with a short-lived token, and [a small module](modules/gcp-trust) decides which runs get in.
- **Least privilege.** Plan and apply are different identities, and [only an apply can read the admin key](docs/design.md#who-can-reach-what).
- **Apply before merge.** A failed apply gets fixed on the same pull request.
- **Tested.** CI plans and applies test fixtures with both tools, and live runs cover the sign-in. [What isn't proven](docs/verification.md#not-proven) is listed too.

## Before you use it

- **Read the diff before you comment `/plan`.** Its code runs at once.
- **Give bots and coding agents their own GitHub App.** A comment made with your login or token counts as yours.
- **Set up a remote state backend** before you manage anything real. Nothing is kept between runs.
- **Keep private data out of plans on a public repo.** The plan text is public.
- **Check any cloud that already trusts your repo's GitHub tokens.** Pull request code can request one.

[Who can run the workflows](docs/threat-model.md#who-can-run-the-workflows) lists the gaps.

## Start here

You need a repo on a personal account, and GitHub Pro if the repo is private.

**Your first step: open [Set up a repo](docs/setup.md).** It ends with your first `/plan` reply.

| Comment | What it does |
|---|---|
| `/plan` | Plans every target |
| `/plan <target>` | Plans one target |
| `/apply <target> <commit> <fingerprint>` | Applies one target, if the changes still match |

Put the command first, in lowercase, in a new comment. Edited comments don't count.

- **Merge as soon as you see `Applied`.** Until then, your default branch doesn't match what's live.
- **Finish one pull request before you plan the next.** Nothing locks a target between them.

If you get no reply, or one you didn't expect, see [troubleshooting](docs/troubleshooting.md).

## Learn more

- [Google Cloud](docs/google-cloud.md): sign in with no stored key, and load vendor keys
- [Design](docs/design.md): how it works and the decisions behind it
- [Verification](docs/verification.md): what's tested, how, and what isn't
- [Threat model](docs/threat-model.md): what can go wrong and what stops it
- [Changelog](CHANGELOG.md): what each release changes

To work on this repo, [activate mise](https://mise.jdx.dev/getting-started.html), run `mise install` once, then run `mise run check` before you push.

## License

[MIT](LICENSE)
