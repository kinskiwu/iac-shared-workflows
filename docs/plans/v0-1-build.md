# Release v0.1 implementation plan

> **For agentic workers:** one child session builds one task and opens one pull request. The manager session reviews it. The owner merges it. Do not start the next task before that merge. Steps use checkbox (`- [ ]`) syntax.

**Goal:** `/plan` and `/apply` comments plan and apply an OpenTofu fixture in this repo, with no cloud account.

**Architecture:** Two reusable workflows, `plan.yml` and `apply.yml`, each with three jobs: gate, run, report. All logic is inline Bash. Offline tests extract each step's script from the workflow file and run it against a stub `gh`. `selftest.yml` calls the real workflows on every pull request.

**Tech stack:** GitHub Actions, OpenTofu, mise, Bash, jq. Python's `unittest` and `yq` for tests. actionlint, ShellCheck and zizmor for linting.

**Spec:** [design.md](../design.md). It wins over this plan. If the two disagree, stop and tell the manager.

## Tasks

| # | Pull request | Checked when it lands by |
|---|---|---|
| 1 | Agent instructions, licence, changelog, this plan | Manager review. No CI exists yet |
| 2 | Kit gate, tool pins, linters, fixture roots | The kit's `check` job runs on this pull request |
| 3 | `plan.yml`, with its tests and the plan half of `selftest.yml` | Gate tests; two real plans with equal fingerprints |
| 4 | `apply.yml`, with its tests and the apply half of `selftest.yml` | Gate tests; one real apply, one refused, one stale plan refused |
| 5 | `iac.yml`, this repo's caller | Linters. After the merge, the owner comments `/plan` on task 6's pull request |
| 6 | README, threat model, changelog line. Deletes this plan | Links, and the live replies from task 5 |

## Global constraints

- Build only what the design lists for v0.1. No Google sign-in, vendor secret step, `modules/`, `tool` input, `policy_dir` input or Terragrunt.
- The only inputs are `target` and `root`, plus `fingerprint` on `apply.yml`. No GitHub secrets.
- Pin each action by full commit SHA with a `# vX.Y.Z` comment. Look the SHA up with `gh api`. On 2026-12-24: `actions/checkout` v7.0.1 is `3d3c42e5aac5ba805825da76410c181273ba90b1`, and `jdx/mise-action` v5.7.0 is `c722c743dbd892aaee8cd40b27c07c71f159aa28`.
- Pin each tool exactly in `mise.toml`. On 2026-12-24: OpenTofu 1.13.13, actionlint 1.7.12, zizmor 1.33.1, ShellCheck 0.12.0, yq 4.55.1.
- Workflow-level `permissions: {}`. Job permissions: gate `contents: read` and `pull-requests: read`; run `contents: read` and `id-token: write`; report `pull-requests: write`.
- Untrusted text, such as the comment, plan text and any run job output, reaches a script through `env` only. Never put `${{ }}` inside `run:`.
- Each script starts with `set -euo pipefail`.
- `tofu apply` runs only in GitHub Actions. The kit's `no-iac-mutation` guard blocks it locally, and a script must not route around that.
- `.github/workflows/`, `mise.toml`, the kit config and `tests/` are gate files. A pull request that changes one holds no other file types, except the docs the kit allows.
- Follow the kit's `conventions` skill: an issue first, a draft pull request, lowercase commit subjects, no attribution lines. Self-review is one `/code-review` round on tasks 2 to 5. The manager's review is the second round.
- No employer names, counts or identifiers. The author is "Kinski Wu".
- Leave `docs/adr/` and `docs/2026-12-24-three-repo-redesign.md` alone.

## Choices the design left to the builder

