# ADR 3: Trust in two WIF pools

Status: proposed, 2026-12-13. Must match iac-gcp, which hosts the pools; sent to the iac-gcp session, not yet confirmed.

## Context

Consumers' caller files run from the PR's branch on `pull_request`, so a PR can edit its inputs, triggers and pin. The decision of who gets a credential must sit where a PR cannot reach it. A GCP principal names a pool and an attribute, not a provider ([principal identifiers](https://docs.cloud.google.com/iam/docs/principal-identifiers)). Google requires an attribute condition for GitHub tokens and recommends numeric `*_id` claims ([WIF for pipelines](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines)).

## Decision

- **Two pools in iac-gcp's platform project, `github-plan` and `github-apply`, one provider each, shared by every consumer.**
- The plan condition requires this repo's `plan.yml`, and either a `pull_request` run started by the owner or a `push`, `schedule` or `workflow_dispatch` run on `main`.
- The apply condition requires this repo's `apply.yml`, `workflow_dispatch`, `main` and the owner as actor.
- Plan SAs bind to `attribute.repository_id/<repo id>`; apply SAs bind to the subject `repo:kinskiwu/<repo>:environment:<target>`.
- Jobs impersonate service accounts rather than using direct federation.
- iac-gcp creates the pools, SAs, bindings, state buckets, keys and secret containers; this repo ships no OpenTofu module.

## Alternatives

- **One pool per consumer (October).** Needs a module per consumer and still has to separate plan from apply inside each pool.
- **One pool for both.** A binding keyed on `repository_id` would accept plan tokens for the apply SA.
- **A consumer module in this repo.** CI in iac-gcp cannot fetch a module from another private repo with its own `GITHUB_TOKEN`.
- **Direct federation.** Cloud Run does not support it ([supported services](https://docs.cloud.google.com/iam/docs/federated-identity-supported-services)).

## Consequences

- Adding a consumer is one entry in iac-gcp and no change here.
- A second maintainer is one more ID in two conditions.
- Renaming this repo or its workflow files means editing both conditions and every caller.
