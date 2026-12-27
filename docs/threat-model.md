# Threat model

What can go wrong when a comment runs a pull request's code, and what stops it.

One person is the only approver and the only applier. That limit is accepted for a personal setup.

## How to read the table

- **With sign-in** marks a control for a caller that signs in to [Google Cloud](google-cloud.md). None has run against real Google Cloud.
- **OWASP item** is the closest item in the [OWASP Top 10 for Agentic Applications](https://genai.owasp.org/top-10-for-agentic-applications-2026/).
- A test name refers to [`tests/test_plan.py`](../tests/test_plan.py) or [`tests/test_apply.py`](../tests/test_apply.py). `mise run test` runs them.
- A job name, such as `apply-stale`, refers to [`selftest.yml`](../.github/workflows/selftest.yml).

## Threats

| Threat | Control | How to check it | OWASP item |
|---|---|---|---|
| Someone else comments `/apply` | The gate stops the run. **With sign-in:** Google refuses a comment run whose actor is not the owner | `test_gate_fails_closed`. On a public repo, comment from a second account | ASI03 Identity and Privilege Abuse |
| A pull request edits its caller or the pin | Comment runs use [the default branch's workflow file](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#issue_comment) | Change the pin in a pull request, comment `/plan`, and check the version the run used | ASI04 Agentic Supply Chain Vulnerabilities |
| A pin names [a fork's commit](https://docs.github.com/en/actions/reference/security/secure-use) | The owner checks each new pin. Google checks the workflow's path, not its commit | [Compare the commit with `main`](setup.md#check-the-pinned-commit) | ASI04 Agentic Supply Chain Vulnerabilities |
| A branch workflow calls `apply.yml` at an unreviewed version | Agents lack the **Workflows** permission. An environment's branch limit covers its own target only. **With sign-in:** Google accepts `main` only: comment events, and schedules for plan | Check each agent App's permissions | ASI03 Identity and Privilege Abuse |
| Another account calls the public workflows | The caller's run uses its own repo and environments. **With sign-in:** Google checks the repo owner's numeric ID | Read the run job's steps and [the trust conditions](../modules/gcp-trust/main.tf) | ASI03 Identity and Privilege Abuse |
| A commit lands after the plan or the approval | The apply line and the approval name one commit. Apply checks out that commit | `test_gate_decides_what_may_be_applied`, `test_gate_refuses_an_old_commit_at_once`. Read the `ref` of the checkout step | ASI09 Human-Agent Trust Exploitation |
| A commit lands between the owner's read and `/plan` | Accepted. The reply names the planned commit. **With sign-in:** the guide gives the plan account no write role | Compare the commit in the reply with the one you read | ASI09 Human-Agent Trust Exploitation |
| The live system changes between plan and apply | The fingerprints differ and apply stops, if the change reaches [what the fingerprint covers](#known-limits) | `verdict` (it checks `apply-stale`), `saved-plan`, `test_apply_runs_only_the_reviewed_plan` | ASI08 Cascading Failures |
| Pull request code runs with the plan credential | Plan runs only on the owner's command. Forks are refused. **With sign-in:** the guide gives the plan account and its vendor key read access only | `test_gate_decides_who_may_plan_what`, `test_gate_fails_closed` | ASI05 Unexpected Code Execution |
| A write token sits beside pull request code | The run job holds `contents: read` and `id-token: write` only | Read `permissions` on the `run` job in both workflows | ASI05 Unexpected Code Execution |
| A forged plan record | There is no record. The owner's comment carries the commit and the fingerprint | `apply.yml` reads both from the comment | ASI02 Tool Misuse and Exploitation |
| A plan file leaks secrets | It never leaves the job | No step in either workflow uploads it | ASI03 Identity and Privilege Abuse |
| Plan text shows private data | A public repo holds demo data only. Nothing enforces this | Read the data before you make a repo public | ASI02 Tool Misuse and Exploitation |
| The comment text reaches a shell | It is passed through `env` only | No `${{ }}` appears inside `run:`. `mise run lint` runs zizmor | ASI05 Unexpected Code Execution |
| An applied pull request is never merged | The `Applied` reply says to merge now. A caller with a [weekly check](google-cloud.md#the-weekly-check) then fails on `main` | `test_an_apply_gives_its_counts_and_asks_for_the_merge`, `test_drift_fails_a_scheduled_run_with_changes` | ASI08 Cascading Failures |
| Pull request code forges the run job's output | The report job accepts only digits as counts and 16 hex characters as a fingerprint. It fences the plan text | `test_run_job_outputs_are_not_trusted` | ASI09 Human-Agent Trust Exploitation |
| A tool signed in as the owner comments | Not checked. Accepted by the owner on 2026-12-24. Give agents their own App, never your token | Check which account each agent's `gh` uses | ASI03 Identity and Privilege Abuse |

## Known limits

**Run job output is untrusted.** The planned commit's code runs there, including its `mise.toml` and providers. It can write any plan text, counts or fingerprint. Read the diff, not only the reply.

**Only a cloud's own trust rules limit the run job's token.** The job has `id-token: write`, so pull request code can request a token. The workflows sign in only when the caller sets `workload_identity_provider`. That sign-in has not run against real Google Cloud. If a cloud already trusts your repo's tokens, check that trust before you use these workflows.

**A caller that signs in gives planned code the plan identity.** Pull request code run by `/plan` can use it, before any approval. That code can read every value in the plan secret. The credentials file in the checkout is one more way to the identity. Masking hides exact values and lines only. A line split off by a written `\n` is masked on its own only if it holds 8 characters or more. A value that is split, wrapped, hashed or re-encoded can still show.

**The fingerprint covers only what changes.** It names each change's address and actions, the settings that change, imports, deletes and Terraform actions. A move-only or output-only difference does not change it. The counts leave out Terraform actions, so read the plan text.

**A live change to a setting that is not itself changing does not stop an apply.** A value known only after apply is compared as unknown, without its old value.

**A delete of an object with an `id` is named by that ID only.** A live change to its settings does not stop the delete. A plain delete or forget of an object without an `id` is named by all its settings.

**A replace of an object without an `id` is named by its address and changing settings only.** A swapped object there can go unnoticed.

**A fingerprint can confirm a guessed secret.** It is a hash of the changes, sensitive values included. Someone who knows the rest of the change can test guesses for a weak secret offline.

**The gate checks once.** An apply that waits in the queue does not check the approval again. Nor does it recheck the head, the pull request's state or the base branch. It does plan again and compare the fingerprint.

**The gate refuses a re-run of a comment command.** Anyone with write access can [re-run a workflow run](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/re-run-workflows-and-jobs), and it keeps the original actor. A re-run of only the run job, or of failed jobs, can skip the gate. It then reuses the commit the gate allowed.

**The run job refuses a re-run that skips the gate.** Its first step fails before any pull request code runs. Google refuses it again, for a caller that signs in. Google's refusal has not run live. A run that started before the workflows refused re-runs can be re-run without that refusal for up to 30 days. Google still refuses it for a caller that signs in. Give no agent write access to **Actions**.

**`push` and `pull_request` callers skip the comment checks.** The gate then checks no commenter and no approval. Only the self-test calls the workflows that way.

**A comment by a tool signed in as the owner counts as the owner's.** The same holds for the owner's personal token.
