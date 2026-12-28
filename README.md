# iac-shared-workflows

My coding agents write infrastructure code, and I'm the one who reviews and applies it. I wanted to do that on the pull request, without running a server or giving an agent a cloud key.

So I built two GitHub Actions workflows that any of my repos can call. One runs an [OpenTofu](https://opentofu.org/) or [Terraform](https://developer.hashicorp.com/terraform) plan from a comment, and the other applies it. They're made for one person who owns their repos. If that's you too, feel free to use them.

## How it works

![One change from pull request to merge: the owner comments /plan, reads the reply, approves and comments /apply. Two checks can stop the apply before anything changes.](docs/images/plan-to-apply.svg)

The yellow boxes are you. If you opened the pull request, your `/apply` comment counts as the approval.

## How I use it

My `iac-infra` repo says what my GitHub settings should be, and these workflows control how they change.

![The owner comments on a pull request in iac-infra. Its iac.yml calls plan.yml or apply.yml in iac-shared-workflows. A gate job checks the comment, then a run job reads or changes the GitHub repos.](docs/images/how-the-repos-work-together.svg)

## Under the hood

- **Two plans before every change.** Apply plans again and stops if [the fingerprint](docs/threat-model.md#the-fingerprint) differs from the one I reviewed.
- **Least privilege.** A plan runs code nobody has approved yet, so it only gets read access. [Only an apply gets the admin key](docs/design.md#who-can-reach-what).
- **No stored cloud keys.** Each run signs in to Google Cloud with a short-lived token.
- **Split jobs.** The job that runs pull request code can't write to the repo with its GitHub token.
- **Apply before merge.** A failed apply gets fixed on the same pull request.
- **Tested end to end.** CI plans and applies test fixtures with both OpenTofu and Terraform.

[Design](docs/design.md) covers the trade-offs, and the [threat model](docs/threat-model.md) covers what can still go wrong.

## What it looks like

Comment `/plan alpha` on a pull request, where `alpha` is the name you give one folder of code. You get a reply like this:

```text
Plan: alpha @ 3f2a1c9
3 to add, 0 to change, 0 to destroy.

<plan text, collapsed>

To apply this exact plan, comment:

/apply alpha 3f2a1c9d0b6e4a8f7c215d9e3b0a6f4c8d2e1b7a 4d370c49b4b7ff0c
```

Paste the last line back as a new comment to apply it. The two codes are the commit and the fingerprint.

## Before you use it

- **Read the diff before you comment `/plan`.** The pull request's code runs during the plan, and it writes the plan text too.
- **Give each agent its own GitHub App.** A comment made with your login or token counts as yours.
- **Set up a remote state backend** before you manage anything real. Nothing is kept between runs.
- **Keep private data out of plans on a public repo.** The plan text is public.
- **Check any cloud that already trusts your repo's GitHub tokens.** Pull request code can request one.

[Who can run the workflows](docs/threat-model.md#who-can-run-the-workflows) lists the gaps.

## Start here

You need a repo on a personal account, and GitHub Pro if the repo is private.

**Your first step: open [Set up a repo](docs/setup.md).** It takes you to your first `/plan` reply.

## Make a change

1. Read the diff.
2. Comment `/plan` and read the reply.
3. Approve the pull request. If you opened it, skip this, because GitHub doesn't let you approve your own. It then [can't merge under the setup ruleset](docs/setup.md#3-protect-your-default-branch).
4. Copy the apply line from the reply by `github-actions` and comment it.
5. **Merge as soon as you see `Applied`.** Until then, your default branch doesn't match what's live.

Finish one pull request before you plan the next. Nothing locks a target between them.

### Comments

| Comment | What it does |
|---|---|
| `/plan` | Plans every target |
| `/plan <target>` | Plans one target |
| `/apply <target> <commit> <fingerprint>` | Applies one target, if the changes still match |

Put the command first, in lowercase, in a new comment. Edited comments don't count.

If you get no reply, or one you didn't expect, see [troubleshooting](docs/troubleshooting.md).

## Learn more

- [Google Cloud](docs/google-cloud.md): sign in with no stored key, and load vendor keys
- [Design](docs/design.md): how it works, what's tested and why I didn't use Atlantis
- [Threat model](docs/threat-model.md): what can go wrong and what stops it
- [Changelog](CHANGELOG.md): what each release changes

To work on this repo, [activate mise](https://mise.jdx.dev/getting-started.html), run `mise install` once, then run `mise run check` before you push.

## License

[MIT](LICENSE)
