# iac-shared-workflows

My coding agents write infrastructure code, and I'm the one who reviews and applies it. I wanted to do that on the pull request, without running a server or giving an agent a cloud key.

So I built two GitHub Actions workflows that any of my repos can call. One runs [OpenTofu](https://opentofu.org/) or [Terraform](https://developer.hashicorp.com/terraform) plan from a comment, and the other runs apply. They're made for one person who owns their repos. If that's you too, feel free to use them.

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

Paste the last line back as a new comment to apply it. The two codes are the commit and a fingerprint of the changes. The workflow plans again first, and stops if the resource changes are no longer the ones you saw.

## What works today

It plans and applies code that needs no credentials, such as the [test fixtures](tests/fixture). It's enough to try the whole flow. It isn't ready for real infrastructure:

- Google Cloud sign-in and vendor secrets are built for v0.2, which isn't released. Neither sign-in nor reading a real secret has run.
- It keeps no state between runs unless your code sets up a remote backend. The v0.2 sign-in can reach one in [Google Cloud](docs/google-cloud.md).
- It runs OpenTofu unless you [choose Terraform](docs/setup.md#use-terraform), which needs v0.2. Terragrunt is planned for v0.3.

## Before you use it

**A pull request's code runs during `/plan`, before anyone approves it.** Read the diff first, then comment. Plan output comes from that same code, so don't trust the reply alone.

**A comment made with your login or token counts as yours.** Give each agent its own GitHub App, never your account.

**Plan text on a public repo is public.** Keep private data out of it.

**If a cloud already trusts your repo's GitHub tokens, check that trust first.** Pull request code can request one of those tokens.

## Start here

You need a repo on a personal account, and GitHub Pro if the repo is private.

**Your first step: open [Set up a repo](docs/setup.md).** It takes you to your first `/plan` reply.

## Make a change

1. Read the diff.
2. Comment `/plan` and read the reply.
3. Approve the pull request. Skip this if you opened it, because GitHub doesn't let you approve your own.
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

If a reply isn't what you expected, or you don't get one, see [troubleshooting](docs/troubleshooting.md).

## Learn more

- [Google Cloud](docs/google-cloud.md): sign in with no stored key, and load vendor keys
- [Design](docs/design.md): how it works, what's tested, what comes next and why I didn't use Atlantis
- [Threat model](docs/threat-model.md): what can go wrong and what stops it
- [Changelog](CHANGELOG.md): what each release changes

To work on this repo, [activate mise](https://mise.jdx.dev/getting-started.html), run `mise install` once, then run `mise run check` before you push.

## License

[MIT](LICENSE)
