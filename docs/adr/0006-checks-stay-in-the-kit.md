# ADR 6: Checks stay in the kit

Status: proposed, 2026-12-13.

## Context

Every consumer adopts the agent-safeguards kit, whose `agentic.yml` runs the kit's checks and the repo's own commands on each PR with no credentials. It judges a PR with the base branch's config. iac-atlas and iac-gcp already list `fmt`, `validate`, TFLint, `tofu test` and zizmor as kit commands.

## Decision

**iac-shared-workflows ships no checks workflow.** It covers only what needs GCP credentials: plan, drift and apply.

## Alternatives

- **A shared `checks.yml` (October).** Duplicates the kit, and a consumer would run two check jobs.

## Consequences

- Checks follow the kit's release and pins, not this repo's.
- Branch protection requires the kit's `check`. The `plan` job is not required, because it skips on bot PRs until the owner labels them.
