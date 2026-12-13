# iac-shared-workflows Design

Last updated: 2026-12-13 (revision 1). Status: draft for the owner's review. Nothing is built yet. It replaces the October design (`iam-career-hub/agentic-engineering/plan/iac-shared-workflows-design-october-2026.md`); [Evaluation of the October design](#evaluation-of-the-october-design) says what carries over. The WIF contract is proposed to iac-gcp and not yet confirmed.

## Goal

**iac-shared-workflows is a private repo of two reusable GitHub Actions workflows, `plan.yml` and `apply.yml`, that every OpenTofu repo of the owner calls.** They run plans on pull requests, drift checks on a schedule, and owner-started applies of a reviewed, saved plan.

Secondary goals, in order:

1. One person maintains it and one person applies.
2. A consumer adopts it with one caller file and no change to this repo.
3. GCP decides who gets a credential; no workflow file can widen that.
4. It costs $0 beyond GitHub Pro.

Consumers:

| Consumer | Tool | Roots | Targets | Status |
|---|---|---|---|---|
| iac-atlas | OpenTofu | `.` | `prod` | First consumer |
| iac-gcp | OpenTofu | `foundation` (planned only), `main` | `prod` | Second consumer |
| iac-okta | Terragrunt 1.x Stacks | one per unit | `staging`, `production` | Later phase |

**Non-goals:** a hosted orchestrator, a web UI, PR checks (the agent-safeguards kit runs them), and the GCP side of trust (iac-gcp owns it).

## Evaluation of the October design

The October design was written for iac-okta first: OpenTaco backendless, Terragrunt Stacks, `digger plan` and `digger apply` comments, a credential-free gate job, and one WIF pool per consumer. Today's needs differ: two vanilla OpenTofu repos come first, one person applies, and cost stays near $0. **Verdict: keep its security rules and drop its machinery.** The comment gate, commit statuses, OpenTaco locks and consumer module existed to make apply-on-PR safe. Apply after merge, gated by GCP conditions and a plan fingerprint, removes the need for all four.

