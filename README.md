# iac-shared-workflows

My coding agents write infrastructure code, and I'm the one who reviews and applies it. I wanted to do that on the pull request, without running a server or giving an agent a cloud key.

So I built two GitHub Actions workflows that any of my repos can call. One runs [OpenTofu](https://opentofu.org/) plan from a comment, and the other runs apply. They're made for one person who owns their repos. If that's you too, feel free to use them.

## What it looks like

Comment on a pull request:

```text
/plan alpha
```

You get an eyes reaction, then a reply like this:

```text
Plan: alpha @ 3f2a1c9
3 to add, 0 to change, 0 to destroy.

<plan text, collapsed>

To apply this exact plan, comment:

/apply alpha 3f2a1c9d0b6e4a8f7c215d9e3b0a6f4c8d2e1b7a 4d370c49b4b7ff0c
```

Paste the last line back as a new comment to apply it. The two codes are the commit and a fingerprint of the changes. The workflow plans again first, and stops if the resource changes are no longer the ones you saw.

## What works today

v0.1 plans and applies code that needs no credentials, such as the [test fixtures](tests/fixture). It's enough to try the whole flow. It isn't ready for real infrastructure:

- It doesn't sign in to a cloud or load provider keys. Google Cloud sign-in is planned for v0.2.
- It keeps no state between runs unless your code sets up a backend it can reach without a credential.
- It runs `tofu` only. Terraform is planned for v0.2, and Terragrunt for v0.3.

The [design](docs/design.md) covers how it works, what's tested and what comes next.

## Before you use it

**A pull request's code runs during `/plan`, before anyone approves it.** Read the diff first, then comment. Plan output comes from that same code, so don't trust the reply alone.

**A comment made with your login or token counts as yours.** Give each agent its own GitHub App, never your account.

**Plan text on a public repo is public.** Keep private data out of it.

**If a cloud already trusts your repo's GitHub tokens, check that trust first.** Pull request code can request one of those tokens.

The [threat model](docs/threat-model.md) lists the other risks and what stops them.

## Set it up

You need:

- a repo on a personal account, because the owner check never passes in an organization
- GitHub Pro if the repo is private, for [environment branch limits](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) and [rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets)

A **target** is one folder of OpenTofu code and the name you use for it in comments, such as `staging`.

### 1. Pin your tools

Add OpenTofu to `mise.toml`, in the target's folder or one above it:

```toml
[tools]
opentofu = "1.13.13"
```

If your code uses a provider from a registry, commit `.terraform.lock.hcl` too.

### 2. Create two environments per target

Name them `<target>-plan` and `<target>`. For each one:

1. Open **Settings > Environments** and select **New environment**.
2. Enter the name.
3. Under **Deployment branches and tags**, choose **Selected branches and tags**.
4. Add a rule for your default branch.

**Do this before your first comment.** Otherwise GitHub [creates the environment for you](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments), with no protection.

### 3. Protect your default branch

Whoever can change that branch controls the workflow. Add a [ruleset](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/creating-rulesets-for-a-repository) that:

- requires a pull request with one approval
- dismisses stale approvals when new commits are pushed
- lets the repository admin role bypass it, so you can merge your own pull requests

I haven't tested that bypass yet.

In each agent's [GitHub App permissions](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/choosing-permissions-for-a-github-app), leave out **Workflows**, so it can't edit workflow files. Don't give it write access to **Actions** either, so it can't re-run your commands.

### 4. Add the workflow

Save this as `.github/workflows/iac.yml`. Replace `<commit sha>` with the full commit SHA of the [v0.1.0 tag](https://github.com/kinskiwu/iac-shared-workflows/tags). Then change the targets and folders to yours.

```yaml
name: iac

on:
  issue_comment: # zizmor: ignore[dangerous-triggers] each called workflow's gate job checks the commenter
    types: [created]

permissions: {}

# No concurrency here: a stranger's comment could then cancel or displace the owner's run.
jobs:
  plan:
    name: plan
    if: github.event.issue.pull_request && startsWith(github.event.comment.body, '/plan')
    strategy:
      fail-fast: false
      matrix:
        target: [staging, production]
    permissions:
      contents: read # check out the planned commit
      id-token: write # token for the plan identity
      pull-requests: write # post the reply
    uses: kinskiwu/iac-shared-workflows/.github/workflows/plan.yml@<commit sha> # v0.1.0
    with:
      target: ${{ matrix.target }}
      root: infra/${{ matrix.target }}

  apply:
    name: apply
    if: github.event.issue.pull_request && startsWith(github.event.comment.body, '/apply')
    strategy:
      # One target's failure must not cancel another target in the middle of an apply.
      fail-fast: false
      matrix:
        target: [staging, production]
    permissions:
      contents: read # check out the reviewed commit
      id-token: write # token for the apply identity
      pull-requests: write # post the reply
    uses: kinskiwu/iac-shared-workflows/.github/workflows/apply.yml@<commit sha> # v0.1.0
    with:
      target: ${{ matrix.target }}
      root: infra/${{ matrix.target }}
```

Keep the three permissions as they are. `id-token` is there for the v0.2 cloud sign-in, and v0.1 never uses it.

Keep `issue_comment` as the only trigger. **On `push` or `pull_request`, nothing checks who asked or whether you approved.**

### 5. Try it

Merge the file into your default branch, because GitHub [only reads that copy](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#issue_comment). Then open a pull request and comment `/plan`. You should see an eyes reaction, then one reply for each target.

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

## If you get stuck

Most replies tell you what to do next. These need more:

| You see | What to do |
|---|---|
| `Plan failed` | Open the run and fix the error, then push and comment `/plan`. For `Provider dependency changes detected`, run `tofu init` and commit the lock file |
| `Apply stopped` | Nothing was applied, because the changes differ from the ones you reviewed. Read the new plan, then comment its apply line if you agree |
| `Apply failed` or `Apply cancelled` | Some changes may be live. Open the run, then comment `/plan` to see what's left. Don't use **Re-run failed jobs**, because it can skip the checks |
| `Not mergeable` | Reopen the pull request if it's closed. If it has conflicts, resolve them and comment `/plan`. Otherwise GitHub was still checking for conflicts, so comment the same line again |
| `Behind the default branch, or wrong base` | Update the branch or change its base. Then plan, approve and apply again, because an update makes a new commit |
| `The plan text was withheld` | GitHub found a masked secret in it. Read the plan in the run |

<details>
<summary>No reply at all?</summary>

Look for a run in the **Actions** tab first.

| You see | Why |
|---|---|
| No run | `iac.yml` isn't on your default branch |
| A run with every job skipped | The comment is on an issue, or doesn't start with `/plan` or `/apply` |
| A run that passed | The command or target is misspelled, `/apply` has no target, or the comment isn't the repo owner's |
| A failed run | GitHub rejected `iac.yml`, or a job failed before it could reply. If an apply ran, comment `/plan` |

</details>

## Upgrade

Read the [changelog](CHANGELOG.md), then change both `uses:` lines to the new commit SHA and version. The next `/plan` after you merge uses the new version.

## Coming from Atlantis?

The comments will feel familiar. The main differences:

- There's no server. GitHub Actions runs each command.
- Nothing plans by itself. You comment `/plan`.
- No plan file is kept. Apply plans again and compares fingerprints.
- There are no locks between pull requests, and no automatic merge.
- Apply always needs a pull request with no conflicts and an up-to-date branch. It also needs your approval, unless you opened the pull request.

## Work on this repo

[Activate mise](https://mise.jdx.dev/getting-started.html), run `mise install` once, then run the checks before you push:

```bash
mise run check
```

## License

[MIT](LICENSE)
