# iac-shared-workflows design

Date: 2026-12-24. Status: approved by the owner on 2026-12-24. Nothing is built.

## Goal

**One public repo shows how to set up and maintain plan, review, apply and drift automation for several IaC repos.** One person must also find it pleasant to use every day.

The public claim it supports: AI agents change identity infrastructure and never hold a credential.

## Goals, non-goals and anti-goals

**Goals:**

- Plan and apply run from pull request comments, in the Atlantis style, with no server.
- No cloud key is stored anywhere. Credentials come from GitHub OIDC through Google Workload Identity Federation.
- Only the repo owner's comment gets a credential.
- A repo is onboarded with one caller file.
- Plain OpenTofu and Terragrunt Stacks are both served.
- The first release runs with no cloud account.
- Cost is $0 beyond GitHub Pro.

**Non-goals:**

- A group that decides who may apply. See [Who may apply](#who-may-apply).
- A GitHub organization, a backend service or a web UI.
- Pull request checks. The `agent-safeguards` kit runs them.
- Locks across pull requests.

**Anti-goals:**

- An agent or bot that holds a credential or admin rights.
- Another design revision with nothing built.
- An employer name, count or identifier in the repo.

## Approaches

### Engine

| Option | Verdict | Reason |
|---|---|---|
| Own reusable workflows | **Chosen** | Nothing to run. Works with no cloud account. Serves Terragrunt Stacks |
| OpenTaco with no backend | Rejected | It needs a lock bucket and a plan bucket. Its docs list no concurrency and failing clashes ([backendless mode](https://docs.opentaco.dev/ce/howto/backendless-mode)). Terragrunt Stacks support is an open request ([digger#1924](https://github.com/diggerhq/digger/issues/1924)) |
| OpenTaco with its backend | Rejected | Self-hosting needs several services, PostgreSQL, a GitHub App key and a WorkOS account ([self-hosting](https://docs.opentaco.dev/self-hosting/docker-compose.md)) |
| Atlantis | Rejected | It is a server that holds provider credentials ([deployment](https://www.runatlantis.io/docs/deployment.html)). Its docs call public repos dangerous without hardening ([security](https://www.runatlantis.io/docs/security.html)) |
| tfaction | Rejected | Apply runs when the pull request merges ([overview](https://suzuki-shunsuke.github.io/tfaction/docs/overview)) |
| Stategraph | Rejected | It is a hosted service, or a container with PostgreSQL ([self-hosting](https://stategraph.com/docs/admin/self-hosting)) |

Own workflows cost about 15 more lines per workflow, to read the comment and post the reply.

### Who may apply

| Option | Verdict | Reason |
|---|---|---|
| Only the repo owner, checked by Google | **Chosen** | One model for public and private repos. Nothing to run |
| An Okta group that fills a GitHub environment's reviewer list | Parked | Adds a click per apply. It needs the GitHub settings code first |
| A GitHub team in a free organization | Parked | Teams need an organization ([about teams](https://docs.github.com/en/organizations/organizing-members-into-teams/about-teams)). Reviewer gates cover public repos only ([environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)) |
| An Okta group written into Google bindings | Parked | More trust code, and removal waits for the next trust apply |
| A service on Cloud Run that checks Okta on every apply | Rejected | It is a credential-minting service to write and patch |

Both parked options that use a reviewer list need no change to the workflows. The apply job already runs in a GitHub environment.

## How a change flows

1. An agent opens a pull request through the agent author GitHub App. It holds no cloud or vendor credential.
2. The `agent-safeguards` kit runs its checks with no credentials.
3. The owner reads the diff and comments `/plan`.
4. The bot replies with the plan and one apply line. The line names the target, the commit and a fingerprint of the changes.
5. The owner approves the pull request at that commit.
6. The owner pastes the apply line as a comment.
7. The bot applies that exact plan and replies with the result.
8. The owner merges.

A comment-triggered run always uses the workflow file on the default branch ([issue_comment](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#issue_comment)). A pull request cannot change its own caller or the pinned workflow version.

**A comment-triggered workflow that runs pull request code is a known risk.** GitHub warns that one which runs a fork's code is vulnerable ([guidance](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target)). The [threat model summary](#threat-model-summary) lists the controls.

## Commands and replies

A **target** is one root, one GitHub environment pair, one plan identity and one apply identity.

| Comment | Effect |
|---|---|
| `/plan` | Plans every target in the caller |
| `/plan <target>` | Plans one target |
| `/apply <target> <commit> <fingerprint>` | Applies one target, at that commit, only if the plan still matches |

A gate adds an eyes reaction to a command for its target, before any reply.

The plan text is a `diff` block, so added lines show green and removed lines red.

The owner never types the apply line. The plan reply prints it, ready to copy.

**Nothing stores a plan record.** The apply comment carries what the owner reviewed. A stored record could be forged by any workflow that runs in the repo.

The bot posts a new comment for each run:

```text
Plan: github @ 3f2a1c9
2 to add, 1 to change, 0 to destroy.
<plan text, collapsed>
To apply this exact plan, comment:
/apply github 3f2a1c9d0b6e4a8f7c215d9e3b0a6f4c8d2e1b7a 9b1de07a44c1f0aa
```

```text
🔴 Apply refused: github @ 3f2a1c9
Not approved. Approve `3f2a1c9`, then comment the apply line again.
```

```text
🟢 Applied: github @ 3f2a1c9
2 added, 1 changed, 0 destroyed. A fresh plan shows no changes.
Merge this pull request now.
```

A comment from anyone but the owner starts a run that stops at once. The bot does not reply to it.

## Plan

`plan.yml` runs three jobs:

| Job | Holds | Does |
|---|---|---|
| Gate | No cloud credential, no checkout. `pull-requests: write` for the reaction | Checks the commenter and the pull request. Reacts to the command. Resolves the head commit |
| Run | `contents: read`, `id-token: write` | Checks out that commit, plans, computes the fingerprint |
| Report | `pull-requests: write`, no checkout | Posts the reply |

The gate refuses a pull request from a fork.

The run job does this:

1. Check out the commit with `persist-credentials: false`.
2. Install the consumer's pinned tools from its `mise.toml`.
3. Sign in to Google as the plan identity. Read the vendor secret.
4. Run `tofu init -input=false -lockfile=readonly`.
5. Run `tofu plan -input=false -lock=false -out=tfplan`.
6. Compute the fingerprint.

**The fingerprint** is the first 16 hex characters of a SHA-256. The hash covers the plan's resource changes, sorted by address:

```bash
tofu show -json tfplan |
  jq -cS '[.resource_changes[]? | select(.change.actions != ["no-op"] and .change.actions != ["read"])
           | {address, change}] | sort_by(.address)' | sha256sum
```

The plan file never leaves the job. A saved plan may hold secrets in cleartext ([tofu plan](https://opentofu.org/docs/cli/commands/plan/)).

**Plan text posted on a public repo is public.**

A public consumer must hold demo data only. `iac-okta` holds fake people on a test domain.

**A commit pushed just before `/plan` is planned without the owner having read it.** This risk is accepted. The plan identity cannot write, and the reply names the planned commit.

## Apply

`apply.yml` has the same three jobs. Its gate refuses unless every rule holds:

| Rule | Atlantis name | Check |
|---|---|---|
| The commenter is the repo owner | | The comment author's ID equals the repo owner's ID |
| The pull request is from this repo | | Head repo equals base repo |
| No conflicts | `mergeable` | GitHub reports the pull request as mergeable |
| Up to date with `main` | `undiverged` | The branch is not behind its base |
| The commit is still the head | | The full commit SHA in the comment equals the head commit |
| The owner approved this commit | `approved` | The owner's latest review approves the head commit |

A review carries the commit it was made on ([reviews API](https://docs.github.com/en/rest/pulls/reviews)). The `approved` rule is skipped on a pull request the owner opened. GitHub does not let an author approve their own pull request ([approving](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/reviewing-changes-in-pull-requests/approving-a-pull-request-with-required-reviews)).

The run job uses the target's GitHub environment. It does this:

1. Check out the commit named in the comment. Install tools.
2. Sign in to Google as the apply identity. Read the vendor secret.
3. Run `tofu init`, then `tofu plan -input=false -out=tfplan`, holding the state lock.
4. Compare the fingerprint with the one in the comment. On a mismatch, stop and reply with the new plan.
5. Run `tofu apply -input=false tfplan`.
6. Plan again. Fail unless nothing is left to change.

## Drift

A schedule in the caller runs `plan.yml` on `main` as the plan identity. The run fails when any target has changes.

An applied pull request that is not merged shows up as drift.

GitHub disables schedules in a public repo after 60 days with no repo activity ([schedule](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)). The README's operate section says how to turn them back on.

## Trust in Google Cloud

**Google decides which run gets which identity, from claims a pull request cannot change.** `modules/gcp-trust` in this repo creates the pools, providers, service accounts and bindings.

| Identity | Can | Gets a credential |
|---|---|---|
| The owner's GitHub login | Comment, approve, merge | Never directly |
| The agent author App | Push branches, open pull requests | Never |
| Plan service account, one per target | Read state and its plan secret | Through pool `github-plan` |
| Apply service account, one per target | Write state, read its apply secret, manage the target's resources | Through pool `github-apply` |

The two pools are separate because a principal identifier names a pool and no provider ([principal identifiers](https://docs.cloud.google.com/iam/docs/principal-identifiers)). Google also advises one provider per pool ([best practices](https://docs.cloud.google.com/iam/docs/best-practices-for-using-workload-identity-federation)).

**Pool `github-plan` accepts a token only when all of this holds:**

```
assertion.repository_owner_id == '<owner id>' &&
assertion.job_workflow_ref.split('@')[0] == '<owner>/iac-shared-workflows/.github/workflows/plan.yml' &&
assertion.ref == 'refs/heads/main' &&
(assertion.event_name == 'schedule' ||
 (assertion.event_name == 'issue_comment' && assertion.actor_id == '<owner id>'))
```

**Pool `github-apply` accepts a token only when all of this holds:**

```
assertion.repository_owner_id == '<owner id>' &&
assertion.job_workflow_ref.split('@')[0] == '<owner>/iac-shared-workflows/.github/workflows/apply.yml' &&
assertion.ref == 'refs/heads/main' &&
assertion.event_name == 'issue_comment' &&
assertion.actor_id == '<owner id>'
```

Google advises the numeric `*_id` claims, which cannot be reused ([WIF for pipelines](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines)). `split` and `+` are documented mapping functions ([WIF](https://docs.cloud.google.com/iam/docs/workload-identity-federation)).

Each provider maps one custom attribute:

```
attribute.target = assertion.repository_id + ':' + assertion.environment
```

Each service account is bound to one value of it, such as `<repo id>:staging`. The binding does not depend on the repo's name or on the token's subject format.

What Google cannot see, the workflow checks: the approval, the commit and the fingerprint.

The owner's numeric ID is an input to the module. The consumer that calls the module supplies it.

## Vendor credentials

Vendor keys live only in Secret Manager. The job reads them at run time through its service account.

A secret's payload is a JSON object of environment variables. The job masks each value, then exports each key.

## The caller file

Each consumer adds `.github/workflows/iac.yml`:

```yaml
name: iac
on:
  issue_comment:
    types: [created]
  schedule:
    - cron: "17 6 * * 1" # weekly drift
permissions: {}
jobs:
  plan:
    if: >-
      github.event_name == 'schedule' ||
      (github.event.issue.pull_request && startsWith(github.event.comment.body, '/plan'))
    permissions:
      contents: read        # check out the planned commit
      id-token: write       # token for the plan identity
      pull-requests: write  # post the reply
    uses: <owner>/iac-shared-workflows/.github/workflows/plan.yml@<sha> # v0.2.0
    with:
      target: github
      root: github
      workload_identity_provider: projects/<number>/locations/global/workloadIdentityPools/github-plan/providers/github
      service_account: <plan service account email>
      secret: projects/<project>/secrets/github-plan/versions/latest
  apply:
    if: github.event.issue.pull_request && startsWith(github.event.comment.body, '/apply')
    permissions:
      contents: read
      id-token: write
      pull-requests: write
    uses: <owner>/iac-shared-workflows/.github/workflows/apply.yml@<sha> # v0.2.0
    with:
      target: github
      root: github
      workload_identity_provider: projects/<number>/locations/global/workloadIdentityPools/github-apply/providers/github
      service_account: <apply service account email>
      secret: projects/<project>/secrets/github-apply/versions/latest
```

A repo with several targets lists them in a matrix on each job.

| Input | Meaning |
|---|---|
| `target` | The name used in comments and environments |
| `root` | The directory to run in |
| `tool` | `tofu` or `terragrunt`. Default `tofu` |
| `workload_identity_provider` | The pool provider's full name. Empty skips Google sign-in |
| `service_account` | The identity to act as |
| `secret` | The Secret Manager version with the vendor credentials. Optional |

Each target needs two GitHub environments, `<target>-plan` and `<target>`, both limited to `main`. Neither workflow takes a GitHub secret.

## Consumer shapes

| Consumer | Tool | Targets | Notes |
|---|---|---|---|
| This repo | OpenTofu | Fixture roots | No cloud. It is the self-test and the live demo |
| `iac-infra`, private | OpenTofu | `gcp-trust`, `gcp-main`, `github`, `atlas` | `gcp-trust` has no apply job. The owner applies it by hand |
| `iac-okta`, public | Terragrunt Stacks | `staging`, `production` | One target per stack |

A private repo may call a public reusable workflow ([reusing workflows](https://docs.github.com/en/actions/reference/workflows-and-actions/reusing-workflow-configurations)).

For Terragrunt, a target is one stack directory. How its units plan and apply with saved plans is settled by a spike in v0.3. The fallback is one target per unit.

## Repo layout

```
iac-shared-workflows/
├── README.md
├── CHANGELOG.md
├── LICENSE
├── AGENTS.md
├── mise.toml
├── renovate.json
├── .github/workflows/
│   ├── plan.yml        # reusable
│   ├── apply.yml       # reusable
│   ├── iac.yml         # this repo's own caller, for the fixture
│   └── selftest.yml
├── modules/
│   ├── gcp-trust/      # from v0.2
│   └── github-repo/    # from v0.4
├── tests/fixture/
└── docs/
    ├── design.md
    └── threat-model.md
```

The two reusable workflows hold all their logic inline. They call third-party actions only, so a release is one commit and one tag.

## What the README teaches

| Section | Covers |
|---|---|
| Set up | The trust module, the two pools, the environments and the ruleset |
| Onboard a repo | The caller file, a target and its secret |
| Operate | The commands, each bot reply, each refusal and its fix, drift |
| Upgrade | Pins, Renovate, the changelog and the release check |
| Threat model | A summary, with a link to `docs/threat-model.md` |
| If you know Atlantis | Each Atlantis concept and how this repo does it |

Each consumer's ruleset requires one approval and dismisses approvals when new commits arrive ([available rules](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets)). The repo admin may bypass it, so the owner can merge a pull request they opened.

## Threat model summary

`docs/threat-model.md` holds the full table. Each row names a threat, its control and how to check it. Rows map to the [OWASP Top 10 for Agentic Applications](https://genai.owasp.org/top-10-for-agentic-applications-2026/).

| Threat | Control |
|---|---|
| Someone else comments `/apply` | The gate stops the run. Google refuses a token whose actor is not the owner |
| A pull request edits its caller or the pin | Comment-triggered runs use the default branch's workflow file |
| A branch workflow calls `apply.yml` at an unreviewed version | Google accepts comment and schedule events on `main` only |
| Another account calls the public workflows | Google checks the repo owner's numeric ID |
| A commit lands after the plan or the approval | The apply comment and the approval name one commit. Apply checks out that commit |
| A commit lands between the owner's read and `/plan` | Accepted. The plan identity cannot write, and the reply names the commit |
| The live system changes between plan and apply | The fingerprints differ and apply stops |
| Pull request code runs with the plan credential | Plan runs only on the owner's command. The plan identity cannot write. Fork pull requests are refused |
| A write token sits beside pull request code | The run job holds `contents: read` and `id-token: write` only |
| A forged plan record | There is no record. The owner's comment carries the commit and the fingerprint |
| A plan file leaks secrets | It never leaves the job |
| Plan text shows private data | A public consumer holds demo data only |
| The comment text reaches a shell | It is passed through `env` only |
| An applied pull request is never merged | The drift check on `main` fails |

**One person is the only approver and the only applier.** That limit is accepted for a personal setup.

## Versioning and upkeep

- **Releases** are `vX.Y.Z` tags on `main`. A breaking input change is a major release.
- **Consumers** pin each workflow by full commit SHA, with the version in a comment.
- **Third-party actions** are pinned the same way.
- **Renovate** proposes each pin bump, through the kit's preset.
- **Linters** come from the kit: actionlint and zizmor. zizmor flags `issue_comment` as a dangerous trigger ([audits](https://docs.zizmor.sh/audits/)). Each caller carries an ignore that names the gate job as the reason.
- **`CHANGELOG.md`** has one line per release.
- **The release check** runs before every tag. See [Self-test](#self-test).
- **v1.0.0** ships once both real consumers have run a plan, an apply and a drift check.

## Self-test

| Layer | Runs | Proves |
|---|---|---|
| `selftest.yml` | On every pull request here, with no cloud | Equal roots give equal fingerprints. A saved plan applies and re-plans clean. The secret export masks values and rejects bad keys |
| Release check | The owner comments `/plan`, then pastes the apply line, on a fixture pull request here | The comment gate and the replies work from the default branch |

`selftest.yml` calls the local workflows on the `pull_request` event. For that event the gate takes the commit from the event and the fingerprint from an input. Google refuses that event, so the path grants nothing.

The fixture roots hold `terraform_data` resources with local state. The fixture's environments have no branch limit, because they guard no credential.

This repo's caller has no schedule, because local state does not outlast a job. The self-test proves that drift mode fails on a root with changes. A real consumer first proves a clean drift run in v0.2.

## Releases

| Release | Contents | Needs |
|---|---|---|
| v0.1 | `plan.yml`, `apply.yml`, the gate, the replies, the fixture, the self-test, the README, the threat model. The repo is public | No cloud account |
| v0.2 | `modules/gcp-trust`, Google sign-in, the vendor secret step. First consumer: `iac-infra` | A Google Cloud project |
| v0.3 | The `tool` input for Terragrunt, a `policy_dir` input for Conftest. Consumer: `iac-okta` | Two Okta orgs |
| v0.4 | `modules/github-repo` | Two GitHub Apps for settings |
| v1.0 | No new features | `iac-infra` and `iac-okta` have each run plan, apply and drift |

## Decisions

**Decided by the owner:**

- Comments on the pull request trigger both plan and apply.
- Only the owner's comment gets a credential. There is no group.
- The repos stay on the personal account. There is no organization and no backend.
- The engine is the owner's own reusable workflows.
- Agents never approve their own pull requests. The owner approves.
- No agent or bot gets admin power or a cloud or vendor credential.
- Terragrunt with OpenTofu is used in `iac-okta` only.
- Plan, then approval of the exact commit, then apply, then merge.
- On a pull request the owner opened, the owner's apply comment counts as the approval.

**Proposed in this design, and approved with it:**

- The command names.
- The apply line carries the commit and the fingerprint, and nothing stores a plan record.
- Accepting the risk of a commit pushed just before `/plan`.
- Public plan text, with demo data only in public consumers.
- The three-job split: gate, run, report.
- Refusing fork pull requests.
- A ruleset bypass for the repo admin.
- Two pools, and bindings on `repository_id` and environment.
- Two GitHub environments per target.
- Vendor secrets as JSON in Secret Manager.
- Tool versions from the consumer's `mise.toml`.
- Inline logic with no self-references.
- The release order, and the public modules in this repo.

## To test at build time

| Claim | Release |
|---|---|
| The token of a comment-triggered run names the commenter as `actor_id` | v0.2 |
| A comment from an account with no write access starts a run, and the gate stops it | v0.1 |
| The exact `job_workflow_ref` for a SHA-pinned call to a public reusable workflow | v0.2 |
| The `attribute.target` mapping and a binding on it work as written | v0.2 |
| The repo admin can bypass the approval rule on a personal repo, and the agent App cannot | v0.1 |
| Equal code and state give equal fingerprints across jobs | v0.1 |
| `tofu apply tfplan` refuses a plan made before the state changed | v0.1 |
| Terragrunt Stacks units plan and apply with saved plans | v0.3 |
| The Terragrunt and OpenTofu version pair to pin | v0.3 |
| Both pool conditions accept the right token and refuse the wrong ones | v0.2 |
| Renovate bumps a SHA-pinned reusable workflow from its version comment | v0.2 |

## Left to the builder

- How the plan text reaches the report job. A job output that holds a masked value is dropped ([workflow syntax](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax)).
- The API calls behind the `mergeable` and `undiverged` rules.
- How a long plan is cut to fit one comment.
- Concurrency groups. One apply runs per target at a time, and a new plan cancels a running one.
- Job timeouts.
- The trust module's variable names.
- The fixture roots' contents.

## Not doing

- OpenTaco, Atlantis or any orchestrator.
- A group, a team, an organization or a backend for the apply gate.
- Apply after merge, label triggers and manual-dispatch triggers.
- Locks across pull requests, and auto-merge after apply.
- Plan artifacts or a plan bucket.
- A checks workflow.
- GitHub secrets.

TL;DR: two reusable workflows plan and apply from the owner's pull request comments. Google gives a credential only to the owner's comment-triggered run of the pinned workflow. The apply comment names the commit and the plan fingerprint. Apply also needs the owner's approval of that commit. The first release needs no cloud account.