| October element | Verdict | Reason |
|---|---|---|
| Reusable workflows in a separate private repo, pinned by SHA | Keep | Built once, reused; GitHub lets a personal account's other private repos call them ([Actions settings](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository)) |
| Trust decided in GCP from numeric IDs and `job_workflow_ref` | Keep | Google requires a condition for GitHub tokens and recommends `*_id` claims ([WIF for pipelines](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines)) |
| Vendor keys only in Secret Manager, fetched in the job | Keep | Every read is a Data Access log entry; no GitHub secrets |
| Plan, fingerprint and apply of the saved plan in one job | Keep | Plan files hold sensitive values in cleartext ([tofu plan](https://opentofu.org/docs/cli/commands/plan/)); the file never leaves the job |
| `persist-credentials: false`, `permissions: {}`, zizmor, actionlint | Keep | Unchanged practice |
| OpenTaco, backendless | Drop | See [ADR 1](adr/0001-plain-opentofu-no-opentaco.md). It needs custom apply steps anyway, has no Stacks support ([digger#1924](https://github.com/diggerhq/digger/issues/1924), open), and its current docs do not describe a backendless mode (unverified whether it still works) |
| Apply on the PR after `digger apply`, with a gate job | Change | Apply after merge by owner `workflow_dispatch` with the fingerprint ([ADR 2](adr/0002-apply-after-merge-by-owner-dispatch.md)). Reverses October owner decision 2; its reason, that merging releases the credential, no longer holds |
| Bot PRs plan on the owner's `digger plan` comment | Change | The owner adds the `plan` label; GCP refuses tokens for runs another actor started |
| Commit statuses as the plan record, report job | Drop | The owner pastes the fingerprint; nothing stores a plan record |
| One WIF pool per consumer, consumer module in this repo | Change | Two pools in iac-gcp, plan and apply; iac-gcp owns every GCP object ([ADR 3](adr/0003-trust-in-two-wif-pools.md)) |
| `checks.yml` running `just check` | Drop | The kit's `agentic.yml` already runs credential-free checks in every consumer ([ADR 6](adr/0006-checks-stay-in-the-kit.md)) |
| Composite actions, scripts and the two-commit self-pin release | Drop | No self-references, so a release is one tag ([ADR 4](adr/0004-no-self-references.md)) |
| `targets` JSON, `before` ordering, `requires_approval` | Drop | One target per call; the owner orders applies by dispatching them |
| Tool runs (`iac run`), break-glass modes, lock release | Drop | Dispatch on `main` is the only apply path; it covers reverts and recovery |
| Canary repo | Drop | A fixture consumer inside this repo tests the workflows; iac-atlas is the first real consumer |
| Concurrency `queue: max` | Change | Default single queue per target; one person dispatches one apply at a time ([concurrency](https://docs.github.com/en/actions/concepts/workflows-and-actions/concurrency)) |

## Constraints

| Constraint | Consequence |
|---|---|
| Private repos on GitHub Pro: environments and deployment branch policies work; required reviewers and wait timers do not ([deployments and environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)) | The apply gate lives in GCP conditions, not in environment reviewers |
| Pro includes $18 of compute a month, about 3,000 Linux minutes; without a payment method usage is blocked, not billed ([Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions)) | Few jobs per run; drift weekly or daily, never hourly |
| A called workflow's `GITHUB_TOKEN` belongs to the caller's repo | The workflows never check out this repo; all logic is inline |
| GCP principals carry no provider, only pool and attribute ([principal identifiers](https://docs.cloud.google.com/iam/docs/principal-identifiers)) | Plan and apply trust live in separate pools |
| Re-runs use the original commit, ref and actor's privileges ([re-runs](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs)) | A re-run cannot apply different code |
| The owner's numeric user ID is also the repo owner ID on a personal account | `github.repository_owner_id` identifies the owner without an input |

## How it works

```mermaid
%%{init: {'theme':'base','flowchart':{'htmlLabels':false,'wrappingWidth':760}}}%%
flowchart TB
    PR["PR opened or pushed<br/>kit checks run, no credentials"] --> WHO{"Run started by the owner?"}
    WHO -->|yes| PLAN["plan.yml as the plan SA<br/>plan each root, fingerprint, summary"]
    WHO -->|no| LABEL["Owner reads the diff<br/>and adds the plan label"]
    LABEL --> PLAN
    PLAN --> MERGE["Owner reviews the plan and merges"]
    MERGE --> DISPATCH["Owner dispatches iac.yml on main<br/>root and fingerprint"]
    DISPATCH --> APPLY["apply.yml as the apply SA<br/>plan, compare fingerprint, apply the saved plan, re-plan clean"]
    DRIFT["Scheduled plan.yml on main<br/>fails when any root has changes"]
```

**A change's life:**

1. **Open or push.** The kit's `agentic.yml` runs checks with no credentials. If the owner started the run, `plan.yml` plans every root as the plan SA.
2. **Bot PRs.** A run started by `agent-safeguards-bot` or Renovate gets no GCP token. The owner reads the diff and adds the `plan` label; that `labeled` run is the owner's and plans.
3. **Review.** The run summary shows each root's plan and its fingerprint. The owner merges.
4. **Apply.** The owner dispatches the consumer's `iac.yml` on `main` with `root` and the fingerprint. `apply.yml` plans, applies only on a match, then re-plans and fails unless nothing is left.
5. **Mismatch.** If `main` or the live system moved since the PR plan, the apply stops and prints the new plan and fingerprint. The owner reviews it and dispatches again.

**Drift** is the same plan on `main` on a schedule. Any root with changes fails the run. Unapplied merges show up the same way, so nothing stays half done unnoticed.

## Interface

Each consumer adds one caller, `.github/workflows/iac.yml`. iac-atlas's:

```yaml
name: iac
on:
  pull_request:
    types: [opened, synchronize, reopened, labeled]
  schedule:
    - cron: "17 6 * * 1" # weekly drift
  workflow_dispatch:
    inputs:
      root:
        type: choice
        options: ["."]
      fingerprint:
        description: Plan fingerprint to apply; leave empty to plan main only
        type: string
        default: ""
permissions: {}
jobs:
  plan:
    if: github.event_name != 'workflow_dispatch' || inputs.fingerprint == ''
    permissions:
      contents: read  # check out the repo
      id-token: write # WIF token for the plan service account
    uses: kinskiwu/iac-shared-workflows/.github/workflows/plan.yml@<sha> # v0.1.0
    with:
      workload_identity_provider: projects/<number>/locations/global/workloadIdentityPools/github-plan/providers/github
      service_account: iac-atlas-plan@<project>.iam.gserviceaccount.com
      roots: '["."]'
      secret: projects/<project>/secrets/atlas-prod-plan/versions/latest
      policy_dir: guardrails
  apply:
    if: github.event_name == 'workflow_dispatch' && inputs.fingerprint != ''
    permissions:
      contents: read  # check out main
      id-token: write # WIF token for the apply service account
    uses: kinskiwu/iac-shared-workflows/.github/workflows/apply.yml@<sha> # v0.1.0
    with:
      workload_identity_provider: projects/<number>/locations/global/workloadIdentityPools/github-apply/providers/github
      service_account: iac-atlas-apply@<project>.iam.gserviceaccount.com
      target: prod
      root: ${{ inputs.root }}
      fingerprint: ${{ inputs.fingerprint }}
      secret: projects/<project>/secrets/atlas-prod-apply/versions/latest
      policy_dir: guardrails
```

### `plan.yml`

| Input | Type | Default | Meaning |
|---|---|---|---|
| `workload_identity_provider` | string | `""` | Full resource name of the `github-plan` provider; empty skips GCP auth (fixture tests) |
| `service_account` | string | `""` | Plan SA email |
| `roots` | string | `'["."]'` | JSON array of root directories, planned in order in one job |
| `secret` | string | `""` | Secret Manager version holding the vendor's plan credentials |
| `policy_dir` | string | `""` | Conftest policy directory, run against each root's plan JSON |

| Output | Meaning |
|---|---|
| `fingerprints` | JSON object of root to fingerprint |
| `has_changes` | `true` when any root has changes |

### `apply.yml`

| Input | Type | Required | Meaning |
|---|---|---|---|
| `workload_identity_provider` | string | no | Full resource name of the `github-apply` provider |
| `service_account` | string | no | Apply SA email |
| `target` | string | yes | GitHub environment name, such as `prod`; it lands in the token's `sub` |
| `root` | string | yes | One root directory |
| `fingerprint` | string | yes | The reviewed plan's fingerprint |
| `secret` | string | no | Secret Manager version holding the vendor's apply credentials |
| `policy_dir` | string | no | As in `plan.yml` |

Neither workflow takes GitHub secrets. Renaming or removing an input, or changing a default, is a major release.

### Selecting roots and the tool

- **One root:** `roots: '["."]'`.
- **Two roots:** iac-gcp passes `'["foundation","main"]'` to `plan.yml` and offers only `main` as a dispatch choice. Its foundation root stays owner-applied locally, because CI must not manage the identities that trust it. Planning it in CI still catches console edits to trust.
- **Several targets:** the caller adds one `plan` job per target, each with its own SA and secret. Jobs run in parallel.
- **Terragrunt:** v1 runs `tofu` only. iac-okta's adoption adds a `tool` input, default `tofu`, as a minor release. Each Terragrunt unit is then one root, run with `terragrunt --working-dir <root> plan`. Units stay separate roots so each apply is one saved plan. Terragrunt 1.x can list changed units with `--filter '[main...HEAD]'` ([run](https://docs.terragrunt.com/reference/cli/commands/run)), which fills `roots`.

Tool versions come from the consumer's own `mise.toml` or `.tool-versions`, installed by `jdx/mise-action` ([README](https://github.com/jdx/mise-action)). This repo pins mise itself, not OpenTofu.

## Identity and trust

**GCP decides which run gets which identity, from claims a PR cannot change.** The pools and service accounts live in iac-gcp ([ADR 3](adr/0003-trust-in-two-wif-pools.md)). This section is the contract iac-gcp implements.

| Identity | Can | Bound to |
|---|---|---|
| Owner's GitHub login | Review, merge, add the `plan` label, dispatch applies | Its numeric ID in both pool conditions |
| `agent-safeguards-bot`, Renovate | Push branches, open PRs | Nothing in GCP; their runs get no token |
| Plan SA `<repo>-plan`, one per consumer and target | Read state objects, KMS decrypt, read its plan secret | Pool `github-plan`, `principalSet` on `attribute.repository_id/<repo id>` |
| Apply SA `<repo>-apply`, one per consumer and target | Read and write state and lock objects, KMS encrypt and decrypt, read its apply secret, manage the consumer's resources | Pool `github-apply`, `principal` on subject `repo:kinskiwu/<repo>:environment:<target>` |

Jobs impersonate the SAs through `google-github-actions/auth` rather than using direct federation. Cloud Run does not support direct resource access ([supported services](https://docs.cloud.google.com/iam/docs/federated-identity-supported-services)), and one model serves every consumer.

**Pool `github-plan`, provider `github`, condition:**

```
assertion.repository_owner_id == '<owner id>' &&
assertion.job_workflow_ref.split('@')[0] == 'kinskiwu/iac-shared-workflows/.github/workflows/plan.yml' &&
((assertion.event_name == 'pull_request' && assertion.actor_id == '<owner id>') ||
 (assertion.ref == 'refs/heads/main' &&
  (assertion.event_name == 'push' || assertion.event_name == 'schedule' || assertion.event_name == 'workflow_dispatch')))
```

**Pool `github-apply`, provider `github`, condition:**

```
assertion.repository_owner_id == '<owner id>' &&
assertion.job_workflow_ref.split('@')[0] == 'kinskiwu/iac-shared-workflows/.github/workflows/apply.yml' &&
assertion.event_name == 'workflow_dispatch' &&
assertion.ref == 'refs/heads/main' &&
assertion.actor_id == '<owner id>'
```

Both providers map `google.subject = assertion.sub`, `attribute.repository_id`, and every claim the condition reads. Google requires a claim to be mapped before a condition uses it ([WIF for pipelines](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines)). `split` is a documented mapping function ([WIF](https://docs.cloud.google.com/iam/docs/workload-identity-federation#mapping)). All claims used are in GitHub's claim table ([OIDC reference](https://docs.github.com/en/actions/reference/security/oidc)).

What each clause stops:

| Clause | Stops |
|---|---|
| `repository_owner_id` | Tokens from any other account |
| `job_workflow_ref` path | A consumer's inline job, or a PR's own workflow, getting a token |
| `actor_id` on PR events | Plans of bot, Renovate or fork PRs until the owner labels them |
| `ref` and event list on `main` | `pull_request_target`, `issue_comment` and branch pushes running with `main`'s trust |
| Apply pool: dispatch by the owner on `main` | Any apply the owner did not start, or of unmerged code |
| Separate pools | A plan token matching an apply binding |
| Subject with `environment:<target>` | A staging apply job minting a production token |

The version after `@` is not pinned in GCP. The consumer's reviewed `main` names it, so a version bump needs no GCP change.

## Vendor credentials

**Vendor keys live only in Secret Manager and reach the job at run time through the job's SA.** A secret version's payload is a JSON object of environment variables:

```json
{"MONGODB_ATLAS_CLIENT_ID": "…", "MONGODB_ATLAS_CLIENT_SECRET": "…"}
```

JSON carries multi-line values such as Okta's PEM private key. The job reads it with `google-github-actions/get-secretmanager-secrets`, which masks the value ([README](https://github.com/google-github-actions/get-secretmanager-secrets)). It then masks every line of every value and exports each key. Keys must match `^[A-Z][A-Z0-9_]*$` and must not start with `GITHUB_`, `RUNNER_` or `ACTIONS_`, or be `PATH`; otherwise the job fails.

Plan SAs read only plan secrets and apply SAs only apply secrets. iac-gcp needs no vendor secret: the `google` provider uses the job's WIF credentials. Each secret costs nothing within 6 active versions per billing account, then about $0.06 a month ([pricing](https://cloud.google.com/secret-manager/pricing)).

## Plan

`plan.yml` runs one job, `plan`, with `contents: read` and `id-token: write`:

1. Skip unless the run is not a PR, or the owner started it and any label added is `plan`. GCP enforces the same rule; the skip only avoids a confusing auth failure.
2. Check out the event's commit with `persist-credentials: false`.
3. Install the consumer's pinned tools with `jdx/mise-action`, cache off.
4. Authenticate as the plan SA and export the plan secret.
5. For each root: `tofu init -input=false -lockfile=readonly`, then `tofu plan -input=false -lock=false -out=tfplan -detailed-exitcode`.
6. Run Conftest on `tofu show -json tfplan` when `policy_dir` is set.
7. Write `tofu show -no-color tfplan`, cut to 60,000 characters per root, and the fingerprint to the step summary. A summary holds at most 1 MiB ([workflow commands](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands)).
8. On `schedule`, fail when any root has changes.

Plans run `-lock=false`, so plan SAs never write state. The docs warn this is unsafe with concurrent commands ([tofu plan](https://opentofu.org/docs/cli/commands/plan/)). A plan that races an apply only yields a stale fingerprint, which the apply rejects.

**Fingerprint:** the SHA-256 of the plan's resource changes, excluding `no-op` and `read`, sorted by address:

```
tofu show -json tfplan |
  jq -cS '[.resource_changes[]? | select(.change.actions != ["no-op"] and .change.actions != ["read"])
           | {address, change}] | sort_by(.address)' | sha256sum
```

`change` holds actions, before, after, unknown and sensitive paths, and import data. Any difference fails closed.

## Apply

`apply.yml` runs one job, `apply`, with `contents: read`, `id-token: write` and `environment: <target>`:

1. Check out `main`'s commit with `persist-credentials: false`; install tools; authenticate as the apply SA; export the apply secret.
2. `tofu init`, then `tofu plan -input=false -out=tfplan`, holding the state lock.
3. Conftest, as in plan.
4. Compute the fingerprint. On a mismatch, write the plan and the new fingerprint to the summary and fail.
5. With no changes, report nothing to apply and stop.
6. `tofu apply -input=false tfplan`. OpenTofu rejects a saved plan whose state changed since it was made.
7. `tofu plan -input=false -detailed-exitcode`; anything but exit 0 fails the run as not converged.

The environment gives each apply a GitHub deployment record and the token its `environment` claim. The owner sets a deployment branch policy of `main` on it, which Pro supports on private repos ([environments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments)).

## Drift

The consumer's `schedule` trigger runs `plan.yml` on `main` as the plan SA. A root with changes fails the run, and the summary shows the plan and fingerprint. To fix drift, the owner either changes code in a PR or dispatches an apply with that fingerprint to restore the code's state.

GitHub notifies the user who last changed the cron line ([schedule](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)). The owner edits that line, and workflow files are gate files in the kit, so it stays the owner. Schedules: weekly for iac-atlas, daily for iac-gcp, whose foundation root guards trust.

## Concurrency

| Job | Group | Behaviour |
|---|---|---|
| `plan` on a PR | repository, PR number, SA | A new push cancels the running plan |
| `plan` on `main` | repository, run ID | Never cancelled |
| `apply` | repository, target | One apply per target at a time; a newer pending run replaces an older pending one |

The default queue holds one pending run per group ([concurrency](https://docs.github.com/en/actions/concepts/workflows-and-actions/concurrency)). One person dispatches one apply at a time, so a larger queue adds nothing. Every job sets `timeout-minutes`: 20 for plan, 30 for apply.

## Versioning and pinning

- **Releases** are `vX.Y.Z` tags the owner pushes on `main`. A breaking input change is a major release. `CHANGELOG.md` has one line per release.
- **No self-references.** The workflows call only third-party actions, so a release is one commit and one tag ([ADR 4](adr/0004-no-self-references.md)).
- **Consumers** pin each workflow by full SHA with a `# vX.Y.Z` comment.
- **Third-party actions** are pinned by full SHA with a version comment, and zizmor's `unpinned-uses` enforces hash pins ([audits](https://docs.zizmor.sh/audits/)).
- **Starting pins**, verified 2026-12-13: `actions/checkout` v7.0.1, `jdx/mise-action` v5.6.0, `google-github-actions/auth` v3.0.0, `google-github-actions/get-secretmanager-secrets` v3.0.0. SHAs are taken from each release at build time.
- **Versions:** v0.x while iac-atlas and iac-gcp run their first cycles; v1.0.0 once each has run a plan, an apply and a drift run.

## Renovate

This repo and every consumer extend the kit's Renovate preset. Its `github-actions` manager extracts reusable workflow calls as `workflow` dependencies and updates a SHA pin from its version comment ([manager](https://docs.renovatebot.com/modules/manager/github-actions/)). It also bumps the `version:` input of `jdx/mise-action` here.

The hosted app must be installed on this repo and on each consumer. Whether it reads a private repo's tags from another private repo is unverified; the first consumer's Renovate run checks it (H3).

## Linters and tests

This repo adopts the kit. Its `agentic.yml` runs these repo commands on every PR, with no credentials:

| Command | Runs |
|---|---|
| `actionlint` | Every workflow, with ShellCheck on inline scripts; it validates calls to local reusable workflows ([checks](https://github.com/rhysd/actionlint/blob/main/docs/checks.md)) |
| `zizmor --offline --pedantic` | Every workflow; `zizmor.yml` sets `unpinned-uses` to hash pins ([usage](https://docs.zizmor.sh/usage/)) |

`selftest.yml` is the fixture consumer. On each PR it calls `./.github/workflows/plan.yml` and `apply.yml` with no GCP inputs, against `tests/fixture/`: three roots of `terraform_data` resources with local state.

| Test | Proves |
|---|---|
| Plan roots `a`, `a_copy` and `b` | Equal configurations give equal fingerprints; a different one does not |
| Apply root `a` with its fingerprint | The saved plan applies and the re-plan is clean |
| A secret-export step fed a fixture payload | Keys export, masks apply, bad keys fail |

Consumers run actionlint and zizmor on their own callers through their kit commands.

## Security model

| Threat | Control |
|---|---|
| A PR edits its caller: inputs, triggers or the pin | GCP binds plan tokens to `plan.yml` in this repo and the owner as actor; apply tokens need an owner dispatch on `main` |
| Bot or Renovate PR code reads plan credentials | No token until the owner adds `plan` after reading the diff |
| A fork PR | Fork PR tokens are read-only ([events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)); the actor is not the owner, so GCP refuses. Whether fork runs can mint OIDC tokens at all is unverified; the actor clause covers both cases |
| `pull_request_target` or `issue_comment` callers | Not used; the plan pool accepts only listed events, and zizmor's `dangerous-triggers` flags them |
| Code pushed after review is applied | Apply needs a matching fingerprint of `main`'s plan; a re-run reuses the original commit |
| A plan file leaks secrets | It never leaves the job; no artifacts, no caches |
| Credentials persist in the checkout | `persist-credentials: false`; the auth action deletes its credential file after the job ([README](https://github.com/google-github-actions/auth)) |
| A token with write scopes runs PR code | `permissions: {}` at workflow level; jobs hold only `contents: read` and `id-token: write` |
| Script injection | Event fields reach shell only through `env:`; zizmor's `template-injection` audit |
| Cache poisoning | mise caching is off; tools download each run |
| A secret payload overrides runner variables | Key allowlist and denylist in the export step |
| Someone loosens a pool condition in the console | iac-gcp's foundation root is planned daily, so the change fails drift |
| One consumer borrows another's identity | Bindings name the numeric `repository_id` or the repo's subject |

Re-runs keep the original actor's privileges. Whether a re-run's OIDC `actor_id` is the original actor or the re-runner is unverified. Either way the commit and inputs are unchanged, so a bot re-run of the owner's apply applies the same reviewed plan.

The owner is the only approver and applier. That separation-of-duties limit is accepted for a personal lab, as in iac-okta.

## Cost

| Item | Monthly |
|---|---|
| GitHub Actions | About 2 minutes per plan, 3 per apply. 40 PR plans, 20 applies, 30 daily and 4 weekly drift runs: about 300 of 3,000 minutes |
| Secret Manager | $0 within 6 active versions; about $0.06 per version beyond |
| Workload Identity Federation | Unverified; no pricing page lists a charge |
| Renovate hosted app | $0; the Marketplace listing says it is free for private repos ([Renovate app](https://github.com/marketplace/renovate)) |

## Repository layout

```
iac-shared-workflows/
├── AGENTS.md                    # canonical; CLAUDE.md is a symlink to it
├── README.md                    # consumer guide: the caller, inputs, onboarding
├── CHANGELOG.md
├── LICENSE                      # Apache-2.0
├── .agent-safeguards.toml       # kit config: actionlint and zizmor commands
├── mise.toml                    # actionlint, shellcheck, zizmor, opentofu for the fixture
├── renovate.json                # extends the kit preset
├── zizmor.yml                   # unpinned-uses: hash-pin
├── .github/workflows/
│   ├── plan.yml                 # reusable: PR plan, main plan, drift
│   ├── apply.yml                # reusable: fingerprinted saved-plan apply
│   ├── agentic.yml              # this repo's PR checks via the kit
│   └── selftest.yml             # fixture consumer calling plan.yml and apply.yml
├── docs/
│   ├── design.md
│   └── adr/
└── tests/fixture/
    ├── a/ a_copy/ b/            # terraform_data roots, local state
    └── secret.json              # fake payload for the export test
```

## One-way and two-way doors

### One-way doors: decided now

| Decision | Choice | Why changing it later is expensive |
|---|---|---|
| Repo and workflow paths | `kinskiwu/iac-shared-workflows`, `.github/workflows/plan.yml` and `apply.yml` | Every pool condition and every caller names them |
| Trust model | Two pools in iac-gcp; claims `repository_owner_id`, `repository_id`, `job_workflow_ref`, `event_name`, `ref`, `actor_id`, `sub` | Every SA binding and every consumer's identity depends on it |
| Apply trigger | Owner dispatch on `main` with a fingerprint | Callers, conditions and the owner's routine all assume it |
| Secret payload | JSON object of environment variables | Every vendor secret is filled by hand in this format |
| No self-references | Logic inline; third-party actions only | Adding them later brings the two-commit release |
| Saved plan stays in the job | No plan artifacts or plan bucket | A plan store needs encryption, a key split and retention |

### Two-way doors: kept simple

Input defaults, summary format, PR comments, the `plan` label's name, drift schedules, tool and action versions, linter settings, concurrency queue size, a matrix per root, and Terragrunt support. Each changes in one release with no GCP change.

## Future changes

| Change | This repo | iac-gcp | Consumer |
|---|---|---|---|
| New consumer repo | None | One entry in the consumers map: SAs, bindings, bucket, key, secrets | `iac.yml`, a `prod` environment, Renovate |
| New vendor | None | Two empty secret containers and accessor grants | `secret` inputs; the owner adds the JSON versions |
| New target, such as staging | None | A second SA pair bound to `environment:staging` | A second plan job; `target` choice in dispatch |
| Second maintainer | None | Their numeric ID joins both `actor_id` clauses | `CODEOWNERS`, branch protection |
| Move repos to an organization | Paths in docs | `repository_owner_id` and the workflow path prefix | Every `uses:` path |
| Terragrunt consumer (iac-okta) | `tool` input, minor release | Per-target SAs | Roots from `terragrunt find --filter` |
| Slow plans with many roots | None, or a matrix option | None | Split roots across plan jobs |
| PR plan comments | A comment job with `pull-requests: write`, no checkout | None | Grant that permission |

## Owner questions

Each carries a recommendation; the design proceeds on it.

1. **Apply after merge by your dispatch, replacing October's apply-on-PR (your decision 2 of 2026-10-25).** **Recommended: yes.** GCP then refuses any apply you did not start, so merging releases nothing.
2. **Your numeric GitHub user ID and each repo's numeric ID** for iac-gcp's conditions. Read them with `gh api user --jq .id` and `gh api repos/kinskiwu/<repo> --jq .id`. They are identifiers, not secrets.
3. **Repo settings only you can set:** Actions access "Accessible from repositories owned by kinskiwu", a `prod` environment per consumer limited to `main`, and the Renovate app on this repo.

## Hypotheses

| # | Hypothesis | Check |
|---|---|---|
| H1 | `job_workflow_ref` for a SHA-pinned call is `kinskiwu/iac-shared-workflows/.github/workflows/plan.yml@<sha>` | iac-atlas's first plan prints the decoded claims; GCP accepts the token |
| H2 | Identical code and state give identical fingerprints across jobs | Fixture test; then iac-atlas's first apply matches its PR plan |
| H3 | Hosted Renovate bumps a private reusable-workflow pin in another private repo | First Renovate PR in iac-atlas after a release |
| H4 | A `labeled` run carries the labeler as `actor_id` | iac-atlas's first bot PR |
| H5 | `tofu apply tfplan` refuses a stale saved plan | Fixture: change local state between plan and apply |

## ADRs

1. [Plain OpenTofu, no OpenTaco](adr/0001-plain-opentofu-no-opentaco.md)
2. [Apply after merge by owner dispatch](adr/0002-apply-after-merge-by-owner-dispatch.md)
3. [Trust in two WIF pools](adr/0003-trust-in-two-wif-pools.md)
4. [No self-references](adr/0004-no-self-references.md)
5. [Vendor secrets as JSON in Secret Manager](adr/0005-vendor-secrets-json.md)
6. [Checks stay in the kit](adr/0006-checks-stay-in-the-kit.md)

## Not doing

- OpenTaco, Atlantis or any orchestrator, GitHub App or web UI.
- Apply on the PR, comment commands, commit statuses and PR-level locks.
- A checks workflow; the kit runs checks.
- An OpenTofu module in this repo; iac-gcp owns GCP objects.
- Composite actions or scripts fetched from this repo.
- Plan artifacts, a plan bucket or plan encryption.
- `pull_request_target`, `issue_comment` and GitHub secrets.
- Tool runs, break-glass modes and `force-unlock` in CI; the owner unlocks locally.
- A canary repo, multi-target ordering and `queue: max`.
- Terragrunt support until iac-okta adopts.

## Build sequence

One PR is active at a time. **Gate** marks a PR holding only gate files: workflows, the kit config, pins and protected paths.

0. **Owner, by hand:** create the private GitHub repo; set Actions access for the owner's repos; install Renovate.
1. **Docs:** this design and the ADRs.
2. **Gate: tooling.** `AGENTS.md` with the `CLAUDE.md` symlink, `.agent-safeguards.toml`, `mise.toml`, `zizmor.yml`, `renovate.json` and `agentic.yml`.
3. **Fixture:** `tests/fixture/` roots and the fake secret payload. Not a gate file.
4. **Gate: `plan.yml` and `selftest.yml`** with the plan and secret-export tests.
5. **Gate: `apply.yml`** and the apply test in `selftest.yml`.
6. **Docs:** README consumer guide and `CHANGELOG.md`. The owner tags `v0.1.0`.
7. **Consumers, in their repos:** iac-gcp adds pools and iac-atlas's entry; iac-atlas adds `iac.yml` (its build step 9). H1, H2 and H4 are checked there.
8. **v1.0.0** after iac-atlas and iac-gcp each run a plan, an apply and a drift run.

TL;DR: two reusable workflows plan on PRs and apply a fingerprinted saved plan when the owner dispatches it on `main`. GCP, through two WIF pools in iac-gcp, gives tokens only to runs the owner started. It replaces October's OpenTaco and comment gate at $0.
