# ADR 2: Apply after merge by owner dispatch

Status: proposed, 2026-12-13. Reverses October owner decision 2 (apply on the PR), pending the owner.

## Context

October applied on the PR after the owner's `digger apply` comment. Its reason: with apply after merge, merging releases the credential, and a write collaborator such as `agent-safeguards-bot` can merge. Apply on the PR needed a gate job, commit statuses, PR locks and lock release.

GCP can check who started a run through the `actor_id` claim ([OIDC reference](https://docs.github.com/en/actions/reference/security/oidc)). So the credential can be tied to the owner's dispatch rather than to the merge.

## Decision

**The owner applies one root at a time by `workflow_dispatch` on `main`, passing the fingerprint of the plan they reviewed.** The apply job plans, compares fingerprints, applies that saved plan in the same job, then re-plans and expects no changes. The apply pool accepts only `workflow_dispatch` on `main` by the owner, from `apply.yml`.

## Alternatives

- **Apply on the PR after a comment (October).** Needs the gate job, statuses and locks above, and an applied but unmerged PR leaves `main` behind reality.
- **Apply automatically on merge.** One click less, but a bot merge after the owner's approval would apply, and the applied plan would not be tied to a reviewed one.
- **Environment required reviewers.** Not available on private repos under Pro ([environments](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)).

## Consequences

- Two owner acts per change: merge, then dispatch with a pasted fingerprint.
- `main` can hold merged but unapplied code. Drift reports it until the owner applies.
- If `main` or the live system moved since the PR plan, the apply stops and prints a new fingerprint to review.
- The same path covers drift repair and reverts; no break-glass mode exists.
