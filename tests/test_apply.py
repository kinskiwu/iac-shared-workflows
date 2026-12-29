import os
import tempfile
import unittest
from itertools import product
from pathlib import Path

from workflow_steps import TOOLS, InTurn, StepResult, find_step, load_workflow, run_step

WORKFLOW = "apply.yml"
HERE = Path(__file__).parent
REPO = "octo/iac"
OWNER = 1001
STRANGER = 2002
HEAD = "3f2a1c9d0b6e4a8f7c215d9e3b0a6f4c8d2e1b7a"
OLDER = "5c4b3a29181706f5e4d3c2b1a09f8e7d6c5b4a39"
MAIN = "0a1b2c3d4e5f60718293a4b5c6d7e8f901234567"
FINGERPRINT = "9b1de07a44c1f0aa"
APPLY = f"/apply alpha {HEAD} {FINGERPRINT}"
PULL_PATH = f"repos/{REPO}/pulls/7"
COMPARE_PATH = f"repos/{REPO}/compare/main...{HEAD}"
REVIEWS_PATH = f"{PULL_PATH}/reviews?per_page=100"
OUTPUTS = ("proceed", "commit", "fingerprint", "refusal", "pull")
REACTION = ["api", f"repos/{REPO}/issues/comments/55/reactions", "-f", "content=eyes"]


def pull_request(**changed: object) -> dict:
    return {
        "state": "open",
        "mergeable": True,
        "user": {"id": STRANGER},
        "head": {"sha": HEAD, "repo": {"id": 1}},
        "base": {"ref": "main", "repo": {"id": 1}},
    } | changed


def review(state: str = "APPROVED", commit: str = HEAD, user: int = OWNER) -> dict:
    return {"state": state, "commit_id": commit, "user": {"id": user}}


def gate(api: dict[str, object] | None = None, **changed: str) -> StepResult:
    """Run the gate on a comment that meets every rule, with `api` and env `changed`."""
    env = {
        "GITHUB_EVENT_NAME": "issue_comment",
        "GITHUB_REPOSITORY": REPO,
        "GITHUB_SHA": MAIN,
        "GITHUB_RUN_ATTEMPT": "1",
        "ACTION": "created",
        "TARGET": "alpha",
        "COMMENT": APPLY,
        "COMMENTER": str(OWNER),
        "OWNER": str(OWNER),
        "PULL": "7",
        "COMMENT_ID": "55",
        "HEAD": "",
        "FINGERPRINT": "",
        "DEFAULT_BRANCH": "main",
        "TOOL": "tofu",
    }
    responses = {
        PULL_PATH: pull_request(),
        COMPARE_PATH: {"behind_by": 0},
        REVIEWS_PATH: [[review()]],
    }
    return run_step(
        WORKFLOW, "gate", "gate", env | changed, responses | (api or {}), HERE
    )


def pull(**changed: object) -> dict[str, object]:
    return {"api": {PULL_PATH: pull_request(**changed)}}


def reviews(*pages: object) -> dict[str, object]:
    return {"api": {REVIEWS_PATH: list(pages)}}


def compare(response: object) -> dict[str, object]:
    return {"api": {COMPARE_PATH: response}}


def event(name: str, **changed: str) -> dict[str, str]:
    return {"GITHUB_EVENT_NAME": name, "ACTION": "", "COMMENT": "", "PULL": ""} | changed


