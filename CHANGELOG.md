# Changelog

## Unreleased

- Plan and apply with Terraform: set the new `tool` input to `terraform`. OpenTofu stays the default.
- The fingerprint covers only what changes: changing settings, imports, deletes and Terraform actions. Plan again after the upgrade, because old apply lines stop working.
- Replies count imports.

## v0.1.0 (2026-12-24)

- Plan and apply OpenTofu from the owner's pull request comments, with no cloud account.
