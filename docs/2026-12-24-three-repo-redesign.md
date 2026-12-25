# Three-repo redesign

Date: 2026-12-24. Status: draft for the owner's approval. Nothing is built.

This design replaces the handover of the same date. It revises [design.md](design.md), the `iac-okta` design and the `iac-atlas` design.

## Goal

**The repos prove one claim: AI agents change identity infrastructure and never hold a credential.**

The design serves two outcomes:

- The owner stops changing GitHub repo settings by hand, and no agent gets admin power.
- A reader sees IAM architect judgement in running code, including agent identity.

## Goals, non-goals and anti-goals

**Goals:**

- Every reusable piece is public: workflows, trust code, the GitHub settings module and the Okta demo.
- Only real values stay private: project IDs, private repo names and the Atlas config.
- One small public loop runs end to end before anything else grows.
- `iac-okta` gives the owner Terragrunt practice with OpenTofu.

**Non-goals:**

- An orchestrator such as OpenTaco or Atlantis.
- A production Okta org with real people.
- Terragrunt in `iac-infra`.

**Anti-goals:**

- Any bot or agent with admin rights.
- Another design revision with no resource built.
- An employer name, count or identifier in any repo.

## Approaches

| Approach | Public | Private | Verdict |
|---|---|---|---|
| A. Repos by system | Workflows, Okta demo | Google Cloud, Atlas, GitHub settings | Rejected. The trust model is described but not shown |
| B. Public code, private values | All reusable code | A thin repo of values | Rejected. The code is visible but has no stated argument |
| C. B, led by the agent claim | As B, plus a threat model and an agent identity slice | As B | **Chosen** |

C costs the same as B, because nothing is built. It differs in what the public side argues, what is cut and what ships first.

## The repos

| Repo | Visibility | Tool | Holds |
|---|---|---|---|
| `iac-shared-workflows` | Public | OpenTofu for fixtures | `plan.yml`, `apply.yml`, `modules/gcp-trust`, `modules/github-repo`, the threat model |
| `iac-okta` | Public | Terragrunt Stacks with OpenTofu | A demo Okta setup in two orgs, with fake people and registered agents |
| `iac-infra` | Private | Plain OpenTofu | One folder each for Google Cloud, GitHub settings and Atlas |

`iac-infra` replaces the separate `iac-gcp` and `iac-atlas` repos.

## How a change flows

1. An agent opens a PR through the agent author GitHub App. It holds no cloud or vendor credential.
2. The `agent-safeguards` kit runs its checks with no credentials.
3. The owner reads the diff and adds the `plan` label.
4. `plan.yml` plans each changed root. It prints the plan and its fingerprint.
5. The owner approves and merges.
6. The owner starts the apply on `main` with the fingerprint.
7. `apply.yml` applies the saved plan only when the fingerprint matches.
8. A scheduled plan fails when the live system differs from the code.

Google Cloud gives a plan token only to a run the owner started. It gives an apply token only to an owner-started run on `main`.

## Trust