class GateTest(unittest.TestCase):
    def test_gate_decides_what_may_be_applied(self) -> None:
        proceed = ("true", HEAD, FINGERPRINT, "", "7")
        ignored = ("false", "", "", "", "")

        def refused(rule: str, commit: str = HEAD) -> tuple[str, ...]:
            return ("false", commit, "", rule, "7")

        cases = {
            "all rules hold": ({}, proceed),
            "trailing spaces": ({"COMMENT": f"  {APPLY}  "}, proceed),
            "windows line endings": ({"COMMENT": f"{APPLY}\r\nthanks\r\n"}, proceed),
            "comment ignores the input": ({"FINGERPRINT": "0" * 16}, proceed),
            "another target": (
                {"COMMENT": APPLY.replace("alpha", "beta")},
                ignored,
            ),
            "another target, short": ({"COMMENT": "/apply beta"}, ignored),
            # An unquoted right side of `==` would match any word here.
            "a target that reads as a pattern": ({"TARGET": "*"}, ignored),
            "no target": ({"COMMENT": "/apply"}, ignored),
            "another word": ({"COMMENT": APPLY.replace("/apply", "/applyx")}, ignored),
            "command on a later line": ({"COMMENT": f"hi\n{APPLY}"}, ignored),
            "empty comment": ({"COMMENT": ""}, ignored),
            "short commit": (
                {"COMMENT": f"/apply alpha {HEAD[:7]} {FINGERPRINT}"},
                refused("command"),
            ),
            "short fingerprint": ({"COMMENT": APPLY[:-1]}, refused("command")),
            "no fingerprint": ({"COMMENT": f"/apply alpha {HEAD}"}, refused("command")),
            "no commit": ({"COMMENT": "/apply alpha"}, refused("command")),
            "extra word": ({"COMMENT": f"{APPLY} now"}, refused("command")),
            "capital letters": (
                {"COMMENT": f"/apply alpha {HEAD.upper()} {FINGERPRINT}"},
                refused("command"),
            ),
            "fork": (
                pull(head={"sha": HEAD, "repo": {"id": 2}}),
                refused("same-repo"),
            ),
            "deleted fork": (
                pull(head={"sha": HEAD, "repo": None}),
                refused("same-repo"),
            ),
            "repos without ids": (
                pull(head={"sha": HEAD, "repo": {}}, base={"ref": "main", "repo": {}}),
                refused("same-repo"),
            ),
            "conflicts": (pull(mergeable=False), refused("mergeable")),
            "mergeable is a word": (pull(mergeable="true"), refused("mergeable")),
            "closed": (pull(state="closed"), refused("mergeable")),
            "no state": (pull(state=None), refused("mergeable")),
            "behind": (compare({"behind_by": 1}), refused("undiverged")),
            "no behind_by": (compare({}), refused("undiverged")),
            "behind_by is a word": (compare({"behind_by": "0"}), refused("undiverged")),
            "no comparison": (compare(None), refused("undiverged")),
            "another base": (
                pull(base={"ref": "release", "repo": {"id": 1}}),
                refused("undiverged"),
            ),
            "no default branch": ({"DEFAULT_BRANCH": ""}, refused("undiverged")),
            "not the head": (
                {"COMMENT": APPLY.replace(HEAD, OLDER)},
                refused("head", OLDER),
            ),
            "no review": (reviews([]), refused("approved")),
            "older commit approved": (
                reviews([review(commit=OLDER)]),
                refused("approved"),
            ),
            "changes requested last": (
                reviews([review(), review("CHANGES_REQUESTED")]),
                refused("approved"),
            ),
            "dismissed last": (
                reviews([review(), review("DISMISSED")]),
                refused("approved"),
            ),
            "someone else approved": (
                reviews([review(user=STRANGER)]),
                refused("approved"),
            ),
            "reviewer id is a word": (
                reviews([review() | {"user": {"id": str(OWNER)}}]),
                refused("approved"),
            ),
            "deleted reviewer": (
                reviews([review() | {"user": None}]),
                refused("approved"),
            ),
            "approval without a commit": (
                reviews([review() | {"commit_id": None}]),
                refused("approved"),
            ),
            "no state last": (
                reviews([review(), review() | {"state": None}]),
                refused("approved"),
            ),
            "reviews are an error object": (
                {"api": {REVIEWS_PATH: {"message": "Server Error"}}},
                refused("approved"),
            ),
            "no reviews at all": ({"api": {REVIEWS_PATH: None}}, refused("approved")),
            "author without an id": (
                {"api": {PULL_PATH: pull_request(user=None), REVIEWS_PATH: [[]]}},
                refused("approved"),
            ),
            "approval on the second page": (
                reviews([review(user=STRANGER)] * 100, [review()]),
                proceed,
            ),
            "approval, then a comment": (
                reviews([review(), review("COMMENTED")]),
                proceed,
            ),
            "approval, then a draft": (
                reviews([review(), review("PENDING")]),
                proceed,
            ),
            "changes requested, then approval": (
                reviews([review("CHANGES_REQUESTED", OLDER), review()]),
                proceed,
            ),
            "owner's own pull request": (
                {"api": {PULL_PATH: pull_request(user={"id": OWNER}), REVIEWS_PATH: []}},
                proceed,
            ),
            "pull request event": (
                event("pull_request", HEAD=HEAD, FINGERPRINT=FINGERPRINT),
                ("true", HEAD, FINGERPRINT, "", ""),
            ),
            "push": (
                event("push", FINGERPRINT=FINGERPRINT),
                ("true", MAIN, FINGERPRINT, "", ""),
            ),
        }
        for name, (inputs, expected) in cases.items():
            with self.subTest(name):
                result = gate(**inputs)
                self.assertEqual(result.exit_code, 0, result.stdout)
                actual = tuple(result.outputs.get(key) for key in OUTPUTS)
                self.assertEqual(actual, expected)

    def test_the_command_name_takes_the_targets_place_in_comments(self) -> None:
        proceed = ("true", HEAD, FINGERPRINT, "", "7")
        ignored = ("false", "", "", "", "")
        cases = {
            "the command name": ("al", "al", proceed),
            "the target name": ("al", "alpha", ignored),
            "another target's name": ("al", "beta", ignored),
            "part of the name": ("al", "a", ignored),
            "empty input": ("", "alpha", proceed),
        }
        for name, (command_name, word, expected) in cases.items():
            with self.subTest(name):
                comment = APPLY.replace("alpha", word)
                result = gate(COMMENT=comment, COMMAND_NAME=command_name)
                self.assertEqual(result.exit_code, 0, result.stdout)
                self.assertEqual(tuple(result.outputs.get(key) for key in OUTPUTS), expected)
                self.assertEqual(result.calls == [], expected == ignored)

    def test_gate_refuses_a_command_name_that_is_not_one_plain_word(self) -> None:
        for bad in ("a b", " al", 'al"', "al'", "al;id", "$(id)", "`id`", "*", "al\nbeta"):
            with self.subTest(command_name=bad):
                result = gate(COMMAND_NAME=bad)
                self.assertNotEqual(result.exit_code, 0)
                self.assertIn("::error::The command_name input", result.stdout)
                self.assertEqual(result.outputs, {})
                self.assertEqual(result.calls, [])

    def test_gate_puts_eyes_on_an_apply_for_its_target(self) -> None:
        cases = {
            "this target": ({}, True),
            "incomplete line": ({"COMMENT": "/apply alpha"}, True),
            "another target": ({"COMMENT": "/apply beta"}, False),
            "no comment": (event("push", FINGERPRINT=FINGERPRINT), False),
        }
        for name, (inputs, reacts) in cases.items():
            with self.subTest(name):
                self.assertEqual(REACTION in gate(**inputs).calls, reacts)

        # The stub answers no reaction path, so every reaction here fails.
        self.assertEqual(gate().outputs.get("proceed"), "true")

    def test_gate_fails_closed(self) -> None:
        strangers = {
            "another user": {"COMMENTER": str(STRANGER)},
            "no commenter": {"COMMENTER": ""},
            "no owner": {"OWNER": ""},
            "neither": {"COMMENTER": "", "OWNER": ""},
            "edited comment": {"ACTION": "edited"},
            "deleted comment": {"ACTION": "deleted"},
            "no action": {"ACTION": ""},
        }
        for name, inputs in strangers.items():
            with self.subTest(name):
                result = gate(**inputs)
                self.assertEqual(result.exit_code, 0, result.stdout)
                actual = tuple(result.outputs.get(key) for key in OUTPUTS)
                self.assertEqual(actual, ("false", "", "", "", ""))
                self.assertEqual(result.calls, [])

        failures = {
            "schedule": event("schedule", FINGERPRINT=FINGERPRINT),
            "manual run": event("workflow_dispatch", FINGERPRINT=FINGERPRINT),
            "no fingerprint input": event("push"),
            "short input": event("push", FINGERPRINT=FINGERPRINT[:-1]),
            "long input": event("push", FINGERPRINT=f"{FINGERPRINT}a"),
            "input with a second line": event("push", FINGERPRINT=f"{FINGERPRINT}\nx"),
            "no pull request": {"api": {PULL_PATH: None}},
            "no head commit": pull(head={"sha": None, "repo": {"id": 1}}),
        }
        for name, inputs in failures.items():
            with self.subTest(name):
                result = gate(**inputs)
                self.assertNotEqual(result.exit_code, 0, result.outputs)
                self.assertNotEqual(result.outputs.get("proceed"), "true")

    def test_gate_waits_for_mergeable_before_it_refuses(self) -> None:
        result = gate(**pull(mergeable=None))

        self.assertEqual(result.outputs.get("refusal"), "mergeable")
        self.assertEqual(result.calls.count(["api", PULL_PATH]), 5)

    def test_gate_refuses_an_old_commit_at_once(self) -> None:
        unknown = "f" * 40
        result = gate(COMMENT=APPLY.replace(HEAD, unknown))

        self.assertEqual(result.outputs.get("refusal"), "head")
        self.assertEqual(result.calls, [REACTION, ["api", PULL_PATH]])

    def test_gate_refuses_a_head_that_moves_while_it_waits(self) -> None:
        moved = pull_request(head={"sha": OLDER, "repo": {"id": 1}})
        answers = InTurn([pull_request(mergeable=None), moved])

        result = gate(api={PULL_PATH: answers})

        self.assertEqual(result.exit_code, 0, result.stdout)
        self.assertEqual(result.outputs.get("proceed"), "false")
        self.assertEqual(result.outputs.get("refusal"), "head")

    def test_gate_refuses_a_rerun_of_a_comment(self) -> None:
        bad_line = {"COMMENT": "/apply alpha"}
        cases = {
            "first run": ({}, ("true", "")),
            "second run": ({"GITHUB_RUN_ATTEMPT": "2"}, ("false", "rerun")),
            "no attempt": ({"GITHUB_RUN_ATTEMPT": ""}, ("false", "rerun")),
            "rerun of a bad line": (bad_line | {"GITHUB_RUN_ATTEMPT": "2"}, ("false", "rerun")),
            "second run of a push": (
                event("push", FINGERPRINT=FINGERPRINT, GITHUB_RUN_ATTEMPT="2"),
                ("true", ""),
            ),
        }
        for name, (changed, (proceed, refusal)) in cases.items():
            with self.subTest(name):
                outputs = gate(**changed).outputs
                self.assertEqual(outputs.get("proceed"), proceed)
                self.assertEqual(outputs.get("refusal"), refusal)

    def test_gate_reads_every_page_of_reviews(self) -> None:
        calls = gate().calls

        self.assertIn(["api", "--paginate", "--slurp", REVIEWS_PATH], calls)

    def test_gate_reads_the_values_github_sets(self) -> None:
        env = find_step(WORKFLOW, "gate", "gate")["env"]

        self.assertEqual(env["COMMENTER"], "${{ github.event.comment.user.id }}")
        self.assertEqual(env["COMMENT_ID"], "${{ github.event.comment.id }}")
        self.assertEqual(env["ACTION"], "${{ github.event.action }}")
        self.assertEqual(env["OWNER"], "${{ github.event.repository.owner.id }}")
        self.assertEqual(
            env["DEFAULT_BRANCH"], "${{ github.event.repository.default_branch }}"
        )
        self.assertEqual(env["FINGERPRINT"], "${{ inputs.fingerprint }}")
        self.assertEqual(env["COMMAND_NAME"], "${{ inputs.command_name }}")
        # A caller that sets nothing must keep working.
        declared = load_workflow(WORKFLOW)["on"]["workflow_call"]["inputs"]["command_name"]
        self.assertEqual(declared["default"], "")
        self.assertFalse(declared.get("required", False))


