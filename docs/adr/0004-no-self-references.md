# ADR 4: No self-references

Status: proposed, 2026-12-13.

## Context

A reusable workflow cannot use its own repo's composite actions by relative path from a consumer; it must name them by repo and ref. A commit cannot contain its own SHA, so October needed a two-commit release that rewrote self-pins. A called workflow's `GITHUB_TOKEN` belongs to the caller, so it cannot check out this private repo to reach scripts.

## Decision

**`plan.yml` and `apply.yml` use only third-party actions pinned by SHA and inline `run:` steps.** Inline shell is linted by actionlint with ShellCheck. A release is one commit on `main` and one tag.

## Alternatives

- **Composite actions with self-pins (October).** Removes about 30 duplicated lines, at the cost of the two-commit release and a self-pin check.
- **One workflow with a mode input.** GCP could then not tell plan from apply by workflow path.

## Consequences

- Setup steps repeat in both workflows. The self-test runs both, so a divergence fails there.
- Inline steps stay short. One that outgrows about 30 lines is a reason to revisit this ADR.
