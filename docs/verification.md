# Verification

## Not proven

- A drift check that finds changes, in a live run.
- The fork refusal, in a live run.
- A stranger's comment, in a live run.
- A real apply of a Terraform action.
- The `command_name` input, in a live comment run. It has offline tests only.
- Google's owner check on its own. The gate already stops a stranger's comment, so no such token reaches Google.
- A plan token at the apply pool, and the reverse. The tests check the binding text only.
- Google's refusal of a comment run's re-run. The run job's first step stops it before Google sees it.
- Any refusal by the apply pool. Live tests 3 and 4 used the plan pool. `apply.yml` has no schedule, and its first step refuses a comment re-run before Google sees it.

## Evidence

The self-test runs on three of the [test fixtures](../tests/fixture). They hold `terraform_data` resources and use local state. The [live tests](#live-tests) use real GitHub settings and a remote state.

| Claim | Evidence |
|---|---|
| Equal code and state give equal fingerprints. A reviewed plan applies and re-plans clean. A wrong fingerprint applies nothing | [`selftest.yml`](../.github/workflows/selftest.yml), with both tools |
| The tool refuses a plan saved before a state change | `selftest.yml`, job `saved-plan`, with both tools |
| The fingerprint names what changes, imports and Terraform actions included | `tests/test_fingerprint.py` and `tests/test_tool_input.py`, offline. `selftest.yml` for imports |
| Each gate rule refuses, and odd API values never pass | `tests/test_plan.py`, `tests/test_apply.py` and `tests/test_tool_input.py`, offline |
| Secret values are masked, and bad payloads export nothing | `tests/test_secret.py`, offline. `selftest.yml`, job `secret`, with a stub `gcloud` and made-up values |
| The trust conditions and bindings are as written, and Google accepts them | `tests/test_gcp_trust.py`, with a mocked provider. Live test 1 |
| The right runs sign in to Google, read a real secret, and plan and apply with a remote state. Apply takes the state lock | Live tests 2, 5 and 7 |
| A run's token names the commenter, the called workflow's path and the environment as the trust conditions expect | Live tests 2 and 5 |
| A scheduled run signs in as the plan identity and finds no changes | Live test 6 |
| The plan pool refuses a `push` run from another branch | Live test 4 |
| The plan pool refuses a scheduled run's re-run. It accepted the same run's first attempt | Live tests 3 and 6 |
| A second copy of an apply line waits its turn, then applies nothing | Live, in a private repo |
| `/apply` is refused without approval, and works with it | Live, on https://github.com/kinskiwu/iac-shared-workflows/pull/15, with an early version |
| `/plan` and `/apply` comments work with each tool | Live, on https://github.com/kinskiwu/iac-shared-workflows/pull/27 |
| An agent App's `/plan` is ignored. A re-run is refused by the gate, and by the run job | Live, on https://github.com/kinskiwu/iac-shared-workflows/pull/45 |

**Before each tag, the owner runs `/plan` and `/apply` on a pull request here.** The self-test skips the comment checks. Nothing enforces this step.

## Live tests

These run in a private repo that manages GitHub settings with these workflows.

| # | Test | Proves | Result |
|---|---|---|---|
| 1 | Apply the trust root, then plan it again | Google accepts the conditions, the mappings and the bindings, and no changes are left | Passed |
| 2 | `/plan` a target that imports live objects | The right plan token gets in, the masked key signs in, and read-only bucket access is enough | Passed |
| 3 | Re-run only the run job of a comment run. Then re-run a scheduled run | The job's first step refuses the comment re-run. It lets the scheduled one pass, so Google must refuse it | Passed. `The given credential is rejected by the attribute condition.` |
| 4 | From a throwaway branch, call `plan.yml` on `push` with the real provider | Google refuses a wrong event and branch | Passed. `The given credential is rejected by the attribute condition.` |
| 5 | The apply line works, and the next plan is clean | The right apply token gets in, and `roles/storage.objectUser` is enough | Passed |
| 6 | Start the weekly check once by its schedule | A scheduled token gets in, and the plan is clean | Passed |
| 7 | Change one setting on many live objects | Two sign-ins give one fingerprint on real repos | Passed |