STUB_TOOL = """#!/bin/sh
echo "${0##*/} $*" >>"$TOOL_CALLS"
[ "$1" != plan ] || exit "$PLAN_EXIT"
"""


def apply(tool: str, planned: str, plan_exit: int = 0) -> tuple[StepResult, list[str]]:
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        for name in TOOLS:
            stub = directory / name
            stub.write_text(STUB_TOOL)
            stub.chmod(0o755)
        calls = directory / "tool-calls"
        calls.touch()
        env = {
            # No folder here holds a real tool, so a lost stub cannot apply anything.
            "PATH": f"{directory}{os.pathsep}/usr/bin{os.pathsep}/bin",
            "RUNNER_TEMP": temporary,
            "TOOL_CALLS": str(calls),
            "TOOL": tool,
            "PLAN_EXIT": str(plan_exit),
            "REVIEWED": FINGERPRINT,
            "PLANNED": planned,
        }
        result = run_step(WORKFLOW, "run", "apply", env, {}, directory)
        return result, calls.read_text().replace(temporary, "$RUNNER_TEMP").splitlines()


class RunTest(unittest.TestCase):
    def test_the_run_job_refuses_a_rerun_before_any_code(self) -> None:
        cases = {
            ("issue_comment", "1"): 0,
            ("issue_comment", "2"): 1,
            ("issue_comment", ""): 1,
            ("push", "2"): 0,
        }
        for (event_name, attempt), exit_code in cases.items():
            with self.subTest(event=event_name, attempt=attempt):
                env = {"GITHUB_EVENT_NAME": event_name, "GITHUB_RUN_ATTEMPT": attempt}
                result = run_step(WORKFLOW, "run", "attempt", env, {}, HERE)
                self.assertEqual(result.exit_code, exit_code)
                self.assertEqual("::error::This is a re-run" in result.stdout, exit_code == 1)

        first, checkout = load_workflow(WORKFLOW)["jobs"]["run"]["steps"][:2]
        # Any other key, such as `if` or `continue-on-error`, could switch the refusal off.
        self.assertEqual(sorted(first), ["id", "name", "run", "working-directory"])
        self.assertEqual(first["id"], "attempt")
        # The root does not exist before checkout.
        self.assertEqual(first["working-directory"], "${{ github.workspace }}")
        self.assertTrue(checkout["uses"].startswith("actions/checkout@"))
        self.assertNotIn("if", checkout)

    def test_apply_runs_only_the_reviewed_plan(self) -> None:
        reviewed = [
            "apply -input=false $RUNNER_TEMP/tfplan",
            "plan -input=false -detailed-exitcode",
        ]
        cases = {
            "reviewed plan": (FINGERPRINT, 0, 0, "applied", reviewed),
            "changed plan": ("0" * 16, 0, 0, "stale", []),
            "no fingerprint": ("", 0, 0, "stale", []),
            "changes left": (FINGERPRINT, 2, 2, None, reviewed),
        }
        for tool, (name, case) in product(TOOLS, cases.items()):
            planned, plan_exit, exit_code, outcome, ran = case
            with self.subTest(name, tool=tool):
                result, calls = apply(tool, planned, plan_exit)
                self.assertEqual(result.exit_code, exit_code, result.stdout)
                self.assertEqual(result.outputs.get("outcome"), outcome)
                self.assertEqual(calls, [f"{tool} {line}" for line in ran])


