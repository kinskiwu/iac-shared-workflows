# Technical design: plan and apply from pull request comments

## Summary

**Two reusable GitHub Actions workflows run OpenTofu or Terraform plan and apply from pull request comments, with no server.** They serve a repo with one owner, who reviews every change, including those that bots and coding agents write. The owner reads the plan on the pull request, then comments one line to apply it. No agent's own GitHub App gets a credential.

**The hard part: a plan runs the pull request's own code before anyone approves it.** OpenTofu loads the branch's providers and [reads its data sources while planning](https://opentofu.org/docs/language/data-sources/). Only the owner's reading of the diff can catch hostile code.

The README shows [the parts](../README.md#architecture) and [one change from comment to merge](../README.md#how-it-works). The [threat model](threat-model.md) covers the threats, accepted risks and known limits. [Verification](verification.md) lists what is proven and what is not.

## Goals and limits of scope

- One caller file connects a repo.
- Only the owner's comment or a scheduled [drift](#drift) check can get a cloud credential.
- No cloud key is stored in GitHub or in a repo.
- Nothing costs money beyond GitHub Pro, within [Google Cloud's free tier](google-cloud.md#1-create-the-project). Private repos still draw on [the account's included Actions usage](https://docs.github.com/en/billing/concepts/product-billing/github-actions).

Out of scope: teams, organizations, a server, a web UI, locks across pull requests, automatic merge, stored plans, and GitHub secrets. The [`agent-safeguards`](https://github.com/kinskiwu/agent-safeguards) kit runs the pull request checks.

A **target** is one root folder and its two GitHub environments, `<target>-plan` and `<target>`. The caller, such as [`iac.yml`](../.github/workflows/iac.yml), runs one matrix job per target.

## Why not an existing tool

The alternatives are Terraform automation and collaboration software (TACOS), such as Atlantis and OpenTaco, and ready-made actions.

**Chosen: two reusable workflows, built here.** GitHub Actions already has the pull request, a queue and a short-lived identity for each run. There is nothing to host. It has two costs:

- **Every bug and security fix is the owner's to make.**
- **Nothing locks a target between pull requests.** Atlantis [locks a directory from plan until merge](https://www.runatlantis.io/docs/locking.html). Here the owner [finishes one pull request before planning the next](threat-model.md#two-pull-requests-at-once).

| Alternative | Why not |
|---|---|
| [`dflook/terraform-github-actions`](https://github.com/dflook/terraform-github-actions/tree/main/terraform-apply) | The closest one: no server, and it plans again before it applies. It runs pull request code in the same job as a token that can write to the pull request. Its docs leave who may comment to the caller |
| OpenTaco without its backend | It locks a project to one pull request, but a clashing apply fails instead of waiting in a queue ([backendless mode](https://docs.opentaco.dev/ce/howto/backendless-mode)) |
| OpenTaco with its backend | Needs several services with PostgreSQL ([self-hosting](https://docs.opentaco.dev/self-hosting/docker-compose.md)), and a WorkOS account ([configuration](https://docs.opentaco.dev/self-hosting/configuration.md)) |
| Atlantis | A server to run, usually with credentials to the infrastructure. Its docs advise against using it on public repos ([security](https://www.runatlantis.io/docs/security.html)) |
| tfaction | Applies when the pull request merges ([overview](https://suzuki-shunsuke.github.io/tfaction/docs/overview)) |
| Stategraph | A hosted service, or a container with PostgreSQL ([cloud](https://stategraph.com/docs/get-started/quickstart/cloud), [self-hosting](https://stategraph.com/docs/admin/self-hosting)) |

## The three main decisions

### 1. Plan again instead of storing the plan

**Apply never trusts a stored plan.** It plans again at the reviewed commit and compares the two fingerprints. If they match, it applies the plan it just made.

- A saved plan [may hold secrets in cleartext](https://opentofu.org/docs/cli/commands/plan/), so it never leaves the job.
- Another workflow in the repo could forge a stored record. The owner's comment carries the commit and the fingerprint instead.

The fingerprint catches a live system, a state or an input that changed after the review. It has [known limits](threat-model.md#the-fingerprint) and these costs:

- **It needs a repeatable plan.** A resource that uses `plantimestamp()` gets a new fingerprint on every run, so it can never be applied.
- **It can refuse some deletes every time.** A deleted object without an `id` is compared by all its settings. One that two sign-ins read differently, such as `etag`, blocks the apply.
- **Every apply takes three plans:** one to review, one to compare and one to confirm.

### 2. Split each command into three jobs

**The job that runs pull request code cannot write to the repo or its pull requests.** The two jobs that can write to the pull request never check out code.

![The gate job has contents: read and pull-requests: write, and checks out no code. The run job has contents: read and id-token: write, and is the only one that runs pull request code. The report job has pull-requests: write, treats the run job's output as untrusted and posts the reply.](images/job-boundaries.svg)

Pull request code can only hand text to the report job. By default, a comment run also [cannot write to the default branch's cache](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching#cache-access-for-low-trust-workflow-triggers).

**The split does not protect the run job's own identity.** See [what pull request code can reach](threat-model.md#pull-request-code).

### 3. Apply before merge, on the owner's comment

**The owner applies from the pull request, then merges.** A failed apply can be fixed on the same branch.

| Option | Verdict | Reason |
|---|---|---|
| Before merge, from a comment | **Chosen** | Code is applied before it reaches `main`, and one page shows the whole change |
| After merge, by manual dispatch with a pasted fingerprint | Rejected | `main` can hold code that never applied. The owner leaves the pull request to apply |
| Automatically on merge | Rejected | Whoever merges triggers the apply, and nothing ties it to a reviewed plan |

**Nothing forces this order.** A pull request can be merged without an apply. An applied one must be merged at once, or `main` falls behind the live system.

## How it works

The setup guide lists [the comments](setup.md#comments), and [troubleshooting](troubleshooting.md) explains the replies.

### Gate

The gate fails unless the caller's `tool` input is `tofu` or `terraform`. Then it reads the first line of the comment. It ignores an edited or deleted comment, a comment by anyone but the owner, and one for another target. It neither reacts nor replies.

A recognised command gets an eyes reaction. If the reaction fails, the command still runs. Then these rules run in order, and the first failure is the reply:

| Rule | Commands | Check |
|---|---|---|
| `rerun` | Both | The run is on its first attempt, [not a re-run](threat-model.md#re-runs) |
| `command` | Both | The line has exactly the expected words |
| `same-repo` | Both | The branch is in this repo, not a fork |
| `head` | `/apply` | The commit in the comment is the pull request's head |
| `mergeable` | `/apply` | The pull request is open and has no conflicts |
| `undiverged` | `/apply` | The base is the default branch, and the branch is not behind it |
| `approved` | `/apply` | The owner's latest review approves that commit |

- **`head`** runs again after the wait for `mergeable`, because a push may land meanwhile.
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

Unchanged settings stay out, because two sign-ins can read one differently, such as a GitHub repository's `etag`. Ignoring named settings instead would tie the filter to one provider.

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
2. Compare the new fingerprint with the one in the comment. On a mismatch, apply nothing and reply with the new plan.
3. Apply that saved plan. The tool refuses it if the state changed since step 1.
4. Plan again. The job fails unless nothing is left to change.

**Nothing rolls back.** If an apply fails or is cancelled, the reply warns that changes may be partly applied. When the first attempt reports that it skipped the apply step, the reply says the apply never started. Without that report, or on a re-run of the run job, it keeps the warning.

### Report

**The report job treats the run job's output as untrusted.** It checks the form of the counts and the fingerprint, and fences the plan text. The commit and the pull request number come from the gate.

- Plan text over 60,000 bytes is cut at a line end, because a half line could hold part of a masked value.
- GitHub [drops an output](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idoutputs) that holds one. The reply then says the text was withheld.

### Concurrency and time limits

- **Plan:** a newer plan of the same target and pull request cancels the running one. The limit is 30 minutes.
- **Apply:** a newer apply never cancels a running one. Up to 100 per target [wait in a queue](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#concurrency). The limit is 60 minutes.
- **Gate and report:** these have no group, and a limit of 5 minutes.

The groups sit on the run job, so a stranger's comment cannot cancel the owner's run.

### Drift

**Drift** is a live change that the code does not have. On a `schedule` event, `plan.yml` fails when the plan has changes. It needs remote state, because local state is lost when a job ends. The [guide](google-cloud.md#the-weekly-check) schedules it weekly.

## Google Cloud access

A run signs in with an OIDC token: a short-lived, signed statement from GitHub about which run is asking. Google checks each sign-in, so a changed or misused workflow elsewhere gets no identity. It cannot see the approval, the commit or the fingerprint. Only the gate checks those.

### Who can reach what

![Each run job trades a short-lived OIDC token for one service account. The plan pool accepts plan.yml and leads to an account that reads the state and a read-only key. The apply pool accepts apply.yml and leads to an account that writes the state and reads the admin key.](images/cloud-sign-in.svg)

**Code you haven't approved can reach the read-only side only.** It can still read the state and the read-only key, and [send them elsewhere](threat-model.md#pull-request-code). Reading the diff before `/plan` is the guard.

**Keep write-capable credentials out of the state.** A plan can read the state, so one stored there defeats the split.

**No agent's GitHub App gets a credential, and neither does the owner's GitHub login.** The code an agent writes still runs beside both credentials. Each target has two service accounts:

| Account | Can | Guarded by |
|---|---|---|
| Plan | Read state and its plan secret | The owner's `/plan` comment, or the schedule |
| Apply | Write state, read its apply secret, manage the target's resources | The owner's approval and `/apply` comment |

[`modules/gcp-trust`](../modules/gcp-trust) creates the pools, providers, service accounts and bindings. The consumer's own trust root creates the state buckets and secrets.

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
- The job masks every value, and [masking has limits](threat-model.md#pull-request-code). Public names, such as `GITHUB_OWNER`, therefore stay out of the secret.

The [guide](google-cloud.md#5-add-the-inputs-to-your-caller) lists the three inputs and shows the whole setup.

## Terraform support

The `tool` input picks OpenTofu, the default, or Terraform. The version comes from the consumer's `mise.toml`.

**Plan, apply, the stale-plan refusal and the fingerprint behaved the same with both tools.** Terraform 1.17.3 and OpenTofu 1.13.13 differ in three ways that matter here:

- **Actions exist in Terraform only.** An [`action` block](https://developer.hashicorp.com/terraform/language/block/action) runs a provider's operation, such as a command. The plan's JSON lists it outside `resource_changes`, so the fingerprint reads `action_invocations` too. An action that changed after the review is not applied.
- **Lock files do not carry over.** The default registry differs between [Terraform](https://developer.hashicorp.com/terraform/language/providers/requirements) and [OpenTofu](https://opentofu.org/docs/language/providers/requirements/). With the other tool's lock file, `init` fails.
- **Fingerprints may not carry over.** The two tools record some changes differently, so plan again after a target switches tools.

## Other decisions

### Who may apply

**Chosen: only the repo owner.** It works the same on public and private repos, with nothing to run.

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
| Shared composite actions | A commit cannot hold its own SHA, so each release would take two commits |
| One workflow with a mode input | Google could not tell plan from apply by file path |
| A shared checks workflow | It would repeat what the `agent-safeguards` kit already runs |

### Behaviour

- **Agents** never approve their own pull requests, and their GitHub Apps hold no credential or admin power.
- **Comments posted with the owner's token** are not refused. This is an [accepted risk](threat-model.md#who-can-run-the-workflows).
- **Re-runs:** a comment run is never re-run, because a new comment does the same job.
- **Newer commits:** `/plan` does not refuse a commit newer than the comment. The reply names the commit.

## Verification

CI proves the fingerprint and the stale-plan refusal with both tools, and the gate rules and the secret handling. Live runs prove the comment flow, the Google Cloud sign-in and applies against a remote state.

**Not proven live:** any refusal by the apply pool, Google's refusal of a re-run, and a scheduled sign-in. [Verification](verification.md) gives the evidence for each claim and lists every gap.

### Live tests

[Seven live tests](verification.md#live-tests) cover Google Cloud, in a private repo that manages GitHub settings.

## Releases

- **`main`** takes changes only from pull requests that pass the `check` job. It requires no approval. A merge here changes nothing for a consumer until its owner [checks the new commit](setup.md#check-the-pinned-commit) and moves the pin.
- **Tags** are `vX.Y.Z` on `main`. A breaking input change is a major release.
- **Consumers** pin each workflow by full commit SHA. The commit [must be on `main`](setup.md#check-the-pinned-commit). To roll back, they pin the previous one.
- **Renovate** can bump a SHA pin, [if a version comment follows it](https://docs.renovatebot.com/modules/manager/github-actions/).

**TL;DR:** the owner plans and applies from pull request comments. Reading the diff guards against bad code, and the fingerprint guards against change since the review.
