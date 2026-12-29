# Threat model

Threats, controls and accepted risks when comments run pull request code. OWASP calls the main risk [Poisoned Pipeline Execution](https://owasp.github.io/www-project-top-10-ci-cd-security-risks/CICD-SEC-04-Poisoned-Pipeline-Execution).

**Read the diff before authorizing a plan.** No software here can tell good code from bad. Your reading is the control.

## Who can run the workflows

**The current configuration accepts `/plan` and `/apply` only from the repo owner.** Each workflow's gate compares the commenter's numeric GitHub ID with the owner's.

| Who | What they can do |
|---|---|
| The owner | Run `/plan` and `/apply` |
| The owner's agents and bots | Open pull requests and trigger tests. Their `/plan` and `/apply` comments are ignored |
| Anyone else | Comment, and be ignored. They can't open a pull request here |
| Another account | Call these workflows from its own repos, on its own account. It gets no access to the owner's |

- **Tests from a fork** can't be started by an outsider here, because [only collaborators can open pull requests](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/disabling-pull-requests). Set the same limit on your own public repo, or anyone's fork can start its tests. Those runs get [a read-only token](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflows-in-forked-repositories). By default, GitHub [asks for approval first](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository) for a first-time contributor.
- **This repo's self-test** plans and applies the [test fixtures](../tests/fixture) with no comment. A bot's pull request can change those files, so its own code runs there. The trust conditions refuse such a run. The self-test skips forks.
- **A schedule** can run a plan with no comment, on the default branch only.

Four gaps remain:

- **A tool with the owner's login or token counts as the owner.** It could open and apply a pull request without approval. The owner accepts this risk; check which account each agent's `gh` uses.
- **Someone who can add workflow files can skip the comment.** A workflow they write can call `apply.yml` on `push`, where nothing checks who asked. Google refuses that run, for a caller that signs in.
- **A schedule runs merged code with the plan identity.** Where the default branch needs no approval, anyone who can merge can run code there that the owner never read. The [setup guide](setup.md#3-protect-your-default-branch) asks for one approval.
- **v0.2.0 and earlier need `types: [created]` in the caller.** Anyone with write access can [edit the owner's comment](https://docs.github.com/en/communities/moderating-comments-and-conversations/managing-disruptive-comments#editing-a-comment). Without that line, the edited comment runs there, and the gate still sees the owner as its author.

**Give each agent its own GitHub App, without the Workflows permission and without write access to Actions.**

## How to read the table

- **With sign-in** marks a control requiring [Google Cloud](google-cloud.md) sign-in. [Verification](verification.md) separates live results from untested refusals.
- **OWASP** is the closest item in the [OWASP Top 10 for Agentic Applications](https://genai.owasp.org/top-10-for-agentic-applications-2026/): ASI02 Tool Misuse and Exploitation, ASI03 Identity and Privilege Abuse, ASI04 Agentic Supply Chain Vulnerabilities, ASI05 Unexpected Code Execution, ASI08 Cascading Failures, ASI09 Human-Agent Trust Exploitation.
- A test name refers to [`tests/test_plan.py`](../tests/test_plan.py) or [`tests/test_apply.py`](../tests/test_apply.py). `mise run test` runs them.
- A job name, such as `apply-stale`, refers to [`selftest.yml`](../.github/workflows/selftest.yml).

## Threats

| Threat | Control | How to check it | OWASP |
|---|---|---|---|
| Someone else comments `/apply` | The gate ignores it. **With sign-in:** Google refuses a comment run whose actor is not the owner | `test_gate_fails_closed`. On a public repo, comment from a second account | ASI03 |
| A pull request edits its caller or the pin | Comment runs use [the default branch's workflow file](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#issue_comment) | Change the pin in a pull request, comment `/plan`, and check the version the run used | ASI04 |
| A pin names [a fork's commit](https://docs.github.com/en/actions/reference/security/secure-use) | The owner checks each new pin. Google checks the workflow's path, not its commit | [Compare the commit with `main`](setup.md#check-the-pinned-commit) | ASI04 |
| A branch workflow calls `apply.yml` at an unreviewed version | Agents lack the **Workflows** permission. An environment's branch limit covers its own target only. **With sign-in:** Google accepts `main` only: comment events, and schedules for plan | Check each agent App's permissions | ASI03 |
| Another account calls the public workflows | The caller's run uses its own repo and environments. **With sign-in:** Google checks the repo owner's numeric ID | Read the run job's steps and [the trust conditions](../modules/gcp-trust/main.tf) | ASI03 |
| A commit lands after the plan or the approval | The apply line and the approval name one commit. Apply checks out that commit | `test_gate_decides_what_may_be_applied`, `test_gate_refuses_an_old_commit_at_once`. Read the `ref` of the checkout step | ASI09 |
| The live system changes between plan and apply | The fingerprints differ and apply stops, if the change reaches [what the fingerprint covers](#the-fingerprint) | `verdict` (it checks `apply-stale`), `saved-plan`, `test_apply_runs_only_the_reviewed_plan` | ASI08 |
| Pull request code runs with the plan credential | A comment plan runs only for the owner, and never on a fork's branch. **With sign-in:** the guide gives the plan account and its vendor key read access only | `test_gate_decides_who_may_plan_what`, `test_gate_fails_closed` | ASI05 |
| A write token sits beside pull request code | The run job holds `contents: read` and `id-token: write` only | Read `permissions` on the `run` job in both workflows | ASI05 |
| Pull request code forges the run job's output | The report job accepts only digits as counts and 16 hex characters as a fingerprint. It fences the plan text | `test_run_job_outputs_are_not_trusted` | ASI09 |
| Someone forges a stored plan | None is stored. The owner's comment carries the commit and the fingerprint | `apply.yml` reads both from the comment | ASI02 |
| A plan file leaks secrets | It never leaves the job | No step in either workflow uploads it | ASI03 |
| The comment text reaches a shell | It is passed through `env` only | No `${{ }}` appears inside `run:`. `mise run lint` runs zizmor | ASI05 |
| A comment word starts the wrong target | Each target answers to one word, compared literally. `command_name` takes plain characters only. The owner gives each target its own word: a call sees only its own inputs | `test_the_command_name_takes_the_targets_place_in_comments`. Read the caller's matrix | ASI02 |
| An applied pull request is never merged | The `Applied` reply says to merge now. A caller with a [weekly check](google-cloud.md#the-weekly-check) then fails on `main` | `test_an_apply_gives_its_counts_and_asks_for_the_merge`, `test_drift_fails_a_scheduled_run_with_changes` | ASI08 |

## Accepted by the owner

- **One person approves and applies changes.** The current configuration provides no separation of duties. Team use requires [adapting authorization](design.md#who-may-apply).
- **Pull request code runs during `/plan`, before any approval.** The owner reads the diff first.
- **A commit pushed just before `/plan` can be planned unread.** The reply names the planned commit, so compare it with the one you read.
- **Plan text on a public repo is public.** Such a repo should hold demo data only, and nothing enforces this.

## Known limits

### Pull request code

[A picture](design.md#2-split-each-command-into-three-jobs) shows what each job can touch.

**Run job output is untrusted.** Pull request code includes `mise.toml` and providers. It can forge plan text, counts, fingerprints and results.

During apply, that code runs before fingerprint comparison.

**Only a cloud's own trust rules limit the run job's token.** The job has `id-token: write`, so pull request code can request a GitHub token for a cloud. This holds even for a caller that never signs in. If a cloud already trusts your repo's tokens, check that trust before you use these workflows.

**A caller that signs in gives planned code the plan identity.** That code can read the state and every value in the plan secret, and send them elsewhere. The credentials file in the checkout is one more way to the identity.

**Masking hides exact values and lines only.** A value that is split, wrapped, hashed or re-encoded can still show. A line split off by a written `\n` needs 8 characters or more to be masked on its own.

### The fingerprint

**It covers only what changes.** These differences do not stop an apply:

- a move, or a change to an output
- a live change to a setting that is not itself changing
- the old value of a setting that is known only after apply
- a live change to the settings of an object that is deleted by its `id`
- a swapped object, when a replaced object has no `id`

The counts leave out Terraform actions, so read the plan text.

**It can confirm a guessed secret.** It is a hash of values from the plan's JSON, which holds [sensitive values in plain text](https://opentofu.org/docs/cli/commands/show/). Someone who knows the rest of the change can test guesses for a weak secret offline. Use long, random values for any secret in a plan.

### The gate

**It checks once.** A queued apply does not recheck the approval, the head, the pull request's state or the base branch. It does plan again and compare the fingerprint.

**Callers on `push` and `pull_request` skip the comment checks.** The gate then checks no commenter and no approval. Only the self-test calls the workflows that way.

### Two pull requests at once

**Nothing locks a target between pull requests.** Before an applied pull request merges, another plan can propose undoing it. Merge the first, then plan the next.

### Re-runs

Anyone with write access can [re-run a workflow run](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs), and it keeps the original actor. A re-run of a comment command is stopped in three places:

1. The gate refuses it.
2. A re-run of only the run job, or of failed jobs, can skip the gate. The run job's first step then fails, before any pull request code runs.
3. Google refuses it again, for a caller that signs in. The plan pool [refused a scheduled run's re-run](verification.md#live-tests) in a live test.

**v0.1.0 does not refuse re-runs, so upgrade from it.** A run it started can still be re-run for up to 30 days after that run.

**TL;DR:** only the owner's comment runs `/plan` or `/apply`, if the caller keeps to the setup guide. Read the diff before you comment, because the code runs at once.