| Question | Choice | Why |
|---|---|---|
| How plan text reaches the report job | A job output, unencoded | GitHub drops an output that holds a masked value, so a leak fails closed. The reply then says the text was withheld. Encoding would defeat this |
| Cutting a long plan | First 60,000 bytes, then a line that points at the run log | A comment holds 65,536 characters |
| `mergeable` | `GET /pulls/{n}`: open, and `.mergeable == true`. Retry up to 5 times, 3 seconds apart, while it is `null`. Still `null` refuses | GitHub computes the value in the background |
| `undiverged` | The base is the default branch, and `GET /compare/{base}...{commit}` has `behind_by == 0` | A pull request onto another branch would pass a check against its own base |
| `approved` | The owner's last review that is not `COMMENTED` or `PENDING` is `APPROVED` at the head commit | A plain comment does not withdraw an approval on GitHub either |
| Plan concurrency | On the run job: `plan-<target>-<pull number or ref>`, `cancel-in-progress: true` | At workflow level, a stranger's comment could cancel the owner's plan |
| Apply concurrency | On the run job: `apply-<target>`, `queue: max` | The default drops a waiting apply |
| Timeouts | Gate 5, plan 30, apply 60, report 5 minutes | |
| Run job tools | `jdx/mise-action` with `cache: false`, a pinned `version`, and `working_directory` set to `root` | An apply must not restore a cache that other runs wrote |
| Refusals | The run stays green and the reply names the rule. An error or drift turns it red | A comment-triggered run reports on `main`, so a refusal would mark `main` as broken |
| Unknown target | No reply | Each call knows only its own target. The README says so |
| Events other than comments | `schedule` for plan only. `pull_request` and `push` take the commit from the event. Any other event fails | `push` lets the self-test run on `main` |
| Drift proof in the self-test | An offline test of the drift step | A job that calls a reusable workflow cannot expect a failure |
| Fixture roots | `alpha`: one `terraform_data` and a `for_each` pair. `beta`: one `terraform_data` | Two targets show `/plan` against `/plan beta` |

The design's self-test also names the vendor secret export. That step ships in v0.2, and so does its test.

## Review focus

1. A comment with trailing spaces, a Windows line ending or more lines below the command: read the first line, trimmed.
2. `/planet`, `/plan alpha extra`, or an apply line with a short commit: `/planet` is ignored. The other two get a `command` refusal when they name this target.
3. Plan text that holds backticks, `@names` or a fake apply line: it stays inside one code fence and the real line comes last.
4. A run job that fails before it writes any output: the report still replies, with a link to the run.
5. A pull request with more than 100 reviews, or whose fork was deleted: all review pages are read, and a missing head repo is refused.

## File map

| File | Holds | Task |
|---|---|---|
| `AGENTS.md`, `CLAUDE.md` | Kit rules, the check command, the repo's own rules | 1 |
| `.github/pull_request_template.md`, `LICENSE`, `CHANGELOG.md`, `.gitignore` | Template from the kit, MIT, an Unreleased heading, OpenTofu's local files | 1 |
| `.agent-safeguards.toml`, `.pre-commit-config.yaml`, `.claude/settings.json`, `renovate.json`, `.github/workflows/agentic.yml` | Kit adoption | 2 |
| `mise.toml` | Tool pins; the `lint`, `test` and `check` tasks | 2 |
| `tests/fixture/alpha/main.tf`, `tests/fixture/beta/main.tf` | Fixture roots | 2 |
| `tests/test_fixture.py` | The fixture plans changes from an empty state | 2 |
| `.github/workflows/plan.yml`, `.github/workflows/apply.yml` | The reusable workflows | 3, 4 |
| `.github/workflows/selftest.yml` | Calls both on `pull_request` and on `push` to `main` | 3, 4 |
| `tests/workflow_steps.py` | Test helper: run one workflow step's script | 3 |
| `tests/test_plan.py`, `tests/test_apply.py` | Step tests | 3, 4 |
| `.github/workflows/iac.yml` | This repo's caller | 5 |
| `README.md`, `docs/threat-model.md` | Reader docs | 6 |

---

### Task 1: Instructions and licence

**Produces:** `mise run check` named in `AGENTS.md` as the one local check command.

- [ ] Copy the kit's `AGENTS.kit.md`, pull request template and `docs/plans/.gitkeep` at the kit release named in the brief. Replace `just check` with `mise run check`.
- [ ] Add a short "This repo" section to `AGENTS.md`: `docs/design.md` is the source of truth; the older docs contradict it; workflow logic stays inline; `tofu apply` runs only in Actions.
- [ ] Generate `CLAUDE.md` with the kit's `sync-claude-md`, not by hand.
- [ ] Add `LICENSE` (MIT, 2026 Kinski Wu), `CHANGELOG.md` with `## Unreleased` only, and `.gitignore` for `.terraform/`, `*.tfstate*` and `tfplan`.
- [ ] Verify: the kit's `checks/run` passes `instructions-lint` on the branch.

### Task 2: Kit gate, tools and fixture

