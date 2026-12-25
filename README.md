# iac-shared-workflows

Run OpenTofu plan and apply from pull request comments, with no server.

It is two reusable GitHub Actions workflows, [`plan.yml`](.github/workflows/plan.yml) and [`apply.yml`](.github/workflows/apply.yml). They are for one person who owns their repos and is the only one who applies.

## Example

Comment on a pull request:

```text
/plan alpha
```

The comment gets an eyes reaction, then the workflow replies with the plan. This reply is for the [`alpha` fixture](tests/fixture/alpha/main.tf), with an example commit:

```text
Plan: alpha @ 3f2a1c9
3 to add, 0 to change, 0 to destroy.

<plan text, collapsed>

To apply this exact plan, comment:

/apply alpha 3f2a1c9d0b6e4a8f7c215d9e3b0a6f4c8d2e1b7a 4d370c49b4b7ff0c
```

Paste the last line as a new comment. The workflow plans again and applies only if the resource changes are the same.

## What v0.1 does not do

- **No Google sign-in.** A job gets no cloud credential.
- **No vendor secret step.** A job gets no provider key or token.
- **No drift check on a real backend.** See [Drift](#drift).
- **No Terragrunt.** Only `tofu` runs.

So v0.1 serves roots that plan and apply without any credential, such as the [fixtures](tests/fixture). Local state is lost when the job ends.

## Set up

You need:

- A repo on a personal account. In an organization's repo, no comment passes the owner check.
- GitHub Pro, if the repo is private. [Environment branch limits](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) and [rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets) need it there.

No cloud account is needed. The trust module for Google Cloud arrives in v0.2.

### Environments

Each target needs two environments, `<target>-plan` and `<target>`. A target is the name you use in comments, such as `staging`.

1. Open **Settings > Environments**.
2. Select **New environment**.
3. Enter the environment name.
4. Under **Deployment branches and tags**, choose **Selected branches and tags**.
5. Add a rule for your default branch.

**Create both environments before the first comment.** GitHub [creates a missing environment](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments) on first use, with no protection.

### Ruleset

Add a [branch ruleset](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/creating-rulesets-for-a-repository) for the default branch. Whoever can change that branch controls your caller file.

- Require a pull request with one approval.
- Dismiss stale approvals when new commits are pushed.
- Add the repository admin role to the bypass list, so you can merge your own pull requests. This repo has not yet tested the bypass.

### Agents

- Give each agent its own GitHub App. Never give it your login or personal token.
- Leave out the App's [**Workflows** permission](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/choosing-permissions-for-a-github-app), so it cannot edit workflow files.

**A comment made with your login or token counts as your comment.** The workflows cannot tell the difference.

## Onboard a repo

1. **Pin OpenTofu in `mise.toml`,** in the root's folder or a folder above it:

   ```toml
   [tools]
   opentofu = "1.13.13"
   ```

   The runner is `ubuntu-26.04`, which already [has jq](https://github.com/actions/runner-images/blob/main/images/ubuntu/Ubuntu2604-Readme.md).

2. **Commit `.terraform.lock.hcl`** if the root uses a provider from a registry. The workflows run `tofu init -lockfile=readonly`. A root with only built-in resources, such as `terraform_data`, needs no lock file.

3. **Create the [environments](#environments).**

4. **Add `.github/workflows/iac.yml`.** This one has two targets:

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

   - Replace `<commit sha>` with the full 40-character SHA of the v0.1.0 commit. Until the tag exists, use the latest commit on `main`.
   - `target` is the name in comments and environments. `root` is the folder to run in. A comment caller sets no other input.
   - Keep `fail-fast: false`. By default, one failed matrix job [cancels the others](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idstrategyfail-fast), even in the middle of an apply.
   - Keep all three permissions on both jobs.

   **Do not call these workflows on `push` or `pull_request`.** On those events, the gate checks no commenter and no approval. They serve this repo's self-test.

5. **Merge the caller into the default branch.** Comment runs [use only that copy](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#issue_comment).

6. **Open a pull request and comment `/plan`.** Expected result: an eyes reaction on your comment, then one reply for each target.

This repo's own caller is [`iac.yml`](.github/workflows/iac.yml).

## Operate

### Commands

| Comment | Effect |
|---|---|
| `/plan` | Plans every target in the caller |
| `/plan <target>` | Plans one target |
| `/apply <target> <commit> <fingerprint>` | Applies one target, at that commit, if the changes still match |

- Start the comment with the command, in lowercase. Only the first line is read.
- Write a new comment. An edited comment starts no run.
- In the plan text, added lines show green and removed lines red. The run log has the plan unchanged.
- An eyes reaction on your comment means a job recognised it. The reply follows the run.
- No reaction after a minute? Check the run in the **Actions** tab, then see [No reply](#no-reply).

### One change, start to end

1. Read the diff. **The pull request's code runs during `/plan`.**
2. Comment `/plan`.
3. Read the reply.
4. Approve the pull request at that commit. Skip this on a pull request you opened.
5. Copy the apply line from the reply by `github-actions` and comment it.
6. **Merge at once after the `Applied` reply.** Until then, the default branch does not match what you applied.

No lock spans pull requests. Apply and merge one pull request before you plan the next.

### Plan replies

Plan with changes:

```text
Plan: <target> @ <commit>
<n> to add, <n> to change, <n> to destroy.

<plan text, collapsed>

To apply this exact plan, comment:

/apply <target> <full commit> <fingerprint>
```

Plan with no changes: the same reply, without the apply line.

Plan cancelled:

```text
Plan cancelled: <target> @ <commit>
A newer `/plan` replaced it, or the run was stopped. See [the run](<url>).
```

If a newer `/plan` replaced it, wait for that reply. If not, comment `/plan` again.

Plan failed:

```text
Plan failed: <target> @ <commit>
The run job ended with failure. See [the run](<url>).
```

**Cause:** a step of the run job failed: checkout, tool install, `tofu init` or `tofu plan`. An environment rule that rejects the job also ends here.

**Fix:** open the run, correct the error, push, then comment `/plan`.

For a missing or outdated lock file, the run log shows `Error: Provider dependency changes detected`. Run `tofu init` and commit `.terraform.lock.hcl`. With OpenTofu before 1.12, also run [`tofu providers lock -platform=linux_amd64`](https://opentofu.org/docs/cli/commands/providers/lock/).

A plan reply can also hold one of these lines:

| Line | Meaning |
|---|---|
| `The plan text is cut here. The run log holds the full plan.` | The plan is over 60,000 bytes |
| `The plan text was withheld, because it may hold a secret. See [the run](<url>).` | GitHub [drops an output that holds a masked value](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idoutputs) |

### Plan refusals

```text
Plan refused: <target> @ <commit>
Rule not met: <rule>. <fix>
```

| Rule | Reply text | Cause | Do this |
|---|---|---|---|
| `command` | ``Comment `/plan` or `/plan <target>`, with nothing after it.`` | Extra words after the target | Comment `/plan <target>` |
| `same-repo` | `Push the branch to this repository; a fork is not planned.` | The branch is in a fork | Push the branch to this repo and open a pull request from it |

### Apply replies

Applied:

```text
Applied: <target> @ <commit>
<n> added, <n> changed, <n> destroyed. A fresh plan shows no changes.
Merge this pull request now.
```

Apply stopped, because the changes no longer match what you reviewed:

```text
Apply stopped: <target> @ <commit>
Nothing was applied. The plan changed since it was reviewed.
<n> to add, <n> to change, <n> to destroy.

<plan text, collapsed>

To apply the new plan, comment:

/apply <target> <full commit> <fingerprint>
```

Read the new plan. To accept it, comment the new apply line.

Apply failed:

```text
Apply failed: <target> @ <commit>
Some changes may already have been made. See [the run](<url>), then comment `/plan` to see what is left.
```

Apply cancelled:

```text
Apply cancelled: <target> @ <commit>
Some changes may already have been made. See [the run](<url>), then comment `/plan` to see what is left.
```

With local state, as in v0.1, that plan shows every change again.

**After a failed or cancelled apply, comment `/plan`.** Do not use **Re-run failed jobs**: it can [reuse the earlier gate result](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs) instead of checking again.

`Apply failed` also covers a finished apply whose fresh plan still shows changes.

### Apply refusals

```text
Apply refused: <target> @ <commit>
Rule not met: <rule>. <fix>
```

The rules are checked in this order. The reply names the first one that fails.

| Rule | Reply text | Cause | Do this |
|---|---|---|---|
| `command` | ``Comment the apply line from a `/plan` reply, unchanged.`` | The line is incomplete or edited | Copy the whole apply line |
| `same-repo` | `Push the branch to this repository; a fork is not applied.` | The branch is in a fork | Push the branch to this repo and open a pull request from it |
| `head` | ``Comment `/plan` and use the apply line from its reply.`` | A commit landed after that plan | Comment `/plan` |
| `mergeable` | ``Reopen the pull request and comment the apply line again, or resolve its conflicts and comment `/plan` for a new apply line.`` | Closed, has conflicts, or GitHub had not finished checking | See below |
| `undiverged` | ``Point the pull request at the default branch, update it, then comment `/plan`.`` | Wrong base branch, or the branch is behind | Change the base or update the branch, then comment `/plan` |
| `approved` | `The owner has not approved commit <commit>; approve it, then comment the apply line again.` | Your latest review of this commit is not an approval | Approve the pull request, then comment the same line |

For `mergeable`:

- **Merged pull request:** nothing to reopen. Open a new pull request.
- **Closed pull request:** reopen it, then comment the same line.
- **Conflicts:** resolve them and push. That makes a new commit, so comment `/plan` and use the new line.
- **Neither:** comment the same line again.

After `undiverged`, updating the branch also makes a new commit. Approve that commit before you apply.

### No reply

| You see | Cause | Do this |
|---|---|---|
| No reply for an unknown target, such as `/plan prod` | Each job knows only its own target | Check the name in the caller |
| No reply for `/apply` with no target | No job matches it | Copy the whole apply line |
| No reply for `/Plan`, `/planet` or text before the command | Not a command | Start a new comment with `/plan` or `/apply` |
| No reply to someone else's comment | Only the repo owner's comment counts | Nothing |
| A failed run in the **Actions** tab, and no reply | GitHub rejected the caller, or the gate or report job failed | Open the run. If an apply ran, comment `/plan` |
| No run at all | The caller is not on the default branch | Merge the caller |
| A run with every job skipped, and no reply | The comment is on an issue, or does not start with the command | Comment on the pull request, command first |

### Queues

- A newer `/plan` cancels a running plan of the same target and pull request.
- Applies of one target run one at a time. Others [wait in a queue](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#concurrency).

### Drift

On a `schedule` event, `plan.yml` fails when the root has changes. It posts no reply.

**Do not add a schedule with v0.1.** A job has no credential to reach a real backend, and local state is lost. Drift on a real backend arrives in v0.2.

GitHub [disables schedules in a public repo](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) after 60 days with no activity. To [turn one back on](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows), open **Actions**, select the workflow, then select **Enable workflow**.

## Upgrade

1. Read [`CHANGELOG.md`](CHANGELOG.md). A breaking input change is a major release.
2. Change both `uses:` lines to the new commit SHA and version comment.
3. Merge the change, then comment `/plan` on your next pull request.

[Renovate](https://docs.renovatebot.com/modules/manager/github-actions/) can propose SHA pin bumps. It is not yet tested with these workflows.

Before each tag, the owner runs `/plan` and `/apply` on a fixture pull request in this repo.

## Contribute

1. [Activate mise](https://mise.jdx.dev/getting-started.html) before you commit. The pre-commit check calls `actionlint` and `zizmor` by name, so it fails without it.
2. Run `mise install` once.
3. Run `mise run check` before you push.

[`docs/design.md`](docs/design.md) is the source of truth.

## Threat model

- With the caller above, only the repo owner's comment starts a plan or an apply.
- The apply line names one commit and one fingerprint. Apply stops if the resource changes differ.
- A pull request's code runs in the plan and apply jobs. **Treat its output as untrusted.**
- **Until v0.2, nothing outside GitHub limits the job's `id-token` permission.** The workflows sign in nowhere, but the pull request's code could request a token. If a cloud already trusts your repo's tokens, check that trust first.

The full table is in [`docs/threat-model.md`](docs/threat-model.md).

## If you know Atlantis

| Atlantis | Here |
|---|---|
| A [server you run](https://www.runatlantis.io/docs/deployment.html) | No server. GitHub Actions runs each command |
| `atlantis plan` | `/plan` |
| `atlantis plan -p <project>` or `-d <dir>` | `/plan <target>` |
| `atlantis apply` | `/apply <target> <commit> <fingerprint>`. No command applies every target |
| [Autoplan](https://www.runatlantis.io/docs/autoplanning.html) | None. You comment `/plan` |
| Projects in [`atlantis.yaml`](https://www.runatlantis.io/docs/repo-level-atlantis-yaml.html) | A matrix in the caller |
| Plan files kept on the server | No plan is stored. Apply plans again and compares fingerprints |
| [`approved`, `mergeable`, `undiverged`](https://www.runatlantis.io/docs/command-requirements.html) | Always on. `approved` means your approval of the exact commit, and is skipped on your own pull request |
| [Locks](https://www.runatlantis.io/docs/locking.html) held until merge, and `atlantis unlock` | None across pull requests. One apply per target at a time |
| [Automerge](https://www.runatlantis.io/docs/automerging.html) | None. You merge |
| Extra flags after `--`, such as `-target` | None |
| [Custom workflows](https://www.runatlantis.io/docs/custom-workflows.html) and policy checks | None |
| Permissions for [teams](https://www.runatlantis.io/docs/repo-and-project-permissions.html) | Only the repo owner |
| Provider credentials on the server | v0.1 has none. v0.2 gets them for each run through GitHub OIDC |

## License

[MIT](LICENSE).
