# Technical design: plan and apply from pull request comments

| | |
|---|---|
| **Status** | Built, in v0.1.0. v0.2 and later are approved and not built |
| **Author and approver** | Kinski Wu |
| **Approved** | 2026-12-24 |
| **Built** | 2026-12-24 |
| **Code** | [`plan.yml`](../.github/workflows/plan.yml), [`apply.yml`](../.github/workflows/apply.yml), [`iac.yml`](../.github/workflows/iac.yml), [`selftest.yml`](../.github/workflows/selftest.yml) |
| **Related** | [README](../README.md) for use, [threat model](threat-model.md) for security |

This document records what the feature does, how it works and why it was built this way.

## Summary

**Two reusable GitHub Actions workflows run OpenTofu plan and apply from pull request comments, with no server.**

- `/plan` replies with a plan for each target. A plan with changes ends in an apply line, which names the commit and a fingerprint.
- `/apply` runs only for the repo owner, at that commit, if a new plan has the same fingerprint.
- v0.1 needs no cloud account. v0.2 adds Google Cloud credentials that agents are never given.

## Problem

AI agents write infrastructure code in several repos, and one person reviews and applies it. That needs four things:

- A plan the reviewer can read on the pull request.
- Proof that what is applied is what was reviewed.
- No cloud or vendor credential within an agent's reach.
- Nothing to host, patch or pay for.