**Produces:** the `check` job; `mise run lint`, `mise run test`, `mise run check`; the roots `tests/fixture/alpha` and `tests/fixture/beta`.

- [ ] `.agent-safeguards.toml`: `work_types = ["iac"]`, `protected_paths = ["tests/"]`, `fast = ["lint"]`, `full = ["lint", "tests"]`. The commands call the tools directly, so the base branch's list judges a pull request:
  - `lint`: `actionlint`, `zizmor --offline --persona auditor .github`, `tofu fmt -check -recursive`
  - `tests`: `python3 -m unittest discover -s tests`
- [ ] `agentic.yml` is the kit template, plus `jdx/mise-action` with `install: false` before the kit action. The kit action's `setup` runs `mise install`, then adds `mise bin-paths` to `GITHUB_PATH`.
- [ ] `renovate.json` extends `config:recommended` and the kit preset at the same tag.
- [ ] If actionlint rejects the `ubuntu-26.04` label, declare it in `.github/actionlint.yaml`.
- [ ] Test first: `test_each_root_plans_changes` runs `tofu init -input=false -lockfile=readonly`, then `tofu plan -detailed-exitcode` in a temporary copy of each root, and asserts exit code 2.
- [ ] Verify: `mise run check` passes, and so does the `check` job.

### Task 3: `plan.yml`

**Consumes:** the fixture roots and the lint and test commands.

**Produces:**
- `plan.yml` inputs `target`, `root`; outputs `outcome` (`changes`, `clean`, `refused` or `skipped`) and `fingerprint` (16 hex characters).
- Step ids `gate`, `plan`, `fingerprint`, `text`, `drift`, `report`. Task 4 reuses the names.
- `workflow_steps.run_step(workflow: str, job: str, step: str, env: dict[str, str], responses: dict[str, object], cwd: Path) -> StepResult`, with `exit_code: int`, `outputs: dict[str, str]`, `calls: list[list[str]]` and `stdout: str`. It reads the script with `yq`, puts a stub `gh` first on `PATH`, and answers API paths from `responses`. Steps therefore pipe `gh api` into `jq` and never use `--jq`.

Gate outputs: `proceed`, `commit`, `pull`, `refusal`. The owner check compares `github.event.comment.user.id` with `github.event.repository.owner.id`.

- [ ] Gate tests, one table-driven method:

| Case | Expected |
|---|---|
| Owner, `/plan` | `proceed=true`, `commit` is the head SHA |
| Owner, `/plan alpha` on target `alpha`; same with `\r` and a second line | `proceed=true` |
| Owner, `/plan beta` on target `alpha`; `/planet` | `proceed=false`, no refusal |
| Another user ID, `/plan` | `proceed=false`, no refusal, no `gh` call |
| Owner, `/plan alpha extra` | Refusal names `command` |
| Head repo differs, or is `null` | Refusal names `same-repo` |
| `schedule`, `push` | `proceed=true`, `commit` is `GITHUB_SHA` |
| `pull_request` | `proceed=true`, `commit` is the event's head SHA |
| `workflow_dispatch` | Non-zero exit |

- [ ] Fingerprint tests, using `tofu plan` only: `alpha` planned in two folders gives one fingerprint; a changed input gives another; the script is the design's `jq` filter.
- [ ] Drift tests: `schedule` with `changes` exits non-zero; `schedule` with `clean` and `issue_comment` with `changes` exit 0.
- [ ] Report tests, on the body the stub `gh` received: a normal plan ends with `/apply alpha <commit> <fingerprint>` in its own code block; text that holds a run of backticks sits in a longer fence; empty text says it was withheld; a fingerprint that is not 16 hex characters prints no apply line; a failed run links to the run.
- [ ] Implement the three jobs. The run job uses environment `<target>-plan`, checks out the gate's `commit` with `persist-credentials: false`, and writes `tfplan` to `RUNNER_TEMP`. `tofu plan -detailed-exitcode` sets `outcome`: 0 is `clean`, 2 is `changes`, anything else fails.
- [ ] The report job runs with `if: always()`, on `issue_comment` only, when the gate proceeded or refused. It posts to `POST /repos/{repo}/issues/{pull}/comments`. Reply wording follows the design.
- [ ] `selftest.yml`: `plan-a` and `plan-b` call `plan.yml` on root `alpha` with targets `selftest-a` and `selftest-b`. A `verdict` job fails unless both outcomes are `changes` and the fingerprints match. Skip pull requests from forks.
- [ ] Verify: `mise run check`, the `check` job and `selftest` pass.

