# Troubleshooting

## Replies

| You see | Why | What to do |
|---|---|---|
| `Plan failed` | The run has an error | Open the run and fix it. Push, then comment `/plan` |
| `Provider dependency changes detected`, in the run | The lock file is missing or out of date | Run `tofu init` or `terraform init`, whichever the target uses. Commit the lock file |
| `Apply stopped` | The changes differ from the ones you reviewed. Nothing was applied | Read the new plan. Comment its apply line if you agree |
| `Apply failed` or `Apply cancelled` | Some changes may be live, unless the reply says the apply never started | Open the run, then comment `/plan` to see what's left |
| `This is a re-run` | A re-run of a comment command never plans or applies | Comment the command again |
| `Not mergeable` | The pull request is closed, merged or in conflict, or GitHub was still checking | See [Not mergeable](#not-mergeable) |
| `Behind the default branch, or wrong base` | The branch is out of date, or targets another branch | Update the branch or change its base. Plan, approve and apply again |
| `The plan text was withheld` | GitHub found a masked secret in it | Read the plan in the run |

**After a failed apply, don't use Re-run failed jobs.**

Re-runs do not plan or apply. Re-running the report job repeats its previous reply.

### Not mergeable

- **Merged:** it can't be applied any more. Open a new pull request, then plan and apply there.
- **Closed, not merged:** reopen it.
- **In conflict:** resolve the conflicts, then comment `/plan`.
- **None of these:** GitHub was still checking. Comment the same line again.

## No reply at all

Look for a run in the **Actions** tab first.

| You see | Why |
|---|---|
| No run | `iac.yml` isn't on your default branch |
| A run with every job skipped | The comment is on an issue, or doesn't start with `/plan` or `/apply` |
| A green run | The command or target is misspelled, `/apply` has no target, or the comment isn't the repo owner's. A target with a [`command_name`](setup.md#shorten-a-targets-word) answers only to that word |
| A failed run | GitHub rejected `iac.yml`, an input is wrong, or a job failed before it could reply. `tool` takes `tofu` or `terraform`; `command_name` takes one plain word. If an apply ran, comment `/plan` |