Existing tools miss at least one of these. See [Alternatives](#alternatives).

## Goals

- Plan and apply run from pull request comments, in the Atlantis style.
- Only the owner's comment or a drift schedule can get a cloud credential.
- One caller file onboards a repo.
- No cloud key is stored anywhere.
- Plain OpenTofu and Terragrunt Stacks are both served, Terragrunt from v0.3.
- Cost is $0 beyond GitHub Pro.

## Non-goals

- A group, a team or a GitHub organization that decides who may apply.
- A backend service or a web UI.
- Pull request checks. The [`agent-safeguards`](https://github.com/kinskiwu/agent-safeguards) kit runs them.
- Locks across pull requests, and automatic merge after apply.
- Apply after merge, label triggers and manual-dispatch triggers.
- Stored plan files, plan artifacts and GitHub secrets.

## Architecture

```mermaid
%%{init: {'theme':'base','flowchart':{'htmlLabels':false,'wrappingWidth':760}}}%%
flowchart TD
    C["Owner comments /plan or /apply on a pull request"]
    I["iac.yml on the default branch<br/>One matrix job per target"]
    G["Gate job<br/>No checkout. Checks the comment and the pull request"]
    R["Run job<br/>Runs pull request code. Read-only token"]
    P["Report job<br/>No checkout. Checks the run job's output, then replies"]
    X["No reply"]
    C --> I --> G
    G -->|allowed| R
    G -->|refused| P
    G -->|ignored| X
    R --> P
```

| Part | Purpose |
|---|---|
| `plan.yml`, `apply.yml` | The reusable workflows. All logic is inline Bash |
| `iac.yml` | This repo's caller. It serves the two fixture targets |
| `selftest.yml` | Runs both workflows on `main` and on each pull request from this repo, with no cloud |
| `tests/` | Offline tests of the gate, run and report scripts, and the fixture roots |

A comment run [always uses the workflow file on the default branch](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#issue_comment). So a pull request cannot change its own caller or the pinned version.

### Why three jobs

**The job that runs pull request code cannot write to GitHub.** It can request an OIDC token, which nothing trusts until v0.2. The jobs that write never check out code.

| Job | Token | Checks out code |
|---|---|---|
| Gate | `contents: read`, `pull-requests: write` | No |
| Run | `contents: read`, `id-token: write` | Yes, at the commit the gate allowed |
| Report | `pull-requests: write` | No |

## Interface

A **target** is one root folder and its two GitHub environments, `<target>-plan` and `<target>`.

| Comment | Effect |
|---|---|
| `/plan` | Plans every target in the caller |
| `/plan <target>` | Plans one target |
| `/apply <target> <commit> <fingerprint>` | Applies one target, at that commit, if the changes still match |

| Input | Workflow | Meaning |
|---|---|---|
| `target` | Both | The name used in comments and environments |
| `root` | Both | The folder to run in |
| `fingerprint` | `apply.yml` | The reviewed plan, for `push` and `pull_request` only. A comment names its own |

| Output | Workflow | Values |
|---|---|---|
| `outcome` | `plan.yml` | `changes`, `clean`, `refused`, `skipped`, or empty if `tofu plan` fails |
| `outcome` | `apply.yml` | `applied`, `stale`, `refused`, `skipped`, or empty on failure |
| `fingerprint` | `plan.yml` | 16 hex characters |

The README lists [every reply and its fix](../README.md#operate).

## Detailed design

### Gate

The gate compares numeric GitHub IDs, never logins. It reads only the first line of the comment.

It ignores a comment by anyone but the repo owner, and a comment for another target. An ignored comment gets no reaction and no reply. Otherwise it adds an eyes reaction, then checks these rules in order:

| Rule | Commands | Check |
|---|---|---|
| `command` | Both | The line has exactly the expected words |
| `same-repo` | Both | The branch is in this repo, not a fork |
| `head` | `/apply` | The commit in the comment is the pull request's head |
| `mergeable` | `/apply` | The pull request is open and has no conflicts |
| `undiverged` | `/apply` | The base is the default branch, and the branch is not behind it |
| `approved` | `/apply` | The owner's latest review approves that commit |

- **`mergeable`:** GitHub computes this value in the background. The gate asks up to 5 times, 3 seconds apart.
- **`head`:** the gate checks it again after that wait, because a push may land meanwhile.
- **`approved`:** a later plain comment does not withdraw an approval. The rule is skipped on a pull request the owner opened, because GitHub does not let authors [approve their own](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/reviewing-changes-in-pull-requests/approving-a-pull-request-with-required-reviews).

A refusal leaves the run green. Comment runs report on the default branch, so a red run would mark it as broken.

### Plan

1. Check out the commit without keeping the Git credential.
2. Install the pinned tools from the repo's `mise.toml`, with no cache.
3. Run `tofu init` with a read-only lock file.
4. Run `tofu plan` without the state lock, and save the plan inside the job.
5. Compute the fingerprint, the counts and the plan text.

**The plan file never leaves the job.** A saved plan [may hold secrets in cleartext](https://opentofu.org/docs/cli/commands/plan/).

### Fingerprint

The fingerprint is the first 16 hex characters of a SHA-256. It covers the resource changes, sorted by address:

```bash
tofu show -json tfplan |
  jq -cS '[.resource_changes[]? | select(.change.actions != ["no-op"] and .change.actions != ["read"])
           | {address, change}] | sort_by(.address)' | sha256sum
```

**No plan record is stored.** The owner's comment carries the commit and the fingerprint. Any workflow in the repo could forge a stored record.

### Apply

1. Check out the commit, install tools and run `tofu init`, as for a plan.
2. Run `tofu plan` while holding the state lock.
3. Compare its fingerprint with the one in the comment. On a mismatch, apply nothing and reply with the new plan.
4. Apply that saved plan file.
5. Plan again. The job fails unless nothing is left to change.

### Report

The report job treats every value from the run job as untrusted, because pull request code runs there.

- It accepts only digits as counts, and only 16 hex characters as a fingerprint.
- It fences the plan text with more backticks than the text holds.
- It takes the commit and the pull request number from the gate, never from the run job.

Plan text is cut at 60,000 bytes, because a comment holds 65,536 characters. It is a `diff` block, so added lines show green and removed lines red.

### Concurrency and time limits

| Job | Concurrency group | Behaviour | Limit |
|---|---|---|---|
| Plan run | Target, pull request and ref | A newer plan cancels the running one | 30 minutes |
| Apply run | Target | Applies [wait in a queue](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#concurrency), and none is cancelled | 60 minutes |
| Gate, report | None | | 5 minutes |

The groups sit on the run job, not on the workflow. A stranger's comment therefore cannot cancel the owner's run.

### Drift

On a `schedule` event, `plan.yml` fails when the root has changes. No caller uses this in v0.1, because local state is lost when a job ends.

## Failure handling

| Failure | Result |
|---|---|
| The gate cannot read the pull request | Nothing runs. There is no reply, only a failed run |
| The eyes reaction fails | A warning in the log. The command still runs |
| `tofu plan` fails | A failed reply with a link to the run. After `/apply`, it also warns of partial changes |
| The changes differ from the reviewed plan | Nothing is applied. The reply holds the new plan and apply line |
| `tofu apply` fails or is cancelled | The reply warns that changes may be partly applied |
| The state changed after the plan was saved | OpenTofu refuses the saved plan |
| The plan text holds a masked secret | GitHub [drops the output](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idoutputs). The reply says the text was withheld |

## Security

The [threat model](threat-model.md) owns the threats, controls and known limits. These accepted risks shaped the design:

- **One person is the only approver and the only applier.**
- **Pull request code runs during `/plan`.** The owner reads the diff first.
- **A commit pushed just before `/plan` can be planned unread.** The reply names the planned commit.
- **Plan text on a public repo is public.** A public consumer holds demo data only.
- **A comment by a tool signed in as the owner counts as the owner's.**

## Alternatives

### Engine

| Option | Verdict | Reason |
|---|---|---|
| Own reusable workflows | **Chosen** | Nothing to run. Works with no cloud account. Can serve Terragrunt Stacks |
| OpenTaco without its backend | Rejected | Needs a lock bucket and a plan bucket. Its docs list no concurrency and failing clashes ([backendless mode](https://docs.opentaco.dev/ce/howto/backendless-mode)). Terragrunt Stacks support is an open request ([digger#1924](https://github.com/diggerhq/digger/issues/1924)) |
| OpenTaco with its backend | Rejected | Needs several services, PostgreSQL, a GitHub App key and a WorkOS account ([self-hosting](https://docs.opentaco.dev/self-hosting/docker-compose.md)) |
| Atlantis | Rejected | A server that holds provider credentials ([deployment](https://www.runatlantis.io/docs/deployment.html)). Its docs call public repos dangerous without hardening ([security](https://www.runatlantis.io/docs/security.html)) |
| tfaction | Rejected | Applies when the pull request merges ([overview](https://suzuki-shunsuke.github.io/tfaction/docs/overview)) |
| Stategraph | Rejected | A hosted service, or a container with PostgreSQL ([self-hosting](https://stategraph.com/docs/admin/self-hosting)) |

### When to apply

| Option | Verdict | Reason |
|---|---|---|
| Before merge, from a comment | **Chosen** | `main` holds only code that applied cleanly. The whole review stays on one page |
| After merge, by manual dispatch with a pasted fingerprint | Rejected | `main` can hold code that never applied. The owner leaves the pull request to apply |
| Automatically on merge | Rejected | Whoever merges triggers the apply, and nothing ties it to a reviewed plan |

The cost of the choice: an applied pull request must be merged at once, or `main` falls behind.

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

The cost of the choice: the setup steps repeat in both workflows. The self-test runs both.

## Decisions

**Decided by the owner:**

- Comments on the pull request trigger both plan and apply.
- Only the owner's comment counts. There is no group, organization or backend.
- The order is plan, approval of the exact commit, apply, then merge.
- On a pull request the owner opened, the apply comment counts as the approval.
- Agents never approve their own pull requests and never hold a credential or admin power.
- Terragrunt is used in one consumer only, `iac-okta`.
- The gate does not refuse comments posted through a GitHub App or token. This is a known limit.

**Proposed in the design, and approved with it:**

- The command names, and an apply line that carries the commit and the fingerprint.
- The three-job split, and the refusal of fork pull requests.
- Two GitHub environments per target.
- Tool versions from the consumer's `mise.toml`.
- A ruleset bypass for the repo admin. See [Open questions](#open-questions).

**Changed during the build:**

| Change | Reason |
|---|---|
| `head` is checked before `mergeable` and `undiverged` | An old apply line got the wrong refusal, or no reply |
| An eyes reaction on each recognised command | The owner saw nothing until the reply arrived |
| Shorter replies, coloured circles and a `diff` block | The owner asked for replies that are quicker to read |
| The gate holds `pull-requests: write` | The reaction needs it. The gate runs no pull request code |

## Verification

| Claim | Evidence | Result |
|---|---|---|
| Equal code and state give equal fingerprints | `selftest.yml`, job `verdict` | Passed |
| A reviewed plan applies and re-plans clean | `selftest.yml`, job `apply` | Passed |
| A wrong fingerprint applies nothing | `selftest.yml`, job `apply-stale` | Passed |
| OpenTofu refuses a plan saved before a state change | `selftest.yml`, job `saved-plan` | Passed |
| Each gate rule refuses, and odd API values never pass | `tests/test_plan.py`, `tests/test_apply.py` | Passed |
| `/plan` replies for each target | Live, on https://github.com/kinskiwu/iac-shared-workflows/pull/15 | Passed |
| `/apply` is refused without approval, and works with it | Live, on https://github.com/kinskiwu/iac-shared-workflows/pull/15 | Passed |
| A command gets an eyes reaction | Live, on https://github.com/kinskiwu/iac-shared-workflows/pull/17 | Passed |
| A stranger's comment on the public repo is ignored | A comment from a second account | Not tested. Needs the public repo |
| The repo admin can bypass the approval rule, and an agent App cannot | A ruleset on `main` | Not tested. No ruleset exists |

Before each tag, the owner runs `/plan` and `/apply` on a pull request here.

## Releases

| Release | Adds | Needs |
|---|---|---|
| v0.1 | Both workflows, the replies, the self-test and the docs | No cloud account |
| v0.2 | Google sign-in, vendor secrets and `modules/gcp-trust`. First consumer: `iac-infra` | A Google Cloud project |
| v0.3 | A `tool` input for Terragrunt, and a `policy_dir` input for Conftest. Consumer: `iac-okta` | Two Okta orgs |
| v0.4 | `modules/github-repo` | Two GitHub Apps for settings |
| v1.0 | No new features | Both consumers have run plan, apply and drift |

- **Tags** are `vX.Y.Z` on `main`. A breaking input change is a major release.
- **Consumers** pin each workflow by full commit SHA, with the version in a comment.
- **Rollback:** a consumer pins the previous commit SHA again.

## Planned: Google Cloud access (v0.2)

**Nothing in this section is built.** It is the approved design for v0.2.

### Identities

| Identity | Can | Gets a credential |
|---|---|---|
| The owner's GitHub login | Comment, approve, merge | Never directly |
| The agent's GitHub App | Push branches, open pull requests | Never |
| Plan service account, one per target | Read state and its plan secret | Through pool `github-plan` |
| Apply service account, one per target | Write state, read its apply secret, manage the target's resources | Through pool `github-apply` |

### Trust conditions

**Google decides which run gets which identity, from claims a pull request cannot change.** `modules/gcp-trust` creates the pools, providers, service accounts and bindings.

Pool `github-plan` accepts a token only when all of this holds:

```
assertion.repository_owner_id == '<owner id>' &&
assertion.job_workflow_ref.split('@')[0] == '<owner>/iac-shared-workflows/.github/workflows/plan.yml' &&
assertion.ref == 'refs/heads/main' &&
(assertion.event_name == 'schedule' ||
 (assertion.event_name == 'issue_comment' && assertion.actor_id == '<owner id>'))
```

Pool `github-apply` accepts a token only when all of this holds:

```
assertion.repository_owner_id == '<owner id>' &&
assertion.job_workflow_ref.split('@')[0] == '<owner>/iac-shared-workflows/.github/workflows/apply.yml' &&
assertion.ref == 'refs/heads/main' &&
assertion.event_name == 'issue_comment' &&
assertion.actor_id == '<owner id>'
```

Each provider maps one custom attribute. Each service account is bound to one value of it, such as `<repo id>:staging`:

```
attribute.target = assertion.repository_id + ':' + assertion.environment
```

- **Two pools:** a principal identifier [names a pool and no provider](https://docs.cloud.google.com/iam/docs/principal-identifiers). One pool for both would let a plan token match an apply binding.
- **Numeric IDs:** Google advises the `*_id` claims, which [cannot be reused](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines).
- **Owner ID:** it is an input to the module. The consumer supplies it.

Google cannot see the approval, the commit or the fingerprint. The workflow checks those.

### Vendor secrets

Vendor keys live only in Secret Manager. The job reads them at run time through its service account.

- One secret holds one JSON object of environment variables. JSON can carry a multi-line private key.
- The job masks every value, then exports each key.
- The self-test must prove that values are masked and bad keys are rejected.

### New inputs

| Input | Meaning |
|---|---|
| `workload_identity_provider` | The pool provider's full name. Empty skips Google sign-in |
| `service_account` | The identity to act as |
| `secret` | The Secret Manager version with the vendor credentials. Optional |

A consumer's caller also gains a weekly `schedule`, so drift checks start with v0.2. Its environments are limited to `main`.

### Consumers

| Consumer | Tool | Targets | Notes |
|---|---|---|---|
| `iac-infra`, private | OpenTofu | `gcp-trust`, `gcp-main`, `github`, `atlas` | `gcp-trust` has no apply job. The owner applies it by hand |
| `iac-okta`, public, from v0.3 | Terragrunt Stacks | `staging`, `production` | One target per stack. The fallback is one target per unit |

## Open questions

| Question | Settle by |
|---|---|
| Should the repo admin bypass the approval rule? The `agent-safeguards` repo check fails on any bypass | The ruleset on `main` |
| Does a comment run's token name the commenter as `actor_id`? | v0.2 |
| What is the exact `job_workflow_ref` for a call pinned by SHA to a public workflow? | v0.2 |
| Do the `attribute.target` mapping and its binding work as written? | v0.2 |
| Do both pool conditions accept the right token and refuse the wrong ones? | v0.2 |
| A re-run keeps the original actor. Should Google accept one? | v0.2 |
| Does Renovate bump a workflow pinned by SHA? | v0.2 |
| Can Terragrunt Stacks units plan and apply with saved plans? | v0.3 |
| Which Terragrunt and OpenTofu versions work together? | v0.3 |

**TL;DR:** two reusable workflows plan and apply from the owner's pull request comments. The apply comment names the commit and the fingerprint of the reviewed changes. It needs the owner's approval, except on a pull request the owner opened. v0.1 is built and needs no cloud account. v0.2 adds Google credentials for the owner's comments and scheduled drift checks.
