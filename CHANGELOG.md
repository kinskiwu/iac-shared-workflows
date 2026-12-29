# Changelog

## v0.3.0 (2026-12-29)

- Type a shorter word than the target name in comments: set the new `command_name` input. The word replaces the target name in comments and apply lines.

## v0.2.1 (2026-12-28)

- When an apply fails or is cancelled before its apply step, the reply says it never started. A re-run, or a run that never got a runner, keeps the old warning.
- Both gates ignore edited and deleted comments, whatever `types` the caller lists.
- Only comment and scheduled runs create a GitHub deployment record. On `push` or `pull_request`, a job fails if its environment has a custom deployment protection rule.
- The gate and report jobs run on `ubuntu-slim`, which costs a third as much per minute in a private repo.
- Replies colour the lines a plan changes, not only those it adds or destroys. Each such line starts with `!` before its `~`.
- The plan reply now says "To apply these changes", because another plan with the same changes also applies.
- Every script step has a name in the run log.
- The workflows install mise 2026.12.8, up from 2026.12.6.

## v0.2.0 (2026-12-28)

- Plan and apply with Terraform: set the new `tool` input to `terraform`. OpenTofu stays the default.
- The fingerprint covers only what changes: changing settings, imports, deletes and Terraform actions. Plan again after the upgrade, because old apply lines stop working.
- Replies count imports.
- Long plan text is cut at a line end.
- Sign in to Google Cloud and load vendor secrets with three optional inputs.
- A re-run of a comment command never plans or applies again. Comment the command again. Re-running only the report job repeats the old reply.

## v0.1.0 (2026-12-24)

- Plan and apply OpenTofu from the owner's pull request comments, with no cloud account.
