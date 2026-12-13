# ADR 5: Vendor secrets as JSON in Secret Manager

Status: proposed, 2026-12-13.

## Context

Vendor credentials (Atlas, later Okta) must never be GitHub secrets. Each job fetches them through its own service account at run time. Okta's private key is multi-line PEM, which `KEY=value` lines cannot carry. Secret Manager's free tier covers 6 active versions per billing account ([pricing](https://cloud.google.com/secret-manager/pricing)).

## Decision

**One secret version per vendor, target and role, holding a JSON object of environment variable names to values.** The job reads it with `google-github-actions/get-secretmanager-secrets`, masks every line of every value, checks each key against `^[A-Z][A-Z0-9_]*$` and a denylist of runner variables, and exports it.

## Alternatives

- **`KEY=value` lines (iac-atlas's draft).** Cannot hold multi-line values.
- **One secret per value.** Uses more versions; Atlas plus Okta would leave the free tier.
- **GitHub environment secrets.** Breaks the rule that vendor keys live only in Secret Manager, with a Data Access log on every read.

## Consequences

- The owner writes JSON when filling a secret. Locally: `gcloud secrets versions access latest --secret=<name> | jq -r 'to_entries[] | "export \(.key)=\(.value|@sh)"'`.
- Changing the format later means rewriting every vendor secret.
