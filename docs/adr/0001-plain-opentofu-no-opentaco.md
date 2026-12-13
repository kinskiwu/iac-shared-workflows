# ADR 1: Plain OpenTofu, no OpenTaco

Status: proposed, 2026-12-13.

## Context

The October design ran OpenTaco (formerly Digger) backendless inside the shared workflows. Even then it replaced OpenTaco's apply with custom steps, generated per-target configs for Stacks, and needed a spike with five fatal criteria. Today's first consumers are vanilla OpenTofu repos with one or two roots, and one person applies.

OpenTaco is active: the `diggerhq/digger` repo had commits in December 2026 ([commits](https://github.com/diggerhq/digger/commits/develop)). It now centres on a state backend and remote runs ([docs](https://docs.opentaco.dev)). Terragrunt Stacks support is still an open issue ([digger#1924](https://github.com/diggerhq/digger/issues/1924)). Its current docs do not describe a backendless mode; whether that mode still works is unverified.

## Decision

**The shared workflows run `tofu` directly, with no OpenTaco or other orchestrator.**

## Alternatives

- **OpenTaco backendless.** Gives impacted-project detection, PR locks and comment commands. With one or two roots, planning every root takes seconds, and apply after merge needs no PR locks ([ADR 2](0002-apply-after-merge-by-owner-dispatch.md)).
- **OpenTaco with its backend or GitHub App.** Adds a third-party app with write access to private repos, or a hosted service to run and pay for.
- **Atlantis.** Needs a server.

## Consequences

- No third-party orchestrator in the trust path, and no spike to pass.
- Change detection for Terragrunt comes from Terragrunt itself: `--filter '[main...HEAD]'` lists changed units ([run](https://docs.terragrunt.com/reference/cli/commands/run)).
- No comment-driven UX; the owner uses the `plan` label and `workflow_dispatch`.