The pool conditions in [design.md](design.md#identity-and-trust) stay. These parts change:

| December draft | This design |
|---|---|
| The workflows repo is private | It is public, after a scan of code and history |
| Trust code lives in `iac-gcp` | It lives in `modules/gcp-trust` here. The `iac-infra` trust root calls it with the real values |
| Plan access is bound to the repo ID | It is bound per folder or org, through the GitHub environment in the token subject |
| One `prod` environment per repo | One per folder in `iac-infra`, such as `github-prod`. `iac-okta` has `staging` and `production` |
| The workflows run `tofu` only | A `tool` input selects `tofu` or `terragrunt`. Each Terragrunt unit is one root |
| Agents author as `agent-safeguards-bot` | Agents author through the agent author GitHub App |
| Environment reviewers are unavailable | Public repos add the owner as required reviewer on production environments ([environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)) |

Plan environments carry no reviewers. A fork PR gets no token, because its actor is not the owner.

The threat model lives in `docs/threat-model.md` here. Each row names a way an agent could misuse the pipeline, the control that stops it and how to check it. Rows map to the [OWASP Top 10 for Agentic Applications](https://genai.owasp.org/2025/12/09/owasp-top-10-for-agentic-applications-the-benchmark-for-agentic-security-in-the-age-of-autonomous-ai/).

## iac-okta

```
iac-okta/
├── root.hcl
├── catalog/units/                  # groups, apps, policies, administrators, agents, personas
├── staging/terragrunt.stack.hcl
├── production/terragrunt.stack.hcl
├── modules/
├── guardrails/                     # Conftest policies with fixtures
└── docs/
```

The two orgs are new Okta Integrator orgs. The owner's playground org stays separate.

### Keep

| Item | Reason |
|---|---|
| Two orgs from one Terragrunt Stacks catalog | Promotion is one visible block added to a stack file |
| Split plan and apply identities per org, keys only in Secret Manager | The core least-privilege evidence |
| Apply after merge with the plan fingerprint | Matches the shared workflows |
| A small set of plan policy checks | Each is proven by a planted failure |
| Group naming rules: `access_`, `push_`, `core_`, `adm_` | Readable to any IAM reviewer |
| Fake personas on a test domain, and the PII scan already built | Makes public plans safe |
| Scheduled drift check | Comes with the shared workflows |
| Agent registry slice | See [Agent slice](#agent-slice) |

The first policy checks are: no Everyone assignments, admin grants in one unit only, and no deletes of protected groups.

### Cut

| Item | Reason |
|---|---|
| OpenTaco, comment commands and the gate job | The shared workflows replace them. OpenTaco has no Stacks support ([digger#1924](https://github.com/diggerhq/digger/issues/1924), open) |
| The JML engine contract and all that serves it | The engine is not built. It returns as a work order if the engine targets this repo |
| Log retention exports | Operations work that shows no IAM judgement in a demo |
| The HIPAA and SOX mapping table | Unassessed claims add risk in public. A short list of what a real deployment must change stays |
| Per-environment encryption keys for state | The data is fake. The bucket's default encryption is enough |
| Break-glass and recovery drills | They need real stakes to mean anything |
| Org2Org plan-only module | It cannot run on free orgs |
| Private-on-Pro setup and the public-flip runbook | The repo is public from the start, after a scan |
| Earned-autonomy rules and the reviewer agent | They belong to the `agent-safeguards` kit |

### Defer

| Item | Reason |
|---|---|
| Group rule preview | The most original IAM piece, but heavy. It is the second milestone |
| Change classes read from the plan | Useful once there are enough PRs to classify |
| Sign-in federation from production to staging | Needs both orgs stable first |
| Salesforce app | One vendor app can wait |
| Agent-to-app access and MCP server resources | They follow the first registered agent |
| Admin role governance and certificate-bound tokens | Early-access features. The owner decides whether to enable them |

### Agent slice

- The provider is `okta/okta` 8.2.0 or later. That release adds `okta_ai_agent` and 16 related resources ([release notes](https://github.com/okta/terraform-provider-okta/releases/tag/v8.2.0)).
- The first unit registers one `okta_ai_agent` in staging, by PR.
- The owner's free org shows **Directory > AI Agents**, seen on 2026-12-24.
- Registering an agent through the API is untested. If the org refuses, the unit ships plan-only with mocked tests.

## iac-infra

```
iac-infra/
├── gcp/trust/    # pools, providers, service accounts and bindings
├── gcp/main/     # state buckets, secret containers, budget alert
├── github/       # repo settings, through modules/github-repo
└── atlas/        # the flat consumers root from the Atlas design
```

- Each folder has its own state, plan identity and apply identity.
- No folder reads another folder's state. Values pass as plain inputs.
- The owner applies `gcp/trust` by hand. CI only plans it, daily.
- Other folders get a weekly drift check.

### GitHub folder

- **Two new GitHub Apps.** One reads settings for plans. One has Administration: write for applies. Their keys live only in Secret Manager.
- **The existing agent Apps get no admin rights.**
- **Repos are archived, never deleted.** The module sets `archive_on_destroy`. A policy check rejects any plan that deletes a repo.
- **Import comes first.** The first plan for a repo must show imports and no changes.
- **The trial repo is `agent-safeguards`.**
- **First settings:** the PR approval rule, merge methods, branch deletion on merge and labels.
- **Later settings:** security features and Actions permissions.
- **Approvals are set per repo.** Repos where agents author PRs require 1 approval. An author cannot approve their own PR, so repos the owner commits to by hand keep 0.
- **A written recovery path** works without OpenTofu, using the owner's own login.

### Atlas folder

The Atlas design carries over, with two changes:

- Its contract with Google Cloud becomes plain inputs inside `iac-infra`.
- Its network access and backup decisions stay proposed, pending the owner.

## Where the drafts go

| Draft | Goes to |
|---|---|
| `iac-shared-workflows/docs/design.md` and its decision records | They stay, revised for the changes under [Trust](#trust) |
| `iac-atlas/docs/` | `iac-infra/atlas/docs/` |
| `iac-gcp`, which is empty | Removed once `iac-infra` exists |
| `iac-okta/docs/design.md` | Rewritten to this design's scope |
| `iac-okta/docs/plans/` and `docs/prompts/` | Deleted. A new plan follows approval |
| `iac-okta` scripts and `justfile` | Kept |

**Do not delete `iac-atlas` or `iac-shared-workflows` before their content is pushed. Neither has a remote.**

## Order of work

| Step | Work | Done when |
|---|---|---|
| 1 | Shared workflows | The self-test plans and applies the fixture with both tools |
| 2 | `gcp/trust` and `gcp/main` | The owner has applied trust, and a CI plan of it shows no changes |
| 3 | Thin `iac-okta` slice: one group and one registered agent in staging | An agent-authored PR is planned, merged and applied in public |
| 4 | GitHub folder | `agent-safeguards` imports with no changes, then one rule changes by PR |
| 5 | Atlas folder | The first consumer plans and applies |
| 6 | The rest of the `iac-okta` keep list | Each policy check catches its planted failure |

One step is active at a time.

## Owner-only steps

- Create each GitHub repo and set its visibility.
- Create the two Okta orgs and their four service apps.
- Grant the service app scope for AI agents.
- Create the Google Cloud project and apply `gcp/trust`.
- Create the two GitHub Apps.
- Fill every secret in Secret Manager.

## Decisions

**Stated by the owner:**

- Agents never approve their own PRs. The owner approves.
- `iac-okta` is for the portfolio. Nothing real depends on it.
- Terragrunt with OpenTofu, in `iac-okta` only.
- Any repo may be public or private.

**Proposed, not yet confirmed by the owner:**

- Approach C.
- No OpenTaco.
- The order of work.
- The JML contract leaves `iac-okta`.
- The keep, cut and defer lists.
- Public `modules/gcp-trust` and `modules/github-repo`.
- Two GitHub Apps, split by plan and apply.
- The first GitHub settings and the per-repo approval rule.
- Daily drift for trust, weekly for the rest.
- The owner as required reviewer on public production environments.

## Tests at build

These are unverified. Each is tested at the step shown.

| Claim | Step |
|---|---|
| A SHA-pinned call to the public workflows gives the expected `job_workflow_ref` | 2 |
| A `labeled` run carries the labeler as `actor_id` | 2 |
| A plan job's token subject carries its environment | 2 |
| Terragrunt Stacks units plan and apply as separate roots with saved plans | 1 |
| The pinned Terragrunt and OpenTofu versions work together | 1 |
| The free org registers an agent through the API, and with which scope | 3 |
| Cross App Access works on the free org | After 3 |
| The repo admin role can or cannot bypass a ruleset on a personal repo | 4, on a scratch repo |
| GitHub Pro is active. The rulesets API answered on a private repo, which suggests yes | 4 |

## Not doing

- OpenTaco, Atlantis or any orchestrator.
- An admin bot, or admin rights for an agent App.
- Terragrunt in `iac-infra`.
- State reads across `iac-infra` folders.
- The JML contract in `iac-okta`.
- Google Cloud Agent Identity and Microsoft Entra Agent ID.
- Creating repos by code.

TL;DR: three repos prove that agents change identity infrastructure without holding a credential. All reusable code is public and only values are private. `iac-okta` uses Terragrunt and registers AI agents as code. Shared workflows are built first, then one thin public loop.
