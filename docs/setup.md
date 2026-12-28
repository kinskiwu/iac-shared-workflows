# Set up a repo

By the end, commenting `/plan` on a pull request in your repo gets a reply. Read [Before you use it](#before-you-use-it) first.

You need:

- a repo on a personal account, because the owner check never passes in an organization
- OpenTofu or Terraform code in it, with a remote state backend if it manages anything real
- GitHub Pro if the repo is private, for [environment branch limits](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) and [rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets)

A **target** is one folder of OpenTofu or Terraform code. You give it a name to use in comments, such as `staging`.

## Before you use it

- **Read the diff before you comment `/plan`.** Its code runs at once.
- **Give bots and coding agents their own GitHub App.** A comment made with your login or token counts as yours.
- **Set up a remote state backend** before you manage anything real. Nothing is kept between runs.
- **Keep private data out of plans on a public repo.** The plan text is public.
- **Check any cloud that already trusts your repo's GitHub tokens.** Pull request code can request one.

[Who can run the workflows](threat-model.md#who-can-run-the-workflows) lists the gaps.

## 1. Pin your tools

The workflows install your tools with [mise](https://mise.jdx.dev/). Add OpenTofu to `mise.toml`, in the target's folder or one above it:

```toml
[tools]
opentofu = "1.13.13"
```

For Terraform, follow [Use Terraform](#use-terraform) instead.

If your code uses a provider from a registry, commit `.terraform.lock.hcl` too.

## 2. Create two environments per target

Name them `<target>-plan` and `<target>`. For each one:

1. Open **Settings > Environments** and select **New environment**.
2. Enter the name.
3. Under **Deployment branches and tags**, choose **Selected branches and tags**.
4. Add a rule for your default branch.

**Do this before your first comment.** Otherwise GitHub [creates the environment for you](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments), with no protection.

## 3. Protect your default branch

**Whoever can change that branch controls the workflow.** Add a [ruleset](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/creating-rulesets-for-a-repository) that:

- requires a pull request with one approval
- dismisses stale approvals when new commits are pushed

**Let your agents open the pull requests.** GitHub doesn't let you approve your own, so one you open can't merge under this rule. If you open the one that adds `iac.yml` yourself, merge it before you turn the rule on.

**Limit each agent's [GitHub App permissions](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/choosing-permissions-for-a-github-app):**

- Leave out **Workflows**, so it can't edit workflow files.
- Don't give it write access to **Actions**, so it can't re-run your commands. v0.1.0 doesn't refuse a re-run.

## 4. Add the workflow

**If the workflows repository is private, first open it to your other private repos.** Skip this once it's public.

1. In the workflows repository, open **Settings > Actions > General**.
2. Under **Access**, choose [**Accessible from repositories owned by** your user](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository).
3. Select **Save**.

**Get the commit SHA of the [v0.1.0 tag](https://github.com/kinskiwu/iac-shared-workflows/tags):**

```bash
gh api repos/kinskiwu/iac-shared-workflows/commits/v0.1.0 --jq .sha
```

**Save this as `.github/workflows/iac.yml`.** Replace `<commit sha>` with that SHA. Change the targets and folders to yours.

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

**Don't add `push` or `pull_request` as a trigger.** There, nothing checks who asked or whether you approved.

**Keep `types: [created]`.** Without it, someone with write access could edit your comment into a command.

Keep the three permissions as they are. `id-token` is there for the v0.2 [Google Cloud sign-in](google-cloud.md), and v0.1 never uses it.

### Check the pinned commit

**Pin only a commit that is on this repository's `main`.** Check it before you merge a new pin:

```bash
gh api repos/kinskiwu/iac-shared-workflows/compare/main...<commit sha> --jq .status
```

**Expected result:** `behind` or `identical`. With any other result, don't use the commit.

GitHub warns that a commit SHA [can come from a fork](https://docs.github.com/en/actions/reference/security/secure-use). The Google sign-in checks can't tell a fork's commit from one on `main`.

## 5. Try it

1. Merge the file into your default branch. GitHub [only reads that copy](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#issue_comment).
2. Open a pull request.
3. Comment `/plan`.

**Expected result:** an eyes reaction, then one reply for each target.

If nothing happens, see [troubleshooting](troubleshooting.md#no-reply-at-all).

## Comments

| Comment | What it does |
|---|---|
| `/plan` | Plans every target |
| `/plan <target>` | Plans one target |
| `/apply <target> <commit> <fingerprint>` | Applies one target, if the changes still match |

Put the command first, in lowercase, in a new comment. Edited comments don't count.

- **Merge as soon as you see `Applied`.** Until then, your default branch doesn't match what's live.
- **Finish one pull request before you plan the next.** Nothing locks a target between them.

## Use Terraform

OpenTofu is the default. The `tool` input needs v0.2, so it doesn't work with the v0.1.0 commit.

1. In step 1, pin `terraform` instead of `opentofu`:

   ```toml
   [tools]
   terraform = "1.17.3"
   ```

2. Add `tool: terraform` under `with:`, in both the `plan` and the `apply` job:

   ```yaml
       with:
         target: ${{ matrix.target }}
         root: infra/${{ matrix.target }}
         tool: terraform
   ```

3. If you're switching from OpenTofu, run `terraform init` and commit the new `.terraform.lock.hcl`. Each tool rejects the other's lock file.

## Upgrade

1. Read the [changelog](../CHANGELOG.md).
2. [Check the new commit](#check-the-pinned-commit).
3. Change both `uses:` lines to its SHA and version, then merge. The next `/plan` uses it.