RUN_URL = f"https://github.example/{REPO}/actions/runs/99"
COMMENTS_PATH = f"repos/{REPO}/issues/7/comments"
NEW_FINGERPRINT = "0123456789abcdef"
APPLY_BLOCK = f"```\n/apply alpha {HEAD} {NEW_FINGERPRINT}\n```"
PLAN_TEXT = "  # terraform_data.single will be created"


def reply(**changed: str) -> str:
    """The body the report step posts for a successful apply with `changed` applied."""
    env = {
        "GITHUB_REPOSITORY": REPO,
        "GITHUB_SERVER_URL": "https://github.example",
        "GITHUB_RUN_ID": "99",
        "TARGET": "alpha",
        "COMMIT": HEAD,
        "PULL": "7",
        "REFUSAL": "",
        "RESULT": "success",
        "OUTCOME": "applied",
        "STARTED": "true",
        "FINGERPRINT": NEW_FINGERPRINT,
        "IMPORT": "0",
        "ADD": "2",
        "CHANGE": "1",
        "DESTROY": "0",
        "TEXT": PLAN_TEXT,
    }
    result = run_step(
        WORKFLOW, "report", "report", env | changed, {COMMENTS_PATH: {}}, HERE
    )
    if result.exit_code != 0 or len(result.calls) != 1:
        raise AssertionError(result)
    (body,) = (arg for arg in result.calls[0] if arg.startswith("body="))
    return body.removeprefix("body=")


