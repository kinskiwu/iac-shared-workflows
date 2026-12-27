# Troubleshooting

Most replies tell you what to do next. These need more.

## Replies

| You see | What to do |
|---|---|
| `Plan failed` | Open the run and fix the error, then push and comment `/plan`. For `Provider dependency changes detected`, run `tofu init` or `terraform init`, whichever the target uses, and commit the lock file. For `This is a re-run` in the run, only comment `/plan` again |
| `Apply stopped` | Nothing was applied, because the changes differ from the ones you reviewed. Read the new plan, then comment its apply line if you agree |
| `Apply failed` or `Apply cancelled` | Some changes may be live. Open the run, then comment `/plan` to see what's left. Don't use **Re-run failed jobs**, because a re-run never plans or applies again |
| `This is a re-run` | Post the command again as a new comment. A re-run of a comment command never plans or applies again. Re-running only the report job repeats the old reply |
| `Not mergeable` | If the pull request is already merged, it can't be applied. Open a new one, then plan and apply there. If it's closed but not merged, reopen it. If it has conflicts, resolve them and comment `/plan`. Otherwise GitHub was still checking for conflicts, so comment the same line again |
| `Behind the default branch, or wrong base` | Update the branch or change its base. Then plan, approve and apply again, because an update makes a new commit |
| `The plan text was withheld` | GitHub found a masked secret in it. Read the plan in the run |

## No reply at all

Look for a run in the **Actions** tab first.

| You see | Why |
|---|---|
| No run | `iac.yml` isn't on your default branch |
| A run with every job skipped | The comment is on an issue, or doesn't start with `/plan` or `/apply` |
| A run that passed | The command or target is misspelled, `/apply` has no target, or the comment isn't the repo owner's |
| A failed run | GitHub rejected `iac.yml`, or a job failed before it could reply. If an apply ran, comment `/plan` |
