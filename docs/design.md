# Technical design: plan and apply from pull request comments

| | |
|---|---|
| **Status** | v0.1 is released. v0.2 is built and not released. It has planned and applied in one real project, and two [live tests](#live-tests) are open |
| **Author and approver** | Kinski Wu, approved 2026-12-24 |
| **Related** | [Setup](setup.md), [threat model](threat-model.md), [Google Cloud](google-cloud.md) |

## Summary

**Two reusable GitHub Actions workflows run OpenTofu or Terraform plan and apply from pull request comments, with no server.** They serve one repo owner whose coding agents write infrastructure code. The owner reads the plan on the pull request, then comments one line to apply it. No agent gets a credential.

**The hard part: a plan runs the pull request's own code before anyone approves it.** OpenTofu loads the branch's providers and [reads its data sources while planning](https://opentofu.org/docs/language/data-sources/). Only the owner's reading of the diff can catch hostile code.

The [threat model](threat-model.md) lists every threat, accepted risk and known limit. [Verification](#verification) lists what is proven and what is not.

## Goals and limits of scope

- One caller file onboards a repo.
- From v0.2, only the owner's comment or a scheduled [drift](#drift) check can get a cloud credential.
- No cloud key is stored in GitHub or in a repo.
- Nothing costs money beyond GitHub Pro. Private repos still draw on [the account's included Actions usage](https://docs.github.com/en/billing/concepts/product-billing/github-actions).

Out of scope: teams, organizations, a server, a web UI, locks across pull requests, automatic merge, stored plans, and GitHub secrets. The [`agent-safeguards`](https://github.com/kinskiwu/agent-safeguards) kit runs the pull request checks.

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

**The job that runs pull request code cannot write to the repo or its pull requests.** The two jobs that can write never check out code.

| Job | GitHub token | Checks out code |
|---|---|---|
| Gate | `contents: read`, `pull-requests: write` | No |
| Run | `contents: read`, `id-token: write` | Yes, at the commit the gate allowed |
| Report | `pull-requests: write` | No |

Pull request code can only hand text to the report job, which treats that text as untrusted. By default, a comment run also [cannot write to the default branch's cache](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching#cache-access-for-low-trust-workflow-triggers).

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

The README lists [the comments](../README.md#comments), and [troubleshooting](troubleshooting.md) explains the replies.

### Gate

The gate fails unless the caller's `tool` input is `tofu` or `terraform`. Then it reads the first line of the comment. It ignores a comment by anyone but the owner, or for another target, with no reaction and no reply.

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

- **`head`** runs again after `mergeable`, because a push may land meanwhile.
- **`mergeable`** is computed by GitHub in the background. The gate asks up to 5 times, 3 seconds apart.
- **`approved`** ignores later plain comments. GitHub does not let authors [approve their own pull requests](https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/reviewing-changes-in-pull-requests/approving-a-pull-request-with-required-reviews). On one the owner opened, the apply comment counts as the approval.

A refusal leaves the run green. Comment runs report on the default branch, so a red run would mark it as broken.

### Plan

1. Check out the commit without keeping the Git credential.
2. Install the pinned tools from the repo's `mise.toml`, with no cache.
3. Sign in to Google Cloud and load the vendor secrets, if the caller sets those inputs.
4. Run `init` with a read-only lock file, then `plan` without the state lock.
5. Compute the fingerprint, the counts and the plan text.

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

**Nothing rolls back.** If an apply fails or is cancelled, the reply warns that changes may be partly applied.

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

## Alternatives

### Engine

**Chosen: our own reusable workflows.** There is nothing to host. The cost is that every bug and security fix is the owner's to make.

| Rejected | Reason |
|---|---|
| OpenTaco without its backend | Its docs say it has no concurrency control, so clashing applies fail ([backendless mode](https://docs.opentaco.dev/ce/howto/backendless-mode)). Terragrunt Stacks support is an open request ([digger#1924](https://github.com/diggerhq/digger/issues/1924)) |
| OpenTaco with its backend | Needs several services with PostgreSQL ([self-hosting](https://docs.opentaco.dev/self-hosting/docker-compose.md)), and a WorkOS account ([configuration](https://docs.opentaco.dev/self-hosting/configuration.md)) |
| Atlantis | A server with credentials to the infrastructure. Its docs call public repos dangerous without hardening ([security](https://www.runatlantis.io/docs/security.html)) |
| tfaction | Applies when the pull request merges ([overview](https://suzuki-shunsuke.github.io/tfaction/docs/overview)) |
| Stategraph | A hosted service, or a container with PostgreSQL ([self-hosting](https://stategraph.com/docs/admin/self-hosting)) |

### Who may apply

**Chosen: only the repo owner.** It works the same on public and private repos, with nothing to run.

| Option | Verdict | Reason |
|---|---|---|
| An Okta group as an environment's reviewers | Parked | One more click per apply, and it needs the GitHub settings code first |
| A GitHub team in a free organization | Parked | [Teams need an organization](https://docs.github.com/en/organizations/organizing-members-into-teams/about-teams). Reviewer gates cover [public repos only](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) |
| An Okta group in Google bindings | Parked | More trust code. A removal waits for the next trust apply |
| A service that checks Okta on every apply | Rejected | A credential-minting service to write and patch |

### Workflow structure

**Chosen: two workflows with inline logic.** The cost is that both files repeat the setup steps.

| Rejected | Reason |
|---|---|
| Shared composite actions | A commit cannot hold its own SHA, so each release would take two commits |
| One workflow with a mode input | Google could not tell plan from apply by file path |
| A shared checks workflow | It would repeat what the `agent-safeguards` kit already runs |

## Decision record

The owner decided these, beyond the choices above:

- **Agents** never approve their own pull requests, and never hold a credential or admin power.
- **Comments posted with the owner's token** are not refused. This is an [accepted risk](threat-model.md#who-can-run-the-workflows).
- **Re-runs:** a comment run is never re-run, because a new comment does the same job.
- **Newer commits:** `/plan` does not refuse a commit newer than the comment. The reply names the commit.
- **The ruleset on `main`** requires a pull request and the `check` job, with no approval. It has no bypass, because the `agent-safeguards` repo check fails on one. `iac-infra` manages it.

## Verification

The self-test plans and applies the [test fixtures](../tests/fixture). Those hold `terraform_data` resources and use local state. The [live tests](#live-tests) use real GitHub settings and a remote state.

| Claim | Evidence |
|---|---|
| Equal code and state give equal fingerprints. A reviewed plan applies and re-plans clean. A wrong fingerprint applies nothing | [`selftest.yml`](../.github/workflows/selftest.yml), with both tools |
| The tool refuses a plan saved before a state change | `selftest.yml`, job `saved-plan`, with both tools |
| The fingerprint names what changes, imports and Terraform actions included | `tests/test_fingerprint.py` and `tests/test_tool_input.py`, offline. `selftest.yml` for imports |
| Each gate rule refuses, and odd API values never pass | `tests/test_plan.py`, `tests/test_apply.py` and `tests/test_tool_input.py`, offline |
| Secret values are masked, and bad payloads export nothing | `tests/test_secret.py`, offline. `selftest.yml`, job `secret`, with a stub `gcloud` and made-up values |
| The trust conditions and bindings are as written, and Google accepts them | `tests/test_gcp_trust.py`, with a mocked provider. Live test 1, in `iac-infra` |
| The right runs sign in to Google, read a real secret, and plan and apply with a remote state. Apply takes the state lock | Live tests 2, 5 and 7 |
| A run's token names the commenter, the called workflow's path and the environment as the trust conditions expect | Live tests 2 and 5 |
| The plan pool refuses a `push` run from another branch | Live test 4 |
| A second copy of an apply line waits its turn, then applies nothing | Live, in `iac-infra` |
| `/apply` is refused without approval, and works with it | Live, on https://github.com/kinskiwu/iac-shared-workflows/pull/15, with an early version |
| `/plan` and `/apply` comments work with each tool | Live, on https://github.com/kinskiwu/iac-shared-workflows/pull/27 |
| An agent App's `/plan` is ignored. A re-run is refused by the gate, and by the run job | Live, on https://github.com/kinskiwu/iac-shared-workflows/pull/45 |

**Not proven yet:**

- Google's refusal of a re-run, and a scheduled sign-in. Live tests 3 and 6 cover them.
- A drift check that finds changes, and the fork refusal, in a live run.
- A stranger's comment. The repo must be public first.
- A real apply of a Terraform action.

**Before each tag, the owner runs `/plan` and `/apply` on a pull request here.** The self-test skips the comment checks. Nothing enforces this step.

### Live tests

**Five of seven passed on 2026-12-27. Test 6 and the second part of test 3 are open.** The owner runs them in `iac-infra`, before v0.2.0 is tagged.

| # | Test | Proves | Result |
|---|---|---|---|
| 1 | Apply the trust root, then plan it again | Google accepts the conditions, the mappings and the bindings, and no changes are left | Passed. 15 added, then no changes |
| 2 | `/plan github` replies with the imports | The right plan token gets in, the masked key signs in, and read-only bucket access is enough | Passed. 105 to import, and the log masks the App's values |
| 3 | Re-run only the run job of a comment run. Then re-run a scheduled run | The job's first step refuses the comment re-run. It lets the scheduled one pass, so Google must refuse it | First part passed. Second part open |
| 4 | From a throwaway branch, call `plan.yml` on `push` with the target `probe` and the real provider | Google refuses a wrong event and branch. Delete the branch and the environment `probe-plan` after | Passed. `The given credential is rejected by the attribute condition.` |
| 5 | The apply line works, and the next plan is clean | The right apply token gets in, and `roles/storage.objectUser` is enough | Passed. 105 imported, then no changes |
| 6 | Start the weekly check once by its schedule | A scheduled token gets in, and the plan is clean | Open |
| 7 | Apply a change to `archive_on_destroy` | Two sign-ins give one fingerprint on real repos | Passed. 99 changed, then no changes |

Three claims stay unproven even then:

- Google's owner check on its own. The gate already stops a stranger's comment, so no such token reaches Google.
- A plan token at the apply pool, and the reverse. The tests check the binding text only.
- Any refusal by the apply pool. Live test 4 used the plan pool. `apply.yml` has no schedule, and its first step refuses a comment re-run.

## Releases

| Release | Adds | Needs |
|---|---|---|
| v0.1 | Both workflows, the replies, the self-test and the docs | No cloud account |
| v0.2 | Google sign-in, vendor secrets, `modules/gcp-trust` and Terraform. First consumer: `iac-infra`, private | A Google Cloud project |
| v0.3 | Terragrunt Stacks, one target per stack or else per unit, and a `policy_dir` input for Conftest. Only consumer: `iac-okta`, public | Two Okta orgs |
| v0.4 | `modules/github-repo` moves here from `iac-infra`, where it starts | Two GitHub Apps for settings |
| v1.0 | No new features | Both consumers have run plan, apply and drift |

- **Tags** are `vX.Y.Z` on `main`. A breaking input change is a major release.
- **Consumers** pin each workflow by full commit SHA. The commit [must be on `main`](setup.md#check-the-pinned-commit). To roll back, they pin the previous one.
- **v0.2.0** is tagged after the [live tests](#live-tests) pass. Until then, `iac-infra` pins a `main` commit.
- **Going public:** this repo becomes public once v0.2 is complete. Until then, only the owner's private repos can call it.

## Terraform support (v0.2)

The `tool` input picks OpenTofu, the default, or Terraform. The version comes from the consumer's `mise.toml`.

**Plan, apply, the stale-plan refusal and the fingerprint behaved the same with both tools.** Terraform 1.17.3 and OpenTofu 1.13.13 differ in three ways that matter here:

- **Actions exist in Terraform only.** An [`action` block](https://developer.hashicorp.com/terraform/language/block/action) runs a provider's operation, such as a command. The plan's JSON lists it outside `resource_changes`, so the fingerprint reads `action_invocations` too. An action that changed after the review is not applied.
- **Lock files do not carry over.** The default registry differs between [Terraform](https://developer.hashicorp.com/terraform/language/providers/requirements) and [OpenTofu](https://opentofu.org/docs/language/providers/requirements/). With the other tool's lock file, `init` fails.
- **Fingerprints may not carry over.** The two tools record some changes differently, so plan again after a target switches tools.

## Google Cloud access (v0.2)

Google checks each sign-in, so a changed or misused workflow elsewhere gets no identity. It cannot see the approval, the commit or the fingerprint. Only the gate checks those.

### Identities

**No agent's GitHub App gets a credential, and neither does the owner's GitHub login.** Each target has two service accounts:

| Account | Can | Guarded by |
|---|---|---|
| Plan | Read state and its plan secret | The owner's `/plan` comment, or the schedule |
| Apply | Write state, read its apply secret, manage the target's resources | The owner's approval and `/apply` comment |

Agent-written code [runs beside both credentials](threat-model.md#pull-request-code).

### Trust conditions

[`modules/gcp-trust`](../modules/gcp-trust) creates the pools, providers, service accounts and bindings. The consumer's own trust root creates the state buckets and secrets.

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

- **`main` only:** a consumer's default branch must be `main`.
- **No re-runs:** the token's [`run_attempt` claim](https://docs.github.com/en/actions/reference/security/oidc) must be `1`. This also covers a re-run that skips the gate.
- **Two pools:** a principal identifier [names a pool and no provider](https://docs.cloud.google.com/iam/docs/principal-identifiers). One pool for both would let a plan token match an apply binding.
- **Numeric IDs:** Google advises the `*_id` claims, because [names can be reused](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines).
- **Workflow version:** the conditions check the file path and drop the ref. The caller's SHA pin on `main` decides which version runs.

Each provider maps a subject, and one attribute for the bindings:

```
google.subject = assertion.sub
attribute.target = assertion.repository_id + ':' + assertion.environment
```

It also maps the six claims that the conditions use, because [`google-github-actions/auth` asks for this](https://github.com/google-github-actions/auth/blob/v3.1.0/README.md).

Each service account is bound to one value of `attribute.target`. For target `staging`, the plan account gets `<repo id>:staging-plan` and the apply account gets `<repo id>:staging`.

### Vendor secrets

**Vendor keys live only in Secret Manager.** The job reads them at run time through its service account.

- One secret holds one JSON object of environment variables, because JSON can carry a multi-line private key.
- The job masks every value, and [masking has limits](threat-model.md#pull-request-code). Public names, such as `GITHUB_OWNER`, therefore stay out of the secret.

The [guide](google-cloud.md#5-add-the-inputs-to-your-caller) lists the three inputs and shows the whole setup.

## Open questions

| Question | Answer now | Settled by |
|---|---|---|
| Does Google refuse a re-run? | The conditions require `run_attempt == '1'`. The plan pool refused a `push` run from another branch | Live test 3 |
| Does Renovate bump a workflow pinned by SHA? | Yes, [if a version comment follows the SHA](https://docs.renovatebot.com/modules/manager/github-actions/). Renovate must be able to read this private repo | A look after v0.2.0 is tagged |
| Can Terragrunt Stacks units plan and apply with saved plans? | Not known | v0.3 |
| Which Terragrunt and OpenTofu versions work together? | Not known | v0.3 |

**TL;DR:** the owner plans and applies from pull request comments. Reading the diff guards against bad code, and the fingerprint guards against change since the review. v0.2 is built and not released.