class ReportTest(unittest.TestCase):
    def test_an_apply_gives_its_counts_and_asks_for_the_merge(self) -> None:
        self.assertEqual(
            reply(),
            "🟢 Applied: alpha @ 3f2a1c9\n"
            "2 added, 1 changed, 0 destroyed. A fresh plan shows no changes.\n"
            "Merge this pull request now.",
        )

        imports = reply(IMPORT="105", ADD="0", CHANGE="0")
        self.assertIn("\n105 imported, 0 added, 0 changed, 0 destroyed. A fresh plan", imports)

    def test_a_stale_plan_gives_the_new_plan_and_apply_line(self) -> None:
        imports = reply(OUTCOME="stale", IMPORT="105", ADD="0", CHANGE="0")
        self.assertIn("\n105 to import, 0 to add, 0 to change, 0 to destroy.\n", imports)

        body = reply(OUTCOME="stale")

        self.assertTrue(body.startswith("🟡 Apply stopped: alpha @ 3f2a1c9\n"), body)
        self.assertIn("Nothing applied: the plan changed since your review.", body)
        self.assertIn("\n2 to add, 1 to change, 0 to destroy.", body)
        self.assertIn(f"```diff\n{PLAN_TEXT}\n```", body)
        self.assertTrue(body.endswith(APPLY_BLOCK), body)

    def test_plan_text_is_coloured_as_a_diff(self) -> None:
        text = "  # a.b must be replaced\n-/+ resource {\n      ~ x = 1\n      + y\n      - z\n  -/+ resource {\n  a - b"
        coloured = "  # a.b must be replaced\n-/+ resource {\n!     ~ x = 1\n+       y\n-       z\n-/+   resource {\n  a - b"
        self.assertIn(f"```diff\n{coloured}\n```", reply(OUTCOME="stale", TEXT=text))

    def test_the_reply_names_the_target_by_its_command_name(self) -> None:
        body = reply(OUTCOME="stale", COMMAND_NAME="al")
        self.assertTrue(body.startswith("🟡 Apply stopped: alpha @ 3f2a1c9\n"), body)
        self.assertTrue(body.endswith(f"```\n/apply al {HEAD} {NEW_FINGERPRINT}\n```"), body)

    def test_run_job_outputs_are_not_trusted(self) -> None:
        hostile = "````\n```\n@everyone\n/apply alpha 0000000 0000000000000000"
        body = reply(OUTCOME="stale", TEXT=hostile)
        self.assertIn(f"`````diff\n{hostile}\n`````", body)
        self.assertTrue(body.endswith(APPLY_BLOCK), body)

        for fingerprint in ("", "9b1de07a", f"{NEW_FINGERPRINT}\n@everyone"):
            with self.subTest(fingerprint=fingerprint):
                body = reply(OUTCOME="stale", FINGERPRINT=fingerprint)
                self.assertNotIn("/apply", body)
                self.assertNotIn("@everyone", body)

        for outcome in ("applied", "stale"):
            for name in ("IMPORT", "ADD", "CHANGE", "DESTROY"):
                with self.subTest(outcome=outcome, count=name):
                    body = reply(**{"OUTCOME": outcome, name: "1 @everyone"})
                    self.assertNotIn("@everyone", body)
                    self.assertNotIn("destroy", body)

        self.assertIn("withheld", reply(OUTCOME="stale", TEXT=""))

    def test_a_run_that_did_not_finish_warns_of_changes(self) -> None:
        cases = {
            "failed": ({"RESULT": "failure", "OUTCOME": ""}, "🔴 Apply failed"),
            "failed after the apply": ({"RESULT": "failure"}, "🔴 Apply failed"),
            "no outcome": ({"OUTCOME": ""}, "🔴 Apply failed"),
            "unknown outcome": ({"OUTCOME": "@everyone"}, "🔴 Apply failed"),
            "cancelled": ({"RESULT": "cancelled", "OUTCOME": ""}, "🟡 Apply cancelled"),
        }
        check = f"Check [the run]({RUN_URL}), then `/plan`."
        # An empty `started` is what a lost runner leaves behind.
        warnings = {
            "false": f"The apply never started. {check}",
            "true": f"Changes may be partly applied. {check}",
            "": f"Changes may be partly applied. {check}",
            "@everyone": f"Changes may be partly applied. {check}",
        }
        for (name, (changed, title)), (started, warning) in product(cases.items(), warnings.items()):
            with self.subTest(name, started=started):
                body = reply(**changed, STARTED=started)
                self.assertEqual(body, f"{title}: alpha @ 3f2a1c9\n{warning}")

        for outcome in ("applied", "stale"):
            with self.subTest("finished", outcome=outcome):
                self.assertEqual(reply(OUTCOME=outcome, STARTED="false"), reply(OUTCOME=outcome))

    def test_a_refusal_says_why_and_what_to_do(self) -> None:
        sentences = {
            "rerun": "This is a re-run. Comment the command again.",
            "command": "Apply line incomplete or edited. Paste it unchanged from a `/plan` reply.",
            "same-repo": "Branch is in a fork. Push it to this repository.",
            "mergeable": "Not mergeable. If closed, reopen and retry. If conflicted, resolve and `/plan` again.",
            "undiverged": "Behind the default branch, or wrong base. Update it, then `/plan`.",
            "head": "A newer commit landed. Comment `/plan` again.",
            "approved": "Not approved. Approve `3f2a1c9`, then comment the apply line again.",
        }
        for rule, sentence in sentences.items():
            with self.subTest(rule):
                refused = reply(REFUSAL=rule, RESULT="skipped", OUTCOME="")
                self.assertEqual(refused, f"🔴 Apply refused: alpha @ 3f2a1c9\n{sentence}")

    def test_report_takes_commit_and_pull_request_from_the_gate(self) -> None:
        env = find_step(WORKFLOW, "report", "report")["env"]

        self.assertEqual(env["COMMIT"], "${{ needs.gate.outputs.commit }}")
        self.assertEqual(env["PULL"], "${{ needs.gate.outputs.pull }}")
        self.assertEqual(env["REFUSAL"], "${{ needs.gate.outputs.refusal }}")
        self.assertEqual(env["COMMAND_NAME"], "${{ inputs.command_name }}")
        self.assertEqual(env["IMPORT"], "${{ needs.run.outputs.import }}")
        outputs = load_workflow(WORKFLOW)["jobs"]["run"]["outputs"]
        self.assertEqual(outputs["import"], "${{ steps.text.outputs.import }}")
        self.assertEqual(env["STARTED"], "${{ needs.run.outputs.started }}")
        self.assertEqual(
            outputs["started"], "${{ github.run_attempt != 1 || steps.apply.outcome != 'skipped' }}"
        )


if __name__ == "__main__":
    unittest.main()
