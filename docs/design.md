# Technical design: plan and apply from pull request comments

| | |
|---|---|
| **Status** | v0.1 is released. v0.2 is built and not released. Its Google sign-in and secret reading have not run against real Google Cloud. Later releases are approved and not built |
| **Author and approver** | Kinski Wu |
| **Approved** | 2026-12-24 |
| **Code** | [`plan.yml`](../.github/workflows/plan.yml), [`apply.yml`](../.github/workflows/apply.yml), [`iac.yml`](../.github/workflows/iac.yml), [`selftest.yml`](../.github/workflows/selftest.yml) |
| **Related** | [README](../README.md) and [setup](setup.md) for use, [threat model](threat-model.md) for every threat and control, [Google Cloud](google-cloud.md) for sign-in |

## Summary

**Two reusable GitHub Actions workflows run OpenTofu or Terraform plan and apply from pull request comments, with no server.** They serve one repo owner whose coding agents write infrastructure code. The owner reads the plan on the pull request, then comments one line to apply it. No agent is given a credential.

The hard part is that a plan runs the pull request's own code. OpenTofu loads the branch's providers and [reads its data sources while planning](https://opentofu.org/docs/language/data-sources/). That code may come from an agent, and nobody has merged it yet.

Each risk therefore has its own control:

| Risk | Control | State |
|---|---|---|
| Hostile code is applied | The owner reads the diff and approves that exact commit. The gate checks the approval | Built. Skipped on the owner's own pull requests |
| The planned changes differ after the review | Apply plans again and compares a fingerprint of the changes | Built |
| Pull request code writes to the repo or its pull requests | It runs in a job with a read-only GitHub token | Built |
| The wrong run gets a cloud identity | Google checks the workflow file, the branch, the event and the actor | Built, not run live |

**The fingerprint does not detect hostile code.** Only the owner's reading of the diff covers that, and no software can check that it happened. During `/plan`, the code runs before any approval.

### What exists today

| State | What it covers |
|---|---|
| Built, and run live | `/plan` and `/apply` with both tools, on this repo's test fixtures, which use built-in resources and local state. The re-run refusal, and ignoring an agent App's `/plan` |
| Built, not run live | The drift check, the fork refusal, a stranger's comment, queued applies, Google Cloud sign-in, and reading a real secret |
| Never tried | A provider from a registry, and a remote state backend with a lock |
| Planned | Terragrunt in v0.3 |

[Verification](#verification) lists the evidence.

## Goals and limits of scope

- Plan and apply run from pull request comments, in the Atlantis style.
- Only the owner's comment or a drift schedule can get a cloud credential, from v0.2. A re-run gets none, because the [gate](#gate) and Google refuse it.
- One caller file onboards a repo.
- No cloud key is stored anywhere.
- A caller picks OpenTofu or Terraform for each target. Terragrunt Stacks follow in v0.3.
- Nothing costs money beyond GitHub Pro. Private repos still draw on [the account's included Actions usage](https://docs.github.com/en/billing/concepts/product-billing/github-actions).

These are out of scope:

- A group, a team or a GitHub organization that decides who may apply.
- A backend service, a web UI, or locks across pull requests.
- Automatic merge, apply after merge, label triggers and manual-dispatch triggers.
- Stored plan files, plan artifacts and GitHub secrets.
- Pull request checks. The [`agent-safeguards`](https://github.com/kinskiwu/agent-safeguards) kit runs them.

## One change, start to end

```mermaid
sequenceDiagram
    actor O as Owner
    box Can write to GitHub
        participant G as Gate job
        participant P as Report job
    end
    box Runs PR code
        participant R as Run job
    end
    Note over O: Reads the diff
    O->>G: /plan alpha
    G->>R: commit to plan
    R->>P: plan text, counts, fingerprint
    P->>O: plan and apply line
    Note over O: Reads the plan<br/>Approves the commit
    O->>G: /apply alpha <commit> <fingerprint>
    G->>G: check head, conflicts, base, approval
    G->>R: reviewed commit and fingerprint
    R->>R: plan again, compare fingerprints
    alt Same fingerprint
        R->>R: apply that plan, then plan again
        R->>P: applied
    else Different fingerprint
        R->>P: nothing applied, new plan
    end
    P->>O: result
    Note over O: Merges
```

A **target** is one root folder and its two GitHub environments, `<target>-plan` and `<target>`. The caller, such as [`iac.yml`](../.github/workflows/iac.yml), runs one matrix job per target.

A comment run [always uses the workflow file on the default branch](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#issue_comment). A pull request cannot change its own caller or the pinned version.

## The three main decisions

### 1. Plan again instead of storing the plan

**Apply never trusts a stored plan.** It plans again at the reviewed commit and compares the two fingerprints. If they match, it applies the plan it just made.

There were two reasons to store nothing:

- A saved plan [may hold secrets in cleartext](https://opentofu.org/docs/cli/commands/plan/), so it never leaves the job.
- Any workflow in the repo could forge a stored record of the plan. The owner's comment carries the commit and the fingerprint instead.

The fingerprint catches a live system, a state or an input that changed after the review. Another pull request's apply can be the cause. If it altered a change this one would make, nothing is applied.

**This is not proof against hostile code.** Pull request code runs in both jobs and can forge the plan text and the fingerprint. In the apply job, it runs before the comparison.

The comparison also has costs:

- **It covers only what changes.** A move or an output edit keeps the same fingerprint.
- **It ignores a setting that is not changing.** A live change to such a setting does not stop an apply.
- **A delete of an object with an `id` is named by that ID only.** A live change to its settings does not stop the delete.
- **A delete of an object without an `id` compares every setting.** A setting that two sign-ins read differently, such as `etag`, refuses that apply every time.
- **It cannot show unknown values.** A value marked "known after apply" is compared as unknown, without its old value.
- **It needs a repeatable plan.** A resource that uses `plantimestamp()` gets a new fingerprint on every run, so it can never be applied.
- **Every apply takes three plans:** one to review, one to compare and one to confirm.

### 2. Split each command into three jobs

**The job that runs pull request code cannot write to the repo or its pull requests.** The two jobs that can write never check out code.

| Job | GitHub token | Checks out code |
|---|---|---|
| Gate | `contents: read`, `pull-requests: write` | No |
| Run | `contents: read`, `id-token: write` | Yes, at the commit the gate allowed |
| Report | `pull-requests: write` | No |

With one job, pull request code could take the write token and post its own replies. With three, it can only hand text to the report job, which treats that text as untrusted. By default, a comment run also [cannot write to the default branch's cache](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching#cache-access-for-low-trust-workflow-triggers).

**The split does not protect the run job's own identity.** `id-token: write` lets pull request code request a GitHub OIDC token. The workflows sign in nowhere in v0.1, but a cloud that already trusts the repo's tokens may accept it.

From v0.2, the run job also holds a cloud credential. Approval guards the apply identity. Only the owner's `/plan` comment guards the plan identity, so the owner must read the diff first.

### 3. Apply before merge, on the owner's comment

**The owner applies from the pull request, then merges.** The plan, the approval, the apply and the result stay on one page. A failed apply can be fixed on the same branch.

| Option | Verdict | Reason |
|---|---|---|
| Before merge, from a comment | **Chosen** | The code is applied before it reaches `main` |
| After merge, by manual dispatch with a pasted fingerprint | Rejected | `main` can hold code that never applied. The owner leaves the pull request to apply |
| Automatically on merge | Rejected | Whoever merges triggers the apply, and nothing ties it to a reviewed plan |

This order leaves two gaps:

- An applied pull request must be merged at once, or `main` falls behind the live system.
- Nothing forces the order. A pull request can still be merged without an apply.

**One person is the only approver and the only applier.** That fits a personal account and needs no service to run. It gives no separation of duties, so it does not suit a team.

## How it works

The workflow files declare the inputs and outputs. The README lists [the comments](../README.md#comments), and [troubleshooting](troubleshooting.md) covers the replies.

### Gate

The gate reads the first line of the comment and compares numeric GitHub IDs, never logins. It ignores a comment by anyone but the repo owner, and a comment for another target. An ignored comment gets no reaction and no reply.

Before any of that, the gate fails unless the caller's `tool` input is `tofu` or `terraform`.

A recognised command gets an eyes reaction, which is why the gate holds `pull-requests: write`. Then these rules run in order, and the first failure is the reply:

| Rule | Commands | Check |
|---|---|---|
| `rerun` | Both | The run is on its first attempt, not a re-run |
| `command` | Both | The line has exactly the expected words |
| `same-repo` | Both | The branch is in this repo, not a fork |
| `head` | `/apply` | The commit in the comment is the pull request's head |
| `mergeable` | `/apply` | The pull request is open and has no conflicts |
| `undiverged` | `/apply` | The base is the default branch, and the branch is not behind it |
| `approved` | `/apply` | The owner's latest review approves that commit |

- **`head`** comes before the slower checks, so an old apply line gets the right refusal at once. It runs again after `mergeable`, because a push may land meanwhile.
- **`mergeable`** is computed by GitHub in the background. The gate asks up to 5 times, 3 seconds apart.
- **`approved`** ignores later plain comments. It is skipped on a pull request the owner opened, because GitHub does not let authors [approve their own](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/reviewing-changes-in-pull-requests/approving-a-pull-request-with-required-reviews).

A gate refusal leaves the run green. Comment runs report on the default branch, so a red run would mark it as broken.

A re-run of a comment command never plans or applies again. The first two refusals have run live. Google's has not.

1. The gate refuses it.
2. A re-run of only the run job skips the gate. That job's first step then fails, before any checkout.
3. For a caller that signs in, Google refuses it again.

Re-running only the report job runs none of these. It repeats the old reply, and nothing plans or applies.

### Plan

The steps below name `tofu`. With `tool: terraform`, the same steps run `terraform`.

1. Check out the commit without keeping the Git credential.
2. Install the pinned tools from the repo's `mise.toml`, with no cache.
3. Sign in to Google Cloud and load the vendor secrets, if the caller sets those inputs.
4. Run `tofu init` with a read-only lock file.
5. Run `tofu plan` without the state lock, and save the plan inside the job.
6. Compute the fingerprint, the counts and the plan text.

### Fingerprint

The fingerprint is the first 16 hex characters of a SHA-256. It covers these, in a fixed order:

- each change's address and actions
- the settings that change
- each import's ID or identity
- each object's `id`, if it has one
- all settings of a plainly deleted or forgotten object without an `id`
- the Terraform actions

Unchanged settings stay out, because two sign-ins can read one differently. A GitHub repository's `etag` is an example.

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

1. Check out the commit, install tools and run `tofu init`, as for a plan.
2. Run `tofu plan` with the state lock, and save the plan inside the job.
3. Compare its fingerprint with the one in the comment. On a mismatch, apply nothing and reply with the new plan.
4. Apply that saved plan. The tool refuses it if the state changed since step 2.
5. Plan again. The job fails unless nothing is left to change.

### Report

The report job accepts only digits as counts, and only 16 hex characters as a fingerprint. It fences the plan text with more backticks than the text holds. The commit and the pull request number come from the gate, never from the run job.

Plan text over 60,000 bytes is cut, because a comment holds 65,536 characters. The last line within that limit is dropped, even if complete. A half line could hold part of a masked value.

### Concurrency and time limits

| Job | Concurrency group | Behaviour | Limit |
|---|---|---|---|
| Plan run | Target, pull request and the run's branch | A newer plan cancels the running one | 30 minutes |
| Apply run | Target | Applies [wait in a queue](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#concurrency), and none is cancelled | 60 minutes |
| Gate, report | None | | 5 minutes |

The groups sit on the run job, not on the workflow. A stranger's comment therefore cannot cancel the owner's run.

### Drift

On a `schedule` event, `plan.yml` fails when the root has changes. It needs remote state, because local state is lost when a job ends. The [guide](google-cloud.md#the-weekly-check) schedules it weekly.

### Failures

| Failure | Result |
|---|---|
| The caller's `tool` input is not allowed | The gate job fails, and no pull request code runs. There is no reply, only a failed run |
| The gate cannot read the pull request | Nothing runs. There is no reply, only a failed run |
| The run job of a comment command is re-run on its own | Its first step fails, before any checkout. The reply is `Plan failed` or `Apply failed` |
| The eyes reaction fails | A warning in the log. The command still runs |
| `tofu plan` fails | A failed reply with a link to the run. After `/apply`, it also warns of partial changes, because it cannot tell which step failed |
| `tofu apply` fails or is cancelled | The reply warns that changes may be partly applied. Nothing rolls back |
| The plan text holds a masked secret | GitHub [drops the output](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idoutputs). The reply says the text was withheld |

## Risks

The [threat model](threat-model.md) holds the full list.

**Accepted by the owner:**

- One person is the only approver and the only applier.
- Pull request code runs during `/plan`. The owner reads the diff first.
- A commit pushed just before `/plan` can be planned unread. The reply names the planned commit.
- Plan text on a public repo is public. A public consumer holds demo data only.
- A comment by a tool signed in as the owner counts as the owner's. Such a tool could open a pull request and apply it with no approval.

**Known, and not yet decided:**

- **A fingerprint can confirm a guessed secret.** It hashes the plan's JSON, which holds [sensitive values in plain text](https://opentofu.org/docs/cli/commands/show/). Someone who knows the rest of the change could test guesses for a weak secret offline.

## Alternatives

### Engine

| Option | Verdict | Reason |
|---|---|---|
| Own reusable workflows | **Chosen** | Nothing to host. Works with no cloud account. Terragrunt Stacks support is planned, not proven |
| OpenTaco without its backend | Rejected | Needs a lock bucket and a plan bucket. Its docs list no concurrency and failing clashes ([backendless mode](https://docs.opentaco.dev/ce/howto/backendless-mode)). Terragrunt Stacks support is an open request ([digger#1924](https://github.com/diggerhq/digger/issues/1924)) |
| OpenTaco with its backend | Rejected | Needs several services, PostgreSQL, a GitHub App key and a WorkOS account ([self-hosting](https://docs.opentaco.dev/self-hosting/docker-compose.md)) |
| Atlantis | Rejected | A server that holds provider credentials ([deployment](https://www.runatlantis.io/docs/deployment.html)). Its docs call public repos dangerous without hardening ([security](https://www.runatlantis.io/docs/security.html)) |
| tfaction | Rejected | Applies when the pull request merges ([overview](https://suzuki-shunsuke.github.io/tfaction/docs/overview)) |
| Stategraph | Rejected | A hosted service, or a container with PostgreSQL ([self-hosting](https://stategraph.com/docs/admin/self-hosting)) |

The cost of the choice is ownership: every bug and security fix in these workflows is the owner's to make.

### Who may apply

| Option | Verdict | Reason |
|---|---|---|
| Only the repo owner | **Chosen** | One model for public and private repos. Nothing to run |
| An Okta group that fills an environment's reviewer list | Parked | One more click per apply, and it needs the GitHub settings code first |
| A GitHub team in a free organization | Parked | [Teams need an organization](https://docs.github.com/en/organizations/organizing-members-into-teams/about-teams). Reviewer gates cover [public repos only](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) |
| An Okta group written into Google bindings | Parked | More trust code. A removal waits for the next trust apply |
| A service that checks Okta on every apply | Rejected | A credential-minting service to write and patch |

### Workflow structure

| Option | Verdict | Reason |
|---|---|---|
| Two workflows with inline logic | **Chosen** | A release is one commit and one tag. Google can tell plan from apply by file path |
| Shared composite actions | Rejected | A commit cannot hold its own SHA, so each release would take two commits |
| One workflow with a mode input | Rejected | Google could not tell plan from apply by file path |
| A shared checks workflow | Rejected | It would repeat what the `agent-safeguards` kit already runs |

The cost is that the setup steps repeat in both workflows. The self-test runs both.

## Decision record

**Decided by the owner:**

- Comments on the pull request trigger both plan and apply.
- Only the owner's comment counts. There is no group, organization or backend.
- The order is plan, approval of the exact commit, apply, then merge.
- On a pull request the owner opened, the apply comment counts as the approval.
- Agents never approve their own pull requests and never hold a credential or admin power.
- A `tool` input picks OpenTofu or Terraform from v0.2, with OpenTofu as the default.
- The fingerprint covers Terraform actions, so an action that changed after the review is not applied.
- Terragrunt is used in one consumer only, `iac-okta`.
- The gate does not refuse comments posted through a GitHub App or token. This is a known limit.
- The fingerprint covers only what changes, imports and deletes included. Ignoring named fields would tie it to one provider.
- Public names, such as `GITHUB_OWNER`, stay out of the vendor secret.
- A comment run is never re-run. `/plan` does not refuse a commit newer than the comment.
- A consumer's trust root creates its state buckets and secrets. The module does not.
- v0.2.0 is tagged after the [live tests](#live-tests) pass. Until then, `iac-infra` pins a `main` commit.
- This repo becomes public once v0.2 is complete. Until then, the owner's private repos call it through its Actions access setting.
- No role bypasses the ruleset on `main`, because the `agent-safeguards` repo check fails on any bypass.

**Proposed in the design, and approved with it:**

- The command names, and an apply line that carries the commit and the fingerprint.
- The three-job split, and the refusal of fork pull requests.
- Two GitHub environments per target.
- Tool versions from the consumer's `mise.toml`.

## Verification

Every live and self-test run of a plan or apply uses the [test fixtures](../tests/fixture), which hold only `terraform_data` resources.

| Claim | Evidence | Result |
|---|---|---|
| Equal code and state give equal fingerprints | `selftest.yml`, job `verdict` | Passed with both tools |
| A reviewed plan applies and re-plans clean | `selftest.yml`, jobs `apply` and `apply-terraform` | Passed with both tools |
| A wrong fingerprint applies nothing | `selftest.yml`, jobs `apply-stale` and `apply-stale-terraform` | Passed with both tools |
| The tool refuses a plan saved before a state change | `selftest.yml`, job `saved-plan` | Passed with both tools |
| A changed Terraform action changes the fingerprint | `tests/test_tool_input.py`, offline, with a stub plan | Passed. Not tested in a real apply |
| Only `tofu` and `terraform` get past the gate | `tests/test_tool_input.py`, offline | Passed |
| Each gate rule refuses, and odd API values never pass | `tests/test_plan.py`, `tests/test_apply.py`, offline | Passed |
| `/plan` replies for each target | Live, on https://github.com/kinskiwu/iac-shared-workflows/pull/15 | Passed |
| `/apply` is refused without approval, and works with it | Live, on https://github.com/kinskiwu/iac-shared-workflows/pull/15 | Passed, before the replies were reworded and the reaction was added |
| `/plan` and `/apply` comments work with each tool: `alpha` on OpenTofu, `beta` on Terraform | Live, on https://github.com/kinskiwu/iac-shared-workflows/pull/27 | Passed |
| A command gets an eyes reaction | Live, on https://github.com/kinskiwu/iac-shared-workflows/pull/27 | Passed |
| An agent App's `/plan` comment gets no plan and no reply | Live, on https://github.com/kinskiwu/iac-shared-workflows/pull/45 | Passed |
| A stranger's comment on the public repo is ignored | A comment from a second account | Not tested. The repo must be public first |
| An agent App cannot merge without the owner's approval | A ruleset on `main` | Not tested. No ruleset exists |
| The fingerprint names what changes, imports included | `tests/test_fingerprint.py`, offline. `selftest.yml`, jobs `plan-import` and `apply-import` | Passed |
| A re-run of a comment command is refused | `tests/test_plan.py`, `tests/test_apply.py`, offline. Live, on https://github.com/kinskiwu/iac-shared-workflows/pull/45: a whole plan run, and only the run job of an apply | Passed. Google's own refusal has not run |
| Secret values are masked, and bad payloads export nothing | `tests/test_secret.py`, offline. `selftest.yml`, job `secret` | Passed, with a stub `gcloud` and made-up values. A real runner masked them, and withheld an output that held one, or one line of the key |
| The trust conditions and bindings are as written | `tests/test_gcp_trust.py`, with a mocked provider and both tools | Passed. Not run against Google |

The self-test calls the workflows on `push` and `pull_request`, where the gate checks no commenter and no approval. Before each tag, the owner therefore runs `/plan` and `/apply` on a pull request here. Nothing enforces that step.

### Live tests

**Neither Google sign-in nor reading a real secret has run.** These tests need a real project. The owner runs them in `iac-infra`, before v0.2.0 is tagged.

| # | Test | Proves |
|---|---|---|
| 1 | Apply the trust root, then plan it again | Google accepts the conditions, the mappings and the bindings, and no changes are left |
| 2 | `/plan github` replies with the imports | The right plan token gets in, the masked key signs in, and read-only bucket access is enough |
| 3 | On that run, re-run only the run job | Google refuses a re-run that skips the gate |
| 4 | From a throwaway branch, call `plan.yml` on `push` with the target `probe` and the real provider | Google refuses a wrong event and branch. Delete the branch and the environment `probe-plan` after |
| 5 | The apply line works, and the next plan is clean | The right apply token gets in, and `roles/storage.objectUser` is enough. OpenTofu's docs [name Storage Object Admin](https://opentofu.org/docs/language/settings/backends/gcs/) |
| 6 | Start the weekly check once by its schedule | A scheduled token gets in, and the plan is clean |
| 7 | Apply a change to `archive_on_destroy` | Two sign-ins give one fingerprint on real repos |

Two claims stay unproven even then:

- Google's owner check on its own. The gate already stops a stranger's comment, so no such token reaches Google.
- A plan token at the apply pool, and the reverse. The tests check the binding text only.

## Releases

| Release | Adds | Needs |
|---|---|---|
| v0.1 | Both workflows, the replies, the self-test and the docs | No cloud account |
| v0.2 | Google sign-in, vendor secrets, `modules/gcp-trust`, and a `tool` input for Terraform. First consumer: `iac-infra` | A Google Cloud project |
| v0.3 | The value `terragrunt` for `tool`, and a `policy_dir` input for Conftest. Consumer: `iac-okta` | Two Okta orgs |
| v0.4 | `modules/github-repo` moves here from `iac-infra`, where it starts | Two GitHub Apps for settings |
| v1.0 | No new features | Both consumers have run plan, apply and drift |

- **Tags** are `vX.Y.Z` on `main`. A breaking input change is a major release.
- **Consumers** pin each workflow by full commit SHA, with the version in a comment. The commit [must be on `main`](setup.md#check-the-pinned-commit).
- **Rollback:** a consumer pins the previous commit SHA again.

## Terraform support (v0.2)

Both workflows take one optional input, `tool`: `tofu`, the default, or `terraform`. The consumer pins that tool in its own `mise.toml`. v0.3 adds `terragrunt` to the same input.

Terraform documents the pieces the workflows depend on:

- [saved plans and `-detailed-exitcode`](https://developer.hashicorp.com/terraform/cli/commands/plan)
- [`-lockfile=readonly`](https://developer.hashicorp.com/terraform/cli/commands/init)
- [`resource_changes` in the plan's JSON](https://developer.hashicorp.com/terraform/internals/json-format), which the fingerprint reads

Matching documentation does not prove matching behaviour, so the self-test runs both tools. **Plan, apply, the stale-plan refusal and the fingerprint behaved the same with both.** [Verification](#verification) lists the evidence.

Terraform 1.17.3 and OpenTofu 1.13.13 differ in three ways that matter here:

- **Actions exist in Terraform only.** An [`action` block](https://developer.hashicorp.com/terraform/language/block/action) runs a provider's operation, such as a command, around a resource change. The plan's JSON lists it outside `resource_changes`, so the fingerprint reads `action_invocations` too. The counts in a reply leave actions out, but the plan text shows them.
- **Lock files do not carry over.** A short provider name means [`registry.terraform.io`](https://developer.hashicorp.com/terraform/language/files/dependency-lock) in Terraform and [`registry.opentofu.org`](https://opentofu.org/docs/language/providers/requirements/) in OpenTofu. With a lock file from the other tool, the read-only `init` fails.
- **Fingerprints may not carry over.** The two tools record some changes differently, so plan again after a target switches tools.

## Google Cloud access (v0.2)

**This is built, and it has not run against real Google Cloud.**

In v0.1, the workflow alone decides who may apply. In v0.2, Google also checks each sign-in, so a changed or misused workflow in another place gets no identity. Google cannot see the approval, the commit or the fingerprint. The gate still checks those.

### Identities

| Identity | Can | Gets a credential |
|---|---|---|
| The owner's GitHub login | Comment, approve, merge | Never directly |
| The agent's GitHub App | Push branches, open pull requests | Never |
| Plan service account, one per target | Read state and its plan secret | Through pool `github-plan` |
| Apply service account, one per target | Write state, read its apply secret, manage the target's resources | Through pool `github-apply` |

**Agent-written code still runs beside these credentials.** During `/plan` it could read the state and the plan secret, and send them elsewhere. The plan identity cannot write, but what it can read is exposed to any code the owner plans.

### Trust conditions

`modules/gcp-trust` creates the pools, providers, service accounts and bindings.

Pool `github-plan` accepts a token only when all of this holds:

```
assertion.repository_owner_id == '<owner id>' &&
assertion.job_workflow_ref.split('@')[0] == '<owner>/iac-shared-workflows/.github/workflows/plan.yml' &&
assertion.ref == 'refs/heads/main' &&
(assertion.event_name == 'schedule' ||
 (assertion.event_name == 'issue_comment' && assertion.actor_id == '<owner id>')) &&
assertion.run_attempt == '1'
```

Pool `github-apply` accepts a token only when all of this holds:

```
assertion.repository_owner_id == '<owner id>' &&
assertion.job_workflow_ref.split('@')[0] == '<owner>/iac-shared-workflows/.github/workflows/apply.yml' &&
assertion.ref == 'refs/heads/main' &&
assertion.event_name == 'issue_comment' &&
assertion.actor_id == '<owner id>' &&
assertion.run_attempt == '1'
```

Both pools accept `main` only, so a consumer's default branch must be `main`.

**Both conditions refuse a re-run**, by the token's [`run_attempt` claim](https://docs.github.com/en/actions/reference/security/oidc). This also covers a re-run that skips the gate.

Each provider maps `google.subject`, which [Google requires](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines), and one attribute for the bindings:

```
google.subject = assertion.sub
attribute.target = assertion.repository_id + ':' + assertion.environment
```

It also maps the six claims that the conditions use, each to an attribute of the same name. [`google-github-actions/auth` asks for this](https://github.com/google-github-actions/auth/blob/v3.1.0/README.md).

Each service account is bound to one value of `attribute.target`. For target `staging`, the plan account gets `<repo id>:staging-plan` and the apply account gets `<repo id>:staging`.

**The module owns the whole `roles/iam.workloadIdentityUser` role on each account.** It uses `google_service_account_iam_binding`, so an apply removes other members that hold the role without a condition.

- **Two pools:** a principal identifier [names a pool and no provider](https://docs.cloud.google.com/iam/docs/principal-identifiers). One pool for both would let a plan token match an apply binding.
- **Numeric IDs:** Google advises the `*_id` claims, which [cannot be reused](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines).
- **Owner ID:** it is an input to the module. The consumer supplies it.
- **Workflow version:** the conditions check the file path and drop the ref. The caller's SHA pin on `main` decides which version runs.

### Vendor secrets

Vendor keys live only in Secret Manager. The job reads them at run time through its service account.

- One secret holds one JSON object of environment variables. JSON can carry a multi-line private key.
- The job masks every value, then exports each key.
- The self-test proves the masks on a real runner, with a stub `gcloud`. `tests/test_secret.py` covers refused payloads.

### New inputs for Google Cloud

| Input | Meaning |
|---|---|
| `workload_identity_provider` | The pool provider's full name. Empty skips Google sign-in |
| `service_account` | The identity to act as |
| `secret` | The Secret Manager version with the vendor credentials. Optional |

A consumer's caller also gains a weekly `schedule`, so drift checks start with v0.2. Its environments are limited to `main`. The [guide](google-cloud.md) shows the whole setup.

### Consumers

| Consumer | Tool | Targets | Notes |
|---|---|---|---|
| `iac-infra`, private | OpenTofu | `github` | Its trust root is not a target. The owner applies it by hand |
| `iac-okta`, public, from v0.3 | Terragrunt Stacks | `staging`, `production` | One target per stack. The fallback is one target per unit |

## Open questions

| Question | Answer now | Settled by |
|---|---|---|
| Does a comment run's token name the commenter as `actor_id`? | GitHub's docs say the actor [triggered the run](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts). They do not name comments | Live test 2 |
| What is `job_workflow_ref` for a call pinned by SHA? | The path, `@`, then the ref. The docs show no such token. The condition drops everything after `@` | Live test 2 |
| Do the `attribute.target` mapping and its binding work? | Google documents [the binding's form](https://docs.cloud.google.com/iam/docs/principal-identifiers), and nothing on a colon in the value | Live tests 1 and 2 |
| Do both conditions accept the right token and refuse the wrong ones? | Google documents [`split` for mappings](https://docs.cloud.google.com/iam/docs/workload-identity-federation), not for conditions | Live tests 1 to 6 |
| Does Renovate bump a workflow pinned by SHA? | Yes, [if a version comment follows the SHA](https://docs.renovatebot.com/modules/manager/github-actions/). Renovate must be able to read this private repo | A look after v0.2.0 is tagged |
| Can Terragrunt Stacks units plan and apply with saved plans? | Not known | v0.3 |
| Which Terragrunt and OpenTofu versions work together? | Not known | v0.3 |

**TL;DR:** the owner plans and applies from pull request comments. Reading the diff guards against bad code, and the fingerprint guards against change since the review. v0.2 is built and not released, and its Google sign-in has not run live.
