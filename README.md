# iac-shared-workflows

My coding agents write infrastructure code, and I'm the one who reviews and applies it. I wanted to do that on the pull request, without running a server or giving an agent a cloud key.

So I built two GitHub Actions workflows that any of my repos can call. One runs [OpenTofu](https://opentofu.org/) or [Terraform](https://developer.hashicorp.com/terraform) plan from a comment, and the other runs apply. They're made for one person who owns their repos. If that's you too, feel free to use them.

## How it works

![One change from pull request to merge: the owner comments /plan, reads the reply, approves and comments /apply. Two checks can stop the apply before anything changes.](docs/images/plan-to-apply.svg)

The yellow boxes are you, the repo's owner. The rest is automatic.

**Two checks stop an apply you didn't review.** The second one plans again, and stops if [the changes differ](docs/threat-model.md#the-fingerprint) from the ones you read. If you opened the pull request, your `/apply` comment counts as the approval.

## Why I built it this way

| Decision | Why | What it costs |
|---|---|---|
| **Plan again, never store a plan** | A stored plan can hold secrets, and another workflow could forge it | Three plans for each apply |
| **Apply before merge** | A failed apply is fixed on the same pull request | `main` is behind until you merge, and nothing rolls back |
| **Keep the pull request write token away from pull request code** | That code runs before anyone approves it | Three jobs for each command |
| **Sign in to plan and apply separately** | A plan runs code you haven't approved, so it gets no admin key | Two identities and two keys for each target |

**One person approves and applies, so this doesn't suit a team.** [Design](docs/design.md) compares the options I turned down, and [who can reach what](docs/design.md#who-can-reach-what) shows the sign-in.

## How a repo uses it

My private repo `iac-infra` keeps my GitHub settings as code. It calls these workflows from one file.

![The owner comments on a pull request in iac-infra. Its iac.yml calls plan.yml or apply.yml in iac-shared-workflows. A gate job checks the comment, then a run job reads or changes the GitHub repos.](docs/images/how-the-repos-work-together.svg)

**The calling repo says what should exist, and this repo controls how it changes.** The GitHub token in the job that runs pull request code can't write to the repo or its pull requests. The two jobs that can write never check out code.

`iac-infra` runs on v0.2 today, which isn't released yet.

## What it looks like

Comment on a pull request:

```text
/plan alpha
```

Here, `alpha` is a **target**: the name you give one folder of OpenTofu or Terraform code. You get an eyes reaction, then a reply like this:

```text
Plan: alpha @ 3f2a1c9
3 to add, 0 to change, 0 to destroy.

<plan text, collapsed>

To apply this exact plan, comment:

/apply alpha 3f2a1c9d0b6e4a8f7c215d9e3b0a6f4c8d2e1b7a 4d370c49b4b7ff0c
```

Paste the last line back as a new comment to apply it. The two codes are the commit and a fingerprint of the changes. The workflow plans again first, and stops if the changes no longer match.

## What works today

**It isn't ready for real infrastructure.** You can try the whole flow with code that needs no credentials, such as the [test fixtures](tests/fixture).

- **Google Cloud sign-in and vendor secrets** are built for v0.2, which isn't released. They [ran in one real project](docs/design.md#live-tests).
- **State** isn't kept between runs unless your code sets up a remote backend.
- **Terraform** needs v0.2, and you [choose it per target](docs/setup.md#use-terraform). Terragrunt is planned for v0.3.

## Before you use it

**A pull request's code runs during `/plan`, before anyone approves it.** Read the diff first, then comment. Plan output comes from that same code, so don't trust the reply alone.

**A comment made with your login or token counts as yours.** Give each agent its own GitHub App, which acts as a separate bot account.

**Plan text on a public repo is public.** Keep private data out of it.

**If a cloud already trusts your repo's GitHub tokens, check that trust first.** Pull request code can request one of those tokens.

**Only you can run `/plan` and `/apply`.** Everyone else's comments are ignored, your agents' included. [Who can run the workflows](docs/threat-model.md#who-can-run-the-workflows) lists the gaps.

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
- [Design](docs/design.md): how it works, what's tested, what comes next and why I didn't use Atlantis
- [Threat model](docs/threat-model.md): what can go wrong and what stops it
- [Changelog](CHANGELOG.md): what each release changes

To work on this repo, [activate mise](https://mise.jdx.dev/getting-started.html), run `mise install` once, then run `mise run check` before you push.

## License

[MIT](LICENSE)
