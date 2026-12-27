# v0.2 build plan

> **For agents:** one Sonnet session builds one feature, in its own worktree, test first (`agent-safeguards:tdd`). Your brief names your feature. Read [Rules for every feature](#rules-for-every-feature) and that feature's section. The manager session reviews the result.

**Goal:** `iac-infra` can plan and apply from comments, with Google Cloud sign-in and no stored cloud key.

**Architecture:** `plan.yml` and `apply.yml` gain two optional steps: sign in to Google, then load vendor credentials. A new module, `modules/gcp-trust`, decides which runs Google accepts. The fingerprint changes so that two sign-ins can agree on it.

**Spec:** [design](../design.md). This plan departs from it in six places, listed next.

Status: waiting for the owner's approval.

## Decide first

The design and what `iac-infra` learned disagree here. Approving this plan accepts every recommendation, unless you name another option.

| # | Question | Recommended | Other options | Cost of the recommendation |
|---|---|---|---|---|
| 1 | What does the fingerprint cover? | Only the settings that change, plus what is imported or deleted | Ignore named fields such as `etag`: ties the workflow to one provider. Keep it as it is: every `iac-infra` repo update is refused | A live change to another setting of the same resource no longer stops an apply |
| 2 | The design masks every value in the secret. `iac-infra` also puts the account name there | Keep public names out of the secret | Add an unmasked part to the secret: more format to learn and test | `iac-infra` drops `GITHUB_OWNER` from both secrets. Its provider block already sets `owner` |
| 3 | May a run be re-run? | No. The gate and Google both refuse it | Allow it: a re-run of an old `/plan` can plan a commit you never read | After a network error, you comment again. A failed weekly check waits a week, or you comment `/plan` |
| 4 | Who creates the state buckets and the secrets? | The consumer's trust root | The module: more inputs, for one consumer | About 30 lines in `iac-infra` |
| 5 | When is v0.2.0 tagged? | After the live tests in `iac-infra`, which pins a `main` commit until then | Before them: the tag would cover Google code that never ran | The tag waits for `iac-infra` features 5 and 6 |
| 6 | How does private `iac-infra` call this private repo? | Open this repo's Actions access to your own repos | Make this repo public: a separate decision | One setting. Only your own private repos gain access |

**Why 2 matters:** GitHub [drops a job output](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-commands) that holds a masked value, [even as part of a longer text](https://github.com/actions/runner/blob/main/src/Runner.Worker/JobExtension.cs). The account name is in almost every plan of `iac-infra`, so its plan text would always be withheld.

**Decision 3 leaves one gap that you accepted before.** A commit pushed just before the gate reads the pull request can be planned unread. The reply names the planned commit.

## What only you can do

| # | Step | When |
|---|---|---|
| 1 | Create the Google Cloud project, with the commands below | Any time. `iac-infra` feature 5 needs it, and nothing in this build does |
| 2 | Approve and merge this plan | Now |
| 3 | Push the branches of features 1, 4 and 5 over SSH. The agent App cannot push workflow files | When the manager says each is reviewed |
| 4 | Approve and merge each pull request | When it is marked ready |
| 5 | On a pull request here, comment `/plan`, then each apply line | After feature 5 merges |
| 6 | Open **Settings > Actions > General**. Under **Access**, choose **Accessible from repositories owned by 'kinskiwu' user**. Select **Save** | Before `iac-infra` feature 6 |
| 7 | Run the [live tests](#live-tests) | During `iac-infra` features 5 and 6 |
| 8 | Tag v0.2.0 | After step 7 |

**Create the project.** Pick an ID that no one else uses: 6 to 30 lowercase letters, digits and hyphens. It [cannot be changed later](https://docs.cloud.google.com/resource-manager/docs/creating-managing-projects).

```bash
gcloud projects create <project id>
```

```bash
gcloud billing accounts list
```

```bash
gcloud billing projects link <project id> --billing-account=<account id>
```

```bash
gcloud services enable iam.googleapis.com cloudresourcemanager.googleapis.com iamcredentials.googleapis.com sts.googleapis.com secretmanager.googleapis.com storage.googleapis.com --project=<project id>
```

The free tier [needs a billing account](https://docs.cloud.google.com/free/docs/free-cloud-features). It covers 6 active secret versions and 5 GB of storage in `us-central1`, `us-east1` or `us-west1`. Add a budget alert in **Billing > Budgets & alerts**. An alert does not stop spending.

## Features and order

| # | Feature | Branch | Changes | Starts after |
|---|---|---|---|---|
| 1 | The fingerprint names what changes, imports included | `feat/import-fingerprint` | Both workflows, self-test, `tests/`, docs | Approval |
| 2 | The trust module | `feat/gcp-trust` | `modules/gcp-trust/` only | Approval |
| 3 | `check` runs the module's tests | `test/gcp-trust` | `tests/test_gcp_trust.py` only | 2 |
| 4 | Re-runs are refused | `feat/refuse-reruns` | Both workflows, `tests/`, docs | 1 |
| 5 | Google sign-in and vendor secrets | `feat/google-sign-in` | Both workflows, self-test, `tests/`, docs | 4 |
| 6 | The Google Cloud guide | `docs/google-cloud` | Docs only | 3 and 5 |

- **At the same time:** 1 with 2. Then 3 with 4 or 5.
- **One at a time:** 1, 4 and 5, because they edit the same two workflows.
- Feature 3 stands alone because `tests/` is a gate path and `modules/` is not. The `check` job refuses a pull request that mixes them.

## Rules for every feature

- Open the issue, then name the branch and the pull request after it, as [`AGENTS.md`](../../AGENTS.md) says.
- Keep workflow logic inline. A step that both workflows need is the same text in both.
- Pin actions by commit SHA, with the version in a comment.
- Run `mise run check` before you report. Quote its last lines.
- Never run `apply`, sign in to a cloud, or read a real key. Tests use made-up values.
- Features 1, 4 and 5: commit, do not push, and report the branch name. The manager reviews first, so the owner pushes once.
- Feature 1, 4 and 5 docs: change only the lines of `docs/design.md`, `docs/threat-model.md`, `docs/troubleshooting.md` and `CHANGELOG.md` that your change makes wrong.

## Feature 1: The fingerprint names what changes

**Problem:** the plan App and the apply App get a different `etag` for each repo. Today's fingerprint hashes it, so every repo update is refused as stale. All import-only plans share one fingerprint, because imports are skipped.

**Interface:** the outputs keep their names. The run job gains the output `import`, a count.

Replace the filter in both workflows and in the design with this one. A test already compares them.

```jq
[(.resource_changes[]?
   | .change as {$actions, $before, $after, $after_unknown, $importing}
   | select(($actions != ["no-op"] and $actions != ["read"]) or $importing != null)
   | {address, actions: $actions, id: $before.id?, importing: $importing.id?,
      settings: (if $after == null then {} else
        [($before // {}, $after, $after_unknown // {}) | keys[]] | unique
        | map({key: ., value: (if $after_unknown[.] == true then {unknown: true}
                               else {before: $before[.], after: $after[.], unknown: $after_unknown[.]} end)})
        | map(select(.value | .before != .after or ([.unknown | .. | select(. == true)] != [])))
        | from_entries end)}),
 (.action_invocations[]? | {address, invocation: .})] | sort
```

This filter ran on ten sample plans with jq 1.8.1. The two Apps' samples gave equal output, and an import named its ID.

**Tests,** in `tests/test_fingerprint.py`, for both workflows, with a stub tool that prints a plan as `tests/test_tool_input.py` does:

- [ ] `test_two_sign_ins_get_the_same_fingerprint`: two updates of `archive_on_destroy`. They differ in `etag` and `allow_auto_merge`, each unchanged within its own plan. Equal fingerprints.
- [ ] `test_fingerprint_changes_with`, one case each. All differ from the base plan:
  - another new value
  - another old value of the changed setting
  - another action
  - another address
  - another import ID
  - another ID on a delete
  - an import that also changes a setting
  - a value that becomes unknown inside a list
- [ ] `test_no_change_and_data_reads_are_left_out`: adding a `no-op` and a `read` entry keeps the fingerprint.
- [ ] In `tests/test_tool_input.py`, delete `WITHOUT_ACTIONS` and its assertion. Fingerprints change in this release.
- [ ] Replies: 105 imports give `105 to import, 0 to add, 0 to change, 0 to destroy.` After an apply: `105 imported, 0 added, 0 changed, 0 destroyed.` With 0 imports, the replies stay as they are. A count that is not digits drops the whole line.

**Self-test:** add the root `tests/fixture/imported`, with one `terraform_data` and an `import` block, and no other change. Add it to `ROOTS` in `tests/test_fixture.py`. Add the jobs `plan-import` and `apply-import`. `verdict` expects `changes`, then `applied`.

- [ ] Changelog: plan again after the upgrade, because old apply lines stop working.

## Feature 2: The trust module

**Files:** `versions.tf`, `variables.tf`, `main.tf`, `outputs.tf`, `README.md` and `tests/trust.tftest.hcl`, in `modules/gcp-trust/`. Needs `hashicorp/google` `>= 8.0` and a tool version `>= 1.13`.

| Input | Type | Rule |
|---|---|---|
| `project_id` | `string` | Required |
| `owner_id` | `string` | Digits only. The numeric GitHub ID |
| `workflows_repository` | `string` | Default `kinskiwu/iac-shared-workflows` |
| `targets` | `map(object({ repository_id = string }))` | Key `^[a-z]([a-z0-9-]{0,22}[a-z0-9])?$`, so `<target>-apply` fits [30 characters](https://raw.githubusercontent.com/hashicorp/terraform-provider-google/main/website/docs/r/google_service_account.html.markdown). ID digits only |

| Output | Value |
|---|---|
| `workload_identity_providers` | `{ plan = <full provider name>, apply = <full provider name> }` |
| `service_accounts` | `{ <target> = { plan = <email>, apply = <email> } }` |

**It creates:**

- Pools `github-plan` and `github-apply`, each with one provider named `github`. The issuer is `https://token.actions.githubusercontent.com`.
- The two conditions in the [design](../design.md#trust-conditions), each with `&& assertion.run_attempt == '1'` added. GitHub sends [that claim as a string](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-with-reusable-workflows).
- The mappings `google.subject = assertion.sub` and `attribute.target = assertion.repository_id + ':' + assertion.environment`.
- Service accounts `<target>-plan` and `<target>-apply`.
- One `roles/iam.workloadIdentityUser` binding for each account, to `principalSet://iam.googleapis.com/<pool name>/attribute.target/<value>`. The plan value is `<repo id>:<target>-plan`. The apply value is `<repo id>:<target>`.

It grants no other role and creates no key.

**Tests,** with `mock_provider "google"` and `command = plan` where the values allow it:

- [ ] `conditions`: both condition strings equal the expected text in full.
- [ ] `bindings`: with two targets in two repos, each account has exactly one member, in its own pool. No plan account names the apply pool.
- [ ] `inputs`: a login as `owner_id`, an uppercase target, a 25-character target and a non-numeric repo ID each fail validation.

- [ ] The README shows one example call and says who applies it: a person, by hand. It warns that a deleted pool's ID is [blocked for 30 days](https://docs.cloud.google.com/iam/docs/manage-workload-identity-pools-providers).

## Feature 3: `check` runs the module's tests

- [ ] `tests/test_gcp_trust.py` copies the module to a temporary folder. It runs `init` and `test` there with each tool in `TOOLS`. Exit code 0 is the assertion.
- [ ] Break one condition locally and see the test fail. Quote that output in the report, then undo it.

## Feature 4: Re-runs are refused

**Interface:** a new refusal, `rerun`, in both gates. It applies to `issue_comment` events only, so the self-test can still be re-run.

- [ ] The gate reads `GITHUB_RUN_ATTEMPT`. Any value but `1`, empty included, gives `proceed=false` and `refusal=rerun`. It is the first rule after the commit is known.
- [ ] Tests, both workflows: attempt `1` proceeds. Attempts `2` and empty are refused. A `push` with attempt `2` proceeds.
- [ ] Reply: `This is a re-run. Comment the command again.`
- [ ] Docs: the design's two re-run gaps, the threat model's two re-run limits, and the troubleshooting line on **Re-run failed jobs**. State the rest of the gap: re-running only the run job skips the gate, and Google is what refuses it.

## Feature 5: Google sign-in and vendor secrets

**Interface:** three optional string inputs on both workflows, each with the default `""`: `workload_identity_provider`, `service_account` and `secret`. `secret` is a full version name, `projects/<project>/secrets/<name>/versions/latest`. A caller that sets none behaves as in v0.1.

Both steps sit in the run job, after the tools are installed and before `init`:

1. `google-github-actions/auth@9f7340860df7cdfaba9f643d21e26ff0024a5e77 # v3.1.0`, if `workload_identity_provider` is set.
2. The step with id `secret`, if `secret` is set. It reads the payload with `gcloud secrets versions access "$SECRET"`. The `ubuntu-26.04` image [includes `gcloud`](https://github.com/actions/runner-images/blob/main/images/ubuntu/Ubuntu2604-Readme.md), so no second action is needed.

**The secret step's rules, in order:**

- **Shape:** the payload is one non-empty JSON object, and every value is a non-empty string. Otherwise the step fails with a message that names the secret and no value.
- **Names:** each matches `^[A-Za-z_][A-Za-z0-9_]*$`. These are refused: `PATH`, `HOME`, `BASH_ENV`, `ENV`, `NODE_OPTIONS`, and any name that starts with `LD_`, `RUNNER_`, `ACTIONS_`, `GOOGLE_` or `CLOUDSDK_`.
- **`GITHUB_` names pass.** The GitHub provider reads `GITHUB_APP_ID`, `GITHUB_APP_INSTALLATION_ID` and `GITHUB_APP_PEM_FILE`. The runner [blocks only `NODE_OPTIONS`](https://github.com/actions/runner/blob/main/src/Runner.Worker/FileCommandManager.cs).
- **Masks:** print `::add-mask::` for every value before exporting any. Also mask each part of 8 characters or more between real newlines and between escaped `\n`. The provider unescapes the key, so its lines could appear alone. Write `%` as `%25`.
- **Export:** write each pair to `GITHUB_ENV` with a random delimiter, as the `text` step does.

**Tests,** in `tests/test_secret.py`, for both workflows, with a stub `gcloud`:

- [ ] `test_values_are_masked_then_exported`: a key with escaped `\n`, a value with a real newline, a value with `%`. Each arrives in `GITHUB_ENV` unchanged. Every mask comes first.
- [ ] `test_a_bad_payload_exports_nothing`: not JSON, a list, an empty object, a number value, an empty value, each kind of refused name, and `gcloud` failing. Exit code not 0, `GITHUB_ENV` empty, and no value in the output.
- [ ] `test_sign_in_comes_first`: the run job's order is checkout, tools, sign-in, secret, `init`. Both workflows hold the same two steps.

**Self-test:** the job `secret` extracts the step from `plan.yml` and runs it with a stub `gcloud` and made-up values.

- [ ] A later step sees `GITHUB_APP_ID` in its environment.
- [ ] The job sets one output to a masked value and one to `ok`. `verdict` expects the first to be empty and the second to be `ok`. This proves the mask on a real runner.

## Feature 6: The Google Cloud guide

- [ ] New `docs/google-cloud.md`, a how-to in the `plain-docs` page shape. It covers the project, the trust root, the two secrets, the three inputs and the weekly check.
- [ ] It gives the roles for each target, which the consumer's trust root grants:

  | Account | On the state bucket | On its own secret |
  |---|---|---|
  | `<target>-plan` | `roles/storage.objectViewer` | `roles/secretmanager.secretAccessor` |
  | `<target>-apply` | `roles/storage.objectUser` | `roles/secretmanager.secretAccessor` |

- [ ] **It tells the owner to run `tofu init` once in each new root, with their own login.** With no state yet, the `gcs` backend [locks and writes an empty one](https://github.com/opentofu/opentofu/blob/v1.13.13/internal/backend/remote-state/gcs/backend_state.go). The plan account cannot write, so the first `/plan` would fail.
- [ ] The caller example gains `schedule`, and its `plan` job runs on `schedule` too. A failed check [emails whoever last edited the cron line](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows).
- [ ] `docs/setup.md`: open Actions access when this repo is private. Take out the advice to let the admin role bypass the ruleset, because the kit's check fails on any bypass.
- [ ] `docs/design.md`: the built state of v0.2, decisions 1 to 6, one `iac-infra` target (`github`), and `modules/github-repo` starting in `iac-infra`. Google rows say "Built, not run live".
- [ ] `docs/threat-model.md`: turn the v0.2 marks into the current state.
- [ ] Delete this plan.

## Live tests

These need the real project, so you run them during `iac-infra` features 5 and 6. Until then, every Google claim is unproven.

| # | Test | Proves | Open question it answers |
|---|---|---|---|
| 1 | Apply the trust root, then plan it again | Google accepts the conditions, the mappings and the bindings. No changes are left | `attribute.target`, in part |
| 2 | `/plan github` replies with the imports | The right plan token gets in. The masked key signs in. Read-only bucket access is enough | `actor_id`, `job_workflow_ref`, `attribute.target` |
| 3 | On that run, re-run only the run job | Google refuses a re-run that skips the gate | Re-runs |
| 4 | From a throwaway branch, call `plan.yml` on `push`, with the target name `probe` and the real provider | Google refuses a wrong event and branch. Delete the branch and the environment `probe-plan` after | Both conditions, in part |
| 5 | The apply line works, and the next plan is clean | The right apply token gets in. `objectUser` is enough, although OpenTofu's docs [name Storage Object Admin](https://opentofu.org/docs/language/settings/backends/gcs/) | Both conditions, in part |
| 6 | Start the weekly check once by its schedule | A scheduled token gets in, and the plan is clean | Drift |
| 7 | Apply the `archive_on_destroy` pull request | Two sign-ins give one fingerprint on real repos | None |

**These stay unproven even then:**

- Google's owner check on its own. The gate already stops a stranger's comment, so no such token reaches Google.
- A plan token at the apply pool, and the reverse. The tests check the binding text only.

## The six v0.2 open questions

| Question | Answer now | Still needs |
|---|---|---|
| Should Google refuse a re-run, and `/plan` a newer commit? | Yes to the first, no to the second (decision 3) | Live test 3 |
| Does a comment run's token name the commenter as `actor_id`? | GitHub's docs say the actor [triggered the run](https://docs.github.com/en/actions/reference/workflows-and-actions/contexts). They do not name comments | Live test 2 |
| What is `job_workflow_ref` for a call pinned by SHA? | The path, `@`, then the ref. The docs show no such token. The condition drops everything after `@` | Live test 2 |
| Do the `attribute.target` mapping and its binding work? | Google documents [the binding's form](https://docs.cloud.google.com/iam/docs/principal-identifiers), and nothing on a colon in the value | Live tests 1 and 2 |
| Do both conditions accept the right token and refuse the wrong ones? | Google documents [`split` for mappings](https://docs.cloud.google.com/iam/docs/workload-identity-federation), not for conditions | Live tests 1 to 6 |
| Does Renovate bump a workflow pinned by SHA? | Yes, [if a version comment follows the SHA](https://docs.renovatebot.com/modules/manager/github-actions/) | A look after v0.2.0 is tagged. Renovate must be able to read this private repo |

## Review focus

Each is an input the design does not mention. The named feature tests it.

1. A key whose lines reach a log one by one, unescaped (feature 5).
2. A secret value that holds `%`, which the runner decodes in a mask (feature 5).
3. An import that also changes a setting: both show in the fingerprint (feature 1).
4. A list setting that is only partly unknown (feature 1).
5. A target name too long for a service account (feature 2).

## What `iac-infra` must change

These are follow-ups for its own later session. Nothing here edits that repo.

- Drop `GITHUB_OWNER` from both secret payloads.
- Create both buckets, both secrets and their role bindings in `gcp/trust`.
- Add an owner step: run `tofu init` in `github` once, before the first `/plan`.
- Pin the workflows by `main` commit until v0.2.0 is tagged.
- Expect no apply from an old line after an upgrade.

## Left out

- Counts and fingerprints for moves and output edits. The commit in the apply line already pins the code that causes them.
- A `/plan` that names a commit. Decision 3 closes the larger gap.
- A CI plan of the trust root. `iac-infra` lists it as later work.

TL;DR: six small pull requests, two tracks at first. You decide six points, push three branches and merge. Google sign-in stays unproven until `iac-infra` runs it live, so the tag waits for that.