### Task 4: `apply.yml`

**Consumes:** task 3's step ids, helper and `plan.yml` outputs.

**Produces:** `apply.yml` inputs `target`, `root`, `fingerprint` (default empty, ignored for a comment); output `outcome` (`applied`, `stale`, `refused` or `skipped`).

- [ ] Gate tests, one table-driven method. Each refused case changes one thing in a passing set:

| Case | Expected |
|---|---|
| All rules hold | `proceed=true`; `commit` and `fingerprint` come from the comment |
| Another user ID | `proceed=false`, no refusal, no `gh` call |
| Another target | `proceed=false`, no refusal |
| Short commit, missing fingerprint, or an extra word | `command` |
| Fork, or `null` head repo | `same-repo` |
| `mergeable` is `false`; `null` on all 5 tries; pull request closed | `mergeable` |
| `behind_by` is 1; base is not the default branch | `undiverged` |
| Comment's commit is not the head | `head` |
| No review; approval of an older commit; `CHANGES_REQUESTED` or `DISMISSED` last; approval by someone else | `approved` |
| Approval on the second page of reviews; approval, then a `COMMENTED` review | `proceed=true` |
| Pull request opened by the owner, no review | `proceed=true` |
| `pull_request` event with the `fingerprint` input | `proceed=true` |
| `schedule` | Non-zero exit |

- [ ] Report tests: `applied` gives counts and "Merge this pull request now."; `stale` gives the new plan and a new apply line; a refusal gives `Rule not met: <rule>.` and one sentence on the fix.
- [ ] Implement the run job on environment `<target>`: init, plan with the state lock, fingerprint, compare, `tofu apply -input=false tfplan`, then `tofu plan -detailed-exitcode`, which must exit 0. A mismatch sets `stale` and skips the apply.
- [ ] `selftest.yml` gains three jobs: `apply` with `plan-a`'s fingerprint, expecting `applied`; `apply-stale` with `0000000000000000`, expecting `stale`; and `saved-plan`, which saves a plan, changes the state with another apply, and fails unless applying the saved plan fails with OpenTofu's stale plan message.
- [ ] Verify: `mise run check`, the `check` job and `selftest` pass.

### Task 5: `iac.yml`

**Consumes:** both workflows, by local path (`./.github/workflows/plan.yml`).

- [ ] `on: issue_comment: types: [created]` only. No schedule. Jobs `plan` and `apply` carry the design's `if:` conditions and a matrix of `alpha` and `beta`, each with its root.
- [ ] Add one `# zizmor: ignore[dangerous-triggers]` that names the gate job as the reason.
- [ ] Verify: `mise run check` and the `check` job pass. The live check follows the merge.

### Task 6: README and threat model

**Consumes:** the real replies from a live `/plan` on this pull request.

- [ ] `README.md` has the sections in the design's "What the README teaches". It marks what v0.1 lacks: Google sign-in, drift on a real backend, Terragrunt.
- [ ] "Operate" lists every reply and every refusal rule with its fix: `command`, `same-repo`, `mergeable`, `undiverged`, `head`, `approved`. It says an unknown target gets no reply.
- [ ] `docs/threat-model.md` has one row per row of the design's summary: threat, control, how to check it, OWASP item. A control that ships in v0.2 says so.
- [ ] The threat model adds two rows: run job output is untrusted, because pull request code runs there; and a comment by a tool signed in as the owner counts as the owner's.
- [ ] `CHANGELOG.md` gets one line for v0.1.0. Delete this plan.
- [ ] Verify: each link resolves, and the `check` job passes.

## The design's v0.1 build-time tests

| Claim | Proved by |
|---|---|
| Equal code and state give equal fingerprints across jobs | Task 3, `selftest` job `verdict` |
| `tofu apply tfplan` refuses a plan made before the state changed | Task 4, `selftest` job `saved-plan` |
| A comment from an account with no write access starts a run, and the gate stops it | The gate's stop: tasks 3 and 4. The run's start: an owner step after the repo is public, from a second account |
| The repo admin can bypass the approval rule, and the agent App cannot | An owner step, once the owner has set the ruleset |
