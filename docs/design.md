# Technical design: plan and apply from pull request comments

## Summary

Two reusable GitHub Actions workflows, [`plan.yml`](../.github/workflows/plan.yml) and [`apply.yml`](../.github/workflows/apply.yml), run OpenTofu or Terraform from pull request comments. There is no server to host. The README shows the [architecture](../README.md#architecture) and the [comment flow](../README.md#how-it-works).

**Read the diff before commenting `/plan`.**

Planning runs the pull request's code before any approval. OpenTofu loads its providers and [reads its data sources while planning](https://opentofu.org/docs/language/data-sources/). The [threat model](threat-model.md) covers what that code can reach.

Two terms appear throughout:

- A **target** is one root folder and its two GitHub environments, `<target>-plan` and `<target>`. The caller runs one matrix job per target.
- A **fingerprint** is a short hash of the changes in a plan. The `/plan` reply puts it in the `/apply` line.

## Stack and caller file

| Part | Built with |
|---|---|
| Workflow logic | Bash, `jq` and the `gh` CLI, inline in the two workflow files |
| Tool | OpenTofu or Terraform, installed by [mise](https://mise.jdx.dev/) at the version the caller pins |
| Cloud sign-in, optional | GitHub OIDC and Google Cloud Workload Identity Federation, set up by [`modules/gcp-trust`](../modules/gcp-trust) |
| Vendor keys, optional | Google Cloud Secret Manager |
| Checks on this repo | `actionlint`, `zizmor` and Python tests, run by the [`agent-safeguards`](https://github.com/kinskiwu/agent-safeguards) kit. A [self-test](../.github/workflows/selftest.yml) runs both workflows with both tools |

### The caller file

A repo calls both workflows from one file. [Set up a repo](setup.md#4-add-the-workflow) has the file to copy, and this repo's own [`iac.yml`](../.github/workflows/iac.yml) is a working example.

- **Every caller** sets `target` and `root`. It can set `tool` to `terraform`; the default is `tofu`.
- **A caller can set `command_name`,** a [shorter word for the target](setup.md#shorten-a-targets-word) in comments.
- **A caller that signs in to Google Cloud** adds [three more inputs](google-cloud.md#5-add-the-inputs-to-your-caller).

## Goals and limits of scope

- Google Cloud gives a credential only to the owner's comment or a scheduled [drift](#drift) check.
- No cloud key is stored in GitHub or in a repo.
- Private repos need GitHub Pro and draw on [the account's included Actions usage](https://docs.github.com/en/billing/concepts/product-billing/github-actions). Nothing else costs money within [Google Cloud's free tier](google-cloud.md#1-create-the-project).

Out of scope: a web UI, locks across pull requests, automatic merge, stored plans and GitHub secrets. Teams and organizations must [adapt the authorization](#who-may-apply).

## Why not an existing tool

**Chosen: two reusable workflows.** GitHub Actions provides the pull request, queue and short-lived run identity. The costs are:

- **Every bug and security fix is the owner's to make.**
- **Nothing locks a target between pull requests.** Atlantis [locks a directory from plan until merge](https://www.runatlantis.io/docs/locking.html). Here the owner [finishes one pull request before planning the next](threat-model.md#two-pull-requests-at-once).

| Alternative | Why not |
|---|---|
| [`dflook/terraform-github-actions`](https://github.com/dflook/terraform-github-actions/tree/main/terraform-apply) | The closest one: no server, and it plans again before it applies. It runs pull request code in the same job as a token that can write to the pull request. Its docs leave who may comment to the caller |
| OpenTaco without its backend | It locks a project to one pull request. A clashing apply fails instead of waiting in a queue ([backendless mode](https://docs.opentaco.dev/ce/howto/backendless-mode)) |
| OpenTaco with its backend | Needs several services with PostgreSQL ([self-hosting](https://docs.opentaco.dev/self-hosting/docker-compose.md)), and a WorkOS account ([configuration](https://docs.opentaco.dev/self-hosting/configuration.md)) |
| Atlantis | A server to run, usually with credentials to the infrastructure. Its docs advise against using it on public repos ([security](https://www.runatlantis.io/docs/security.html)) |
| tfaction | Applies when the pull request merges ([overview](https://suzuki-shunsuke.github.io/tfaction/docs/overview)) |
| Stategraph | A hosted service, or a container with PostgreSQL ([cloud](https://stategraph.com/docs/get-started/quickstart/cloud), [self-hosting](https://stategraph.com/docs/admin/self-hosting)) |

## The three main decisions

### 1. Plan again instead of storing the plan

**Apply never trusts a stored plan.** It plans again at the reviewed commit and compares the two fingerprints. If they match, it applies the plan it just made.

- A saved plan [may hold secrets in cleartext](https://opentofu.org/docs/cli/commands/plan/), so it never leaves the job.
- Another workflow in the repo could forge a stored record. The owner's comment carries the commit and the fingerprint instead.

The costs are:

- **Some differences pass unseen.** The fingerprint has [coverage limits](threat-model.md#the-fingerprint).
- **It needs a repeatable plan.** A resource that uses `plantimestamp()` gets a new fingerprint on every run, so it can never be applied.
- **It can refuse some deletes every time.** A deleted object without an `id` is compared by all its settings. If the plan and apply identities read one differently, such as an `etag`, the fingerprints never match.
- **Every apply takes three plans:** one to review, one to compare and one to confirm.

### 2. Split each command into three jobs

Each workflow has a gate job, a run job and a report job. **Only the run job runs pull request code, and its GitHub token has no write access to the repo.** The other two can write to the pull request, but never check out code.

![The gate job has contents: read and pull-requests: write, and checks out no code. The run job has contents: read and id-token: write, and is the only one that runs pull request code. The report job has pull-requests: write, treats the run job's output as untrusted and posts the reply.](images/job-boundaries.svg)

Pull request code can only hand text to the report job. By default, a comment run also [cannot write to the default branch's cache](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching#cache-access-for-low-trust-workflow-triggers).

**The split does not protect the run job's own identity.** Pull request code runs beside any cloud credential and vendor key that the job loads. See [what it can reach](threat-model.md#pull-request-code).

### 3. Apply before merge, on the owner's comment

**The owner applies from the pull request, then merges.** A failed apply can be fixed on the same branch.

| Option | Verdict | Reason |
|---|---|---|
| Before merge, from a comment | **Chosen** | Code is applied before it reaches `main`, and one page shows the whole change |
| After merge, by manual dispatch with a pasted fingerprint | Rejected | `main` can hold code that never applied. The owner leaves the pull request to apply |
| Automatically on merge | Rejected | Whoever merges triggers the apply, and nothing ties it to a reviewed plan |

**Nothing forces this order.** A pull request can be merged without an apply. An applied one must be merged at once, or `main` falls behind the live system.

## Other decisions

### Who may apply

**Only the repo owner, on a public or private personal repo.** One person can review, plan and apply, including changes that agents wrote.

- **Agents** open pull requests from their own GitHub Apps, which need [limited permissions](setup.md#3-protect-your-default-branch). Those Apps cannot run a command, approve an apply or get a cloud credential.
- **A comment posted with the owner's token** counts as the owner's. This is an [accepted risk](threat-model.md#who-can-run-the-workflows).

Team use requires adapting command authorization, review approval and any Google Cloud trust rules. Each could accept named users, GitHub teams or other groups.

| Not chosen | Reason |
|---|---|
| An Okta group as an environment's reviewers | One more click per apply |
| A GitHub team in a free organization | [Teams need an organization](https://docs.github.com/en/organizations/organizing-members-into-teams/about-teams). Reviewer gates cover [public repos only](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) |
| An Okta group in Google bindings | More trust code. A removal waits for the next trust apply |
| A service that checks Okta on every apply | A credential-minting service to write and patch |

### Workflow structure

**Chosen: two workflows with inline logic.** The cost is that both files repeat the setup steps.

| Rejected | Reason |
|---|---|
| Shared composite actions | `actionlint` 1.7.12 rejects the [`$/` path](https://github.blog/changelog/2026-07-30-reference-same-repository-actions-with-self-repository-syntax/) they need, and does not run ShellCheck on their scripts |
| One workflow with a mode input | Google could not tell plan from apply by file path |
| A shared checks workflow | It would repeat what the `agent-safeguards` kit already runs |

## How it works

The setup guide lists [the comments](setup.md#comments), and [troubleshooting](troubleshooting.md) explains the replies.

### Gate

The gate reads the comment's first line. It ignores edited or deleted comments, anyone but the owner, and other targets, with no reaction or reply. An unknown `tool` value fails the job.

A comment names a target by one word: `command_name`, or `target` when that is empty. The word replaces the name, so no target answers to two words. A `command_name` with other than letters, digits, `.`, `_` or `-` fails the job.

A recognised command gets an eyes reaction. If the reaction fails, the command still runs. The gate then checks these rules in order, and the first failure becomes the reply:

| Rule | Commands | Check |
|---|---|---|
| `rerun` | Both | The run is on its first attempt, [not a re-run](threat-model.md#re-runs) |
| `command` | Both | The line has exactly the expected words |
| `same-repo` | Both | The branch is in this repo, not a fork |
| `head` | `/apply` | The commit in the comment is the pull request's head |
| `mergeable` | `/apply` | The pull request is open and has no conflicts |
| `undiverged` | `/apply` | The base is the default branch, and the branch is not behind it |
| `approved` | `/apply` | The owner's latest review approves that commit |

- **`rerun`** blocks nothing useful, because a new comment does the same job.
- **`head`** runs again after the wait for `mergeable`, because a push may land meanwhile. `/plan` skips this rule: it takes the newest commit, and its reply names that commit.
- **`mergeable`** is computed by GitHub in the background. The gate asks up to 5 times, 3 seconds apart.
- **`approved`** ignores later plain comments. GitHub does not let authors [approve their own pull requests](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/reviewing-changes-in-pull-requests/approving-a-pull-request-with-required-reviews). On one the owner opened, the apply comment counts as the approval.

A gate refusal leaves the run green. Comment runs report on the default branch, so a red run would mark it as broken.

### Plan

1. Refuse a re-run of a comment command, before any pull request code runs.
2. Check out the commit without keeping the Git credential.
3. Install the pinned tools from the repo's `mise.toml`, with no cache.
4. Sign in to Google Cloud and load the vendor secrets, if the caller sets those inputs.
5. Run `init` with a read-only lock file, then `plan` without the state lock.
6. Compute the fingerprint, the counts and the plan text.

### Fingerprint

The fingerprint is the first 16 hex characters of a SHA-256. It covers these, in a fixed order:

- each change's address and actions
- the settings that change
- each import's ID or identity
- each object's `id`, if it has one
- all settings of a plainly deleted or forgotten object without an `id`
- the Terraform actions

Unchanged settings are excluded, because the plan and apply identities can read them differently. A GitHub repository's `etag` is one example. Excluding settings by name would tie the filter to one provider.

```bash
tofu show -json tfplan |
  jq -cS '
    def covered: (.actions != ["no-op"] and .actions != ["read"]) or .importing != null;
    def holds_unknown: any(..; . == true);
    def before_and_after($key):
      if .after_unknown[$key] == true then {unknown: true}
      else {before: .before[$key], after: .after[$key], unknown: .after_unknown[$key]} end;
    def changed_settings:
      . as $change
      | [(.before // {}, .after, .after_unknown // {}) | keys[]] | unique
      | map(. as $key | {key: $key, value: ($change | before_and_after($key))})
      | map(select(.value | .before != .after or (.unknown | holds_unknown)))
      | from_entries;
    def settings:
      if .after != null then changed_settings
      elif .before.id? == null then .before
      else {} end;
    [(.resource_changes[]?
       | select(.change | covered)
       | {address, actions: .change.actions, id: .change.before.id?, importing: .change.importing,
          settings: (.change | settings)}),
     (.action_invocations[]? | {address, invocation: .})] | sort' | sha256sum
```

### Apply

1. Do the same steps as a plan, but take the state lock.
2. Compare the fresh plan's fingerprint with the comment's. On a mismatch, apply nothing and reply with the new plan.
3. Apply that fresh plan. The tool refuses it if the state changed since step 1.
4. Plan again. The job fails unless nothing is left to change.

**Nothing rolls back.** After a failed or cancelled apply, the reply warns that changes may be partly applied. It says the apply never started only if the run's first attempt reports that it skipped step 3.

### Report

**The report job treats run output as untrusted.** It validates count and fingerprint formats, then fences the plan text. The commit and pull request number come from the gate.

- Plan text over 60,000 bytes is cut at a line end. A half line could hold part of a masked value.
- GitHub [drops an output](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idoutputs) containing a masked value. The reply says the text was withheld.

### Concurrency and time limits

| Job | When runs overlap | Time limit |
|---|---|---|
| Plan's run job | A newer plan of the same target and pull request cancels the running one | 30 minutes |
| Apply's run job | A newer apply waits. Up to 100 per target [wait in a queue](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#concurrency) | 60 minutes |
| Gate and report | Runs do not wait for each other | 5 minutes |

The concurrency groups sit on the run job, so a stranger's comment cannot cancel the owner's run.

Gate and report take seconds, but GitHub [bills each job a whole minute](https://docs.github.com/en/billing/reference/actions-runner-pricing). They run on `ubuntu-slim`, which costs less per minute.

### Drift

**Drift** is a difference between the default branch's code and the live system. On `schedule`, `plan.yml` fails when the plan has changes. It requires remote state, because local state disappears when the job ends.

The Google Cloud guide [schedules this weekly](google-cloud.md#the-weekly-check).

## Google Cloud access

A run signs in with GitHub's short-lived OIDC token. Google checks it against the [trust conditions](#trust-conditions). Google never sees the approval, the commit or the fingerprint; only the workflow checks those.

### Who can reach what

![Each run job trades a short-lived OIDC token for one service account. The plan pool accepts plan.yml and leads to an account that reads the state and a read-only key. The apply pool accepts apply.yml and leads to an account that writes the state and reads the admin key.](images/cloud-sign-in.svg)

Each target has two service accounts:

| Account | Can | Guarded by |
|---|---|---|
| Plan | Read the state and its plan secret | The owner's `/plan` comment, or the schedule |
| Apply | Write the state, read its apply secret, manage the target's resources | The owner's approval and `/apply` comment |

**Unapproved code gets the plan identity only.** It can still [send what it reads elsewhere](threat-model.md#pull-request-code).

**Keep write-capable credentials out of the state.** A plan can read the state, so one stored there defeats the split.

[`modules/gcp-trust`](../modules/gcp-trust) creates the pools, providers, service accounts and bindings. The consumer's own trust root creates the state buckets and secrets, and grants access to them.

### Trust conditions

Each pool accepts a token only when every claim matches. [`main.tf`](../modules/gcp-trust/main.tf) holds the exact conditions.

| Claim | Pool `github-plan` | Pool `github-apply` |
|---|---|---|
| `repository_owner_id` | The owner | The owner |
| `job_workflow_ref`, without its ref | `plan.yml` in this repo | `apply.yml` in this repo |
| `ref` | `refs/heads/main` | `refs/heads/main` |
| `event_name` | `issue_comment` or `schedule` | `issue_comment` |
| `actor_id` | The owner, on a comment | The owner |
| `run_attempt` | `1` | `1` |

- **`main` only:** a consumer's default branch must be `main`.
- **No re-runs:** the [`run_attempt` claim](https://docs.github.com/en/actions/reference/security/oidc) also covers a re-run that skips the gate.
- **Two pools:** a principal identifier [names a pool and no provider](https://docs.cloud.google.com/iam/docs/principal-identifiers). With one pool, a plan token for a target `a` would match the apply binding of a target named `a-plan`.
- **Numeric IDs:** Google advises the `*_id` claims, because [names can be reused](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines).
- **Workflow version:** the conditions check the file path and drop the ref. The caller's SHA pin on `main` decides which version runs.

Each service account is bound to one repo ID and one environment. For target `staging`, the plan account gets `<repo id>:staging-plan` and the apply account gets `<repo id>:staging`.

### Vendor secrets

**Vendor keys live only in Secret Manager.** The job reads them at run time through its service account.

- One secret holds one JSON object of environment variables, because JSON can carry a multi-line private key.
- The job masks every value, and [masking has limits](threat-model.md#pull-request-code).

The guide covers [how to store the secrets](google-cloud.md#3-store-the-two-secrets).

## Terraform support

**Plan, apply, the stale-plan refusal and the fingerprint behave the same with both tools.** Terraform 1.17.3 and OpenTofu 1.13.13 differ in three ways that matter here:

- **Actions exist in Terraform only.** An [`action` block](https://developer.hashicorp.com/terraform/language/block/action) runs a provider's operation, such as a command. The plan's JSON lists it outside `resource_changes`, so the fingerprint reads `action_invocations` too.
- **Lock files do not carry over.** The default registry differs between [Terraform](https://developer.hashicorp.com/terraform/language/providers/requirements) and [OpenTofu](https://opentofu.org/docs/language/providers/requirements/). With the other tool's lock file, `init` fails.
- **Fingerprints may not carry over.** The two tools record some changes differently, so plan again after a target switches tools.

## Adding another IaC tool

**The pull request flow can carry another tool, but the run job is written for OpenTofu and Terraform.** Adding a target or a repo is configuration. Adding a tool is a code change.

| Part | For another tool |
|---|---|
| Comment commands, approval and the other gate rules, the three jobs, the queue per target | Carries over |
| Vendor secrets and the two Google Cloud identities | Carries over |
| Tool install | Carries over, if mise can install the tool |
| The `tool` check in both gates | Add the name |
| The plan, fingerprint, count and apply steps | Replace. They call `init`, `plan`, `show` and `apply`, and read the JSON plan |
| The counts in the replies | Adapt. They say import, add, change and destroy |

A tool with the same commands, flags, JSON plan and stale-plan refusal needs only its name, tests and a fixture. Any other tool must offer:

1. A preview that changes nothing, because `/plan` runs before approval.
2. Machine-readable output that hashes the same way twice, for the fingerprint.
3. A way to apply only the reviewed changes.

Neither of these tools is supported:

- **Pulumi** comes close. Its [update plans](https://www.pulumi.com/docs/iac/operations/stack-management/update-plans/) limit an update to the previewed operations. They are experimental, and a mismatch can stop an update partway. Each preview can also generate new random names, so the fingerprint would have to leave them out.
- **Ansible** is further away. In [check mode](https://docs.ansible.com/projects/ansible/latest/playbook_guide/playbooks_checkmode.html), a module without support reports nothing. A task set to `check_mode: false` still makes changes. That page describes no saved plan to apply.

## Verification

<a id="live-tests"></a>

Offline tests cover the scripts, and the self-test runs both tools on fixtures. Live runs cover comments, Google Cloud sign-in and applies with remote state. [Verification](verification.md) gives the evidence for each claim and [what is not proven](verification.md#not-proven).

## Releases

- **`main`** takes changes only from pull requests that pass the `check` job. It requires no approval. A merge here changes nothing for a consumer until its owner moves the pin.
- **Tags** are `vX.Y.Z` on `main`. A breaking input change is a major release.
- **Consumers** pin each workflow by full commit SHA, after [checking that it is on `main`](setup.md#check-the-pinned-commit). To roll back, they pin the previous one.
- **Renovate** can bump a SHA pin, [if a version comment follows it](https://docs.renovatebot.com/modules/manager/github-actions/).

**TL;DR:** read the diff, plan, review the reply, apply, then merge. An apply stops if the changes its fingerprint covers differ from the ones reviewed.
