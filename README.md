# iac-shared-workflows

Plan and apply [OpenTofu](https://opentofu.org/) or [Terraform](https://developer.hashicorp.com/terraform) from pull request comments, with GitHub Actions and nothing else to run.

Comment `/plan` and one reusable workflow replies with the plan. Comment `/apply` and the other applies it, but only if the changes still match the ones you reviewed. Applies to the same folder queue up and take the state lock, so two can't run at once.

They're built for a repo with one owner. Only that person's comments count, so they don't suit a team.

## What it looks like

This is a real change from my private `iac-infra` repo, which manages my GitHub repos. It put shared rules on my active repos, this one included, and took one off an archived repo. I commented `/plan github`, where `github` is a target: the name you give one folder of code. The reply, with the plan text trimmed and the codes shortened:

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

The two codes are the commit and [the fingerprint](docs/design.md#fingerprint), a hash of the changes. I pasted that last line back as a comment and got this:

```text
🟢 Applied: github @ c01d2c9
12 added, 11 changed, 1 destroyed. A fresh plan shows no changes.
Merge this pull request now.
```

## How it works

![You comment /plan, read the reply, approve and comment the /apply line. The apply workflow checks the pull request, plans again and compares fingerprints before it applies. Then it plans a third time, and you merge.](docs/images/plan-to-apply.svg)

The yellow boxes are you. If you opened the pull request, your `/apply` comment counts as the approval, but [the setup ruleset blocks the merge](docs/setup.md#3-protect-your-default-branch). Let a bot or an agent open it.

## Architecture

![Your comment starts iac.yml in your repo, which calls plan.yml or apply.yml here. Each has a gate job, a run job and a report job. The run job can sign in to Google Cloud as a plan identity or an apply identity. The report job replies on the pull request.](docs/images/architecture.svg)

**The hard part: a plan runs code nobody has approved yet.** So that code gets its own job, and [its GitHub token can't write](docs/design.md#2-split-each-command-into-three-jobs) to the repo or the pull request. It can still read the state and a read-only key, so reading the diff first is the real control.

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
