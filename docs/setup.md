# Set up a repo

Get your first `/plan` reply on a pull request. Read [Before you use it](#before-you-use-it) first.

You need:

- A personal-account repo for the current owner-only authorization. In an organization's repo, the owner check never passes, so comments get no reply. Team use requires [adapting the checks](design.md#who-may-apply).
- OpenTofu or Terraform code. Use remote state for real resources; runs keep no local state.
- GitHub Pro for private repos, for [environment branch limits](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) and [rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets).

A **target** is a named folder of OpenTofu or Terraform code, such as `staging`.

## Before you use it

- **Read the diff before you comment `/plan`.** Its code runs at once.
- **Give bots and coding agents their own GitHub App.** A comment made with your login or token counts as yours.
- **Keep private data out of plans on a public repo.** The plan text is public.
- **Check any cloud that already trusts your repo's GitHub tokens.** Pull request code can request one.

[Who can run the workflows](threat-model.md#who-can-run-the-workflows) lists the gaps.

## 1. Pin your tools

The workflows install tools with [mise](https://mise.jdx.dev/). Add this `mise.toml` in the target folder or a parent folder:

```toml
[tools]
opentofu = "1.13.14"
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

**Whoever can change the default branch controls the workflow.**

Add a [ruleset](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/creating-rulesets-for-a-repository) that:

- requires a pull request with one approval
- dismisses stale approvals when new commits are pushed

**Have agents open pull requests.** You cannot approve your own under this rule. Merge a self-authored setup pull request before enabling the rule.

**Limit each agent's [GitHub App permissions](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/choosing-permissions-for-a-github-app):**

- Leave out **Workflows**, so it can't edit workflow files.
- Don't give it write access to **Actions**, so it can't re-run your commands.

## 4. Add the workflow

**Get the commit SHA of the [v0.2.1 tag](https://github.com/kinskiwu/iac-shared-workflows/tags):**

```bash
gh api repos/kinskiwu/iac-shared-workflows/commits/v0.2.1 --jq .sha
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
    uses: kinskiwu/iac-shared-workflows/.github/workflows/plan.yml@<commit sha> # v0.2.1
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
    uses: kinskiwu/iac-shared-workflows/.github/workflows/apply.yml@<commit sha> # v0.2.1
    with:
      target: ${{ matrix.target }}
      root: infra/${{ matrix.target }}
```

**Don't add `push` or `pull_request` as a trigger.** There, nothing checks who asked or whether you approved.

**Keep `types: [created]`.** In v0.2.0 and earlier, without it, someone with write access could edit your comment into a command.

Keep the three permissions as they are. `id-token` is there for the optional [Google Cloud sign-in](google-cloud.md).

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

### Shorten a target's word

**Set `command_name` to type a shorter word than the target name.** It needs a version newer than v0.2.1. Add it to both the `plan` and the `apply` job:

```yaml
    strategy:
      fail-fast: false
      matrix:
        include:
          - { target: staging, command_name: stg }
          - { target: production, command_name: prod }
    # permissions and uses stay as above
    with:
      target: ${{ matrix.target }}
      command_name: ${{ matrix.command_name }}
      root: infra/${{ matrix.target }}
```

**Expected result:** `/plan stg` plans `staging`.

- The word replaces the target name in comments, so `/plan staging` then does nothing.
- **Use the same word in both jobs.** The `plan` reply writes it, and the `apply` gate ignores any other word.
- **Give each target a different word.** Nothing checks this, and two targets with one word both run.
- **With a shared word, one `/apply` line can apply both.** It does if their plans match, because the fingerprint doesn't name the target.
- Use only letters, digits, dots, hyphens and underscores.
- Environments, reply titles and Google Cloud sign-in keep the target name.
- After you add it, comment `/plan` again. An older apply line names the target, so the gate ignores it.

## Use Terraform

OpenTofu is the default. To use Terraform for a target:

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
3. Update both `uses:` lines with the SHA and version.
4. Merge the change. The next `/plan` uses it.
