# Security

**Report a hole privately with [GitHub's report form](https://github.com/kinskiwu/iac-shared-workflows/security/advisories/new).** Please don't open a public issue or pull request for it.

Include:

- the commit you pinned
- the comment, pull request or setting that triggers it
- what an attacker gains

Test only in a repo you own, and leave real secrets out of the report.

## What counts

Report anything that gets past a control these workflows claim, such as:

- someone other than the repo owner running `/plan` or `/apply`
- an apply whose changes differ from the plan the owner read
- a secret shown in a reply or a log
- a run that signs in to Google Cloud when `modules/gcp-trust` should refuse it

The threat model already lists:

- the [gaps in who can run the workflows](docs/threat-model.md#who-can-run-the-workflows)
- the [risks accepted on purpose](docs/threat-model.md#accepted-by-the-owner)
- the [known limits](docs/threat-model.md#known-limits)

A new way to abuse one of them still counts.

## Fixes

Fixes land on `main` and go into the next release. Older releases don't get them. The [changelog](CHANGELOG.md) lists what each release changes.

**You pin these workflows by commit, so a fix reaches you only when you [upgrade](docs/setup.md#upgrade).** If you use `modules/gcp-trust`, also change its `ref` and apply your trust root again.
