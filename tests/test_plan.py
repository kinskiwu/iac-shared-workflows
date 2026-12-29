import os
import shutil
import tempfile
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from itertools import product
from pathlib import Path

from workflow_steps import TOOLS, StepResult, find_step, load_workflow, run_on_plan, run_step

WORKFLOW = "plan.yml"
HERE = Path(__file__).parent
IMPORTED = (HERE / "fixture" / "imported" / "main.tf").read_text(encoding="utf-8")
REPO = "octo/iac"
OWNER = "1001"
HEAD = "3f2a1c9d0b6e4a8f7c215d9e3b0a6f4c8d2e1b7a"
MAIN = "0a1b2c3d4e5f60718293a4b5c6d7e8f901234567"
PULL_PATH = f"repos/{REPO}/pulls/7"
REACTION = ["api", f"repos/{REPO}/issues/comments/55/reactions", "-f", "content=eyes"]


def pull_request(head_repo_id: int | None) -> dict:
    head_repo = None if head_repo_id is None else {"id": head_repo_id}
    return {"head": {"sha": HEAD, "repo": head_repo}, "base": {"repo": {"id": 1}}}


def gate(
    event: str = "issue_comment",
    comment: str = "/plan",
    commenter: str = OWNER,
    owner: str = OWNER,
    head_repo_id: int | None = 1,
    attempt: str = "1",
    action: str | None = None,
    command_name: str = "",
    target: str = "alpha",
) -> StepResult:
    if action is None:
        action = "created" if event == "issue_comment" else ""
    env = {
        "ACTION": action,
        "GITHUB_EVENT_NAME": event,
        "GITHUB_REPOSITORY": REPO,
        "GITHUB_SHA": MAIN,
        "GITHUB_RUN_ATTEMPT": attempt,
        "TARGET": target,
        "COMMAND_NAME": command_name,
        "COMMENT": comment,
        "COMMENTER": commenter,
        "OWNER": owner,
        "PULL": "7" if event == "issue_comment" else "",
        "COMMENT_ID": "55" if event == "issue_comment" else "",
        "HEAD": HEAD if event == "pull_request" else "",
        "TOOL": "tofu",
    }
    responses = {PULL_PATH: pull_request(head_repo_id)}
    return run_step(WORKFLOW, "gate", "gate", env, responses, HERE)


@contextmanager
def root(main_tf: str | None = None) -> Iterator[Path]:
    """A throwaway copy of the alpha root, with its own runner temp folder."""
    with tempfile.TemporaryDirectory() as temporary:
        copy = shutil.copytree(
            HERE / "fixture" / "alpha",
            Path(temporary, "root"),
            ignore=shutil.ignore_patterns(".terraform", "*.tfstate*", "tfplan"),
        )
        if main_tf is not None:
            Path(copy, "main.tf").write_text(main_tf, encoding="utf-8")
        yield copy


def run_job(step: str, directory: Path, tool: str) -> StepResult:
    env = {"RUNNER_TEMP": str(directory.parent), "TOOL": tool}
    return run_step(WORKFLOW, "run", step, env, {}, directory)


def planned(step: str, main_tf: str | None = None, tool: str = "tofu") -> StepResult:
    with root(main_tf) as directory:
        plan = run_job("plan", directory, tool)
        if plan.exit_code != 0:
            raise AssertionError(plan.stdout)
        return run_job(step, directory, tool)


def plan_text(workflow: str, full: str) -> str:
    """The `text` output when the tool shows `full` as the plan."""
    with tempfile.TemporaryDirectory() as temporary:
        Path(temporary, "shown").write_text(full, encoding="utf-8")
        stub = Path(temporary, "terraform")
        stub.write_text('#!/bin/sh\ncase "$*" in *-json*) echo "{}" ;; *) cat "$RUNNER_TEMP/shown" ;; esac\n')
        stub.chmod(0o755)
        env = {
            "PATH": f"{temporary}{os.pathsep}{os.environ['PATH']}",
            "RUNNER_TEMP": temporary,
            "TOOL": "terraform",
        }
        return run_step(workflow, "run", "text", env, {}, Path(temporary)).outputs["text"]


def drift(event: str, outcome: str) -> StepResult:
    env = {"GITHUB_EVENT_NAME": event, "OUTCOME": outcome, "TARGET": "alpha"}
    return run_step(WORKFLOW, "run", "drift", env, {}, HERE)


RUN_URL = f"https://github.example/{REPO}/actions/runs/99"
COMMENTS_PATH = f"repos/{REPO}/issues/7/comments"
FINGERPRINT = "9b1de07a44c1f0aa"
APPLY_BLOCK = f"```\n/apply alpha {HEAD} {FINGERPRINT}\n```"
PLAN_TEXT = "  # terraform_data.single will be created"


def reply(**changed: str) -> str:
    """The body the report step posts for a successful plan with `changed` applied."""
    env = {
        "GITHUB_REPOSITORY": REPO,
        "GITHUB_SERVER_URL": "https://github.example",
        "GITHUB_RUN_ID": "99",
        "TARGET": "alpha",
        "COMMIT": HEAD,
        "PULL": "7",
        "REFUSAL": "",
        "RESULT": "success",
        "OUTCOME": "changes",
        "FINGERPRINT": FINGERPRINT,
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


class GateTest(unittest.TestCase):
    def test_gate_decides_who_may_plan_what(self) -> None:
        # An empty `pull` keeps an ignored comment out of the owner's concurrency group.
        proceed = ("true", HEAD, "", "7")
        ignored = ("false", "", "", "")
        cases = {
            "owner plans every target": ({}, proceed),
            "owner names this target": ({"comment": "/plan alpha"}, proceed),
            "trailing spaces": ({"comment": "  /plan alpha   "}, proceed),
            "windows line endings": ({"comment": "/plan alpha\r\nthanks\r\n"}, proceed),
            "more lines": ({"comment": "/plan\nbeta"}, proceed),
            "another target": ({"comment": "/plan beta"}, ignored),
            "another word": ({"comment": "/planet"}, ignored),
            "command on a later line": ({"comment": "hi\n/plan"}, ignored),
            "empty comment": ({"comment": ""}, ignored),
            "another target, extra word": ({"comment": "/plan beta x"}, ignored),
            # An unquoted right side of `==` would match any word here.
            "a target that reads as a pattern": ({"target": "*", "comment": "/plan beta"}, ignored),
            "extra word": (
                {"comment": "/plan alpha extra"},
                ("false", HEAD, "command", "7"),
            ),
            "fork": ({"head_repo_id": 2}, ("false", HEAD, "same-repo", "7")),
            "deleted fork": ({"head_repo_id": None}, ("false", HEAD, "same-repo", "7")),
            "schedule": ({"event": "schedule"}, ("true", MAIN, "", "")),
            "push": ({"event": "push"}, ("true", MAIN, "", "")),
            "pull request": ({"event": "pull_request"}, ("true", HEAD, "", "")),
        }
        for name, (inputs, expected) in cases.items():
            with self.subTest(name):
                result = gate(**inputs)
                self.assertEqual(result.exit_code, 0, result.stdout)
                keys = ("proceed", "commit", "refusal", "pull")
                actual = tuple(result.outputs.get(key) for key in keys)
                self.assertEqual(actual, expected)

    def test_the_command_name_takes_the_targets_place_in_comments(self) -> None:
        proceed = ("true", HEAD, "", "7")
        ignored = ("false", "", "", "")
        cases = {
            "every target": ("al", "/plan", proceed),
            "the command name": ("al", "/plan al", proceed),
            "the target name": ("al", "/plan alpha", ignored),
            "another target's name": ("al", "/plan beta", ignored),
            "part of the name": ("al", "/plan a", ignored),
            "empty input": ("", "/plan alpha", proceed),
        }
        for name, (command_name, comment, expected) in cases.items():
            with self.subTest(name):
                result = gate(comment=comment, command_name=command_name)
                self.assertEqual(result.exit_code, 0, result.stdout)
                keys = ("proceed", "commit", "refusal", "pull")
                self.assertEqual(tuple(result.outputs.get(key) for key in keys), expected)
                self.assertEqual(result.calls == [], expected == ignored)

    def test_gate_refuses_a_command_name_that_is_not_one_plain_word(self) -> None:
        for bad in ("a b", " al", 'al"', "al'", "al;id", "$(id)", "`id`", "*", "al\nbeta"):
            with self.subTest(command_name=bad):
                result = gate(command_name=bad)
                self.assertNotEqual(result.exit_code, 0)
                self.assertIn("::error::The command_name input", result.stdout)
                self.assertEqual(result.outputs, {})
                self.assertEqual(result.calls, [])

    def test_gate_puts_eyes_on_a_command_for_its_target(self) -> None:
        cases = {
            "every target": ({}, True),
            "this target": ({"comment": "/plan alpha"}, True),
            "refused": ({"comment": "/plan alpha extra"}, True),
            "another target": ({"comment": "/plan beta"}, False),
            "no comment": ({"event": "push"}, False),
        }
        for name, (inputs, reacts) in cases.items():
            with self.subTest(name):
                self.assertEqual(REACTION in gate(**inputs).calls, reacts)

        # The stub answers no reaction path, so every reaction here fails.
        self.assertEqual(gate().outputs.get("proceed"), "true")

    def test_gate_fails_closed(self) -> None:
        strangers = {
            "another user": {"commenter": "2002"},
            "no commenter": {"commenter": ""},
            "no owner": {"owner": ""},
            "neither": {"commenter": "", "owner": ""},
            "edited comment": {"action": "edited"},
            "deleted comment": {"action": "deleted"},
            "no action": {"action": ""},
        }
        for name, inputs in strangers.items():
            with self.subTest(name):
                result = gate(**inputs)
                self.assertEqual(result.exit_code, 0, result.stdout)
                self.assertEqual(result.outputs.get("proceed"), "false")
                self.assertEqual(result.outputs.get("refusal"), "")
                self.assertEqual(result.outputs.get("pull"), "")
                self.assertEqual(result.calls, [])

        other = gate(event="workflow_dispatch")
        self.assertNotEqual(other.exit_code, 0)
        self.assertNotEqual(other.outputs.get("proceed"), "true")

    def test_gate_compares_the_numeric_ids_from_the_event(self) -> None:
        env = find_step(WORKFLOW, "gate", "gate")["env"]

        self.assertEqual(env["COMMENTER"], "${{ github.event.comment.user.id }}")
        self.assertEqual(env["COMMENT_ID"], "${{ github.event.comment.id }}")
        self.assertEqual(env["ACTION"], "${{ github.event.action }}")
        self.assertEqual(env["OWNER"], "${{ github.event.repository.owner.id }}")
        self.assertEqual(env["COMMAND_NAME"], "${{ inputs.command_name }}")
        # A caller that sets nothing must keep working.
        declared = load_workflow(WORKFLOW)["on"]["workflow_call"]["inputs"]["command_name"]
        self.assertEqual(declared["default"], "")
        self.assertFalse(declared.get("required", False))

    def test_gate_refuses_a_rerun_of_a_comment(self) -> None:
        cases = {
            "first run": ({}, ("true", "")),
            "second run": ({"attempt": "2"}, ("false", "rerun")),
            "no attempt": ({"attempt": ""}, ("false", "rerun")),
            "rerun of a bad line": ({"attempt": "2", "comment": "/plan alpha now"}, ("false", "rerun")),
            "second run of a push": ({"attempt": "2", "event": "push"}, ("true", "")),
        }
        for name, (changed, (proceed, refusal)) in cases.items():
            with self.subTest(name):
                outputs = gate(**changed).outputs
                self.assertEqual(outputs.get("proceed"), proceed)
                self.assertEqual(outputs.get("refusal"), refusal)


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

    def test_plan_sets_the_outcome_and_keeps_failures(self) -> None:
        broken = 'resource "terraform_data" "bad" {\n  input = file("missing")\n}\n'
        cases = {
            "changes": (None, 0, "changes"),
            "nothing to change": ("", 0, "clean"),
            "plan error": (broken, 1, None),
        }
        for tool, (name, case) in product(TOOLS, cases.items()):
            main_tf, exit_code, outcome = case
            with self.subTest(name, tool=tool), root(main_tf) as directory:
                result = run_job("plan", directory, tool)
                self.assertEqual(result.exit_code, exit_code, result.stdout)
                self.assertEqual(result.outputs.get("outcome"), outcome)

    def test_fingerprint_names_the_changes(self) -> None:
        alpha = (HERE / "fixture" / "alpha" / "main.tf").read_text()
        changed = alpha.replace('"alpha"', '"gamma"')

        for tool in TOOLS:
            with self.subTest(tool):
                first, second, third = (
                    planned("fingerprint", main_tf, tool).outputs["fingerprint"]
                    for main_tf in (None, None, changed)
                )

                self.assertRegex(first, r"\A[0-9a-f]{16}\Z")
                self.assertEqual(first, second)
                self.assertNotEqual(first, third)

    def test_text_counts_the_changes(self) -> None:
        for tool, product_name in TOOLS.items():
            with self.subTest(tool):
                result = planned("text", tool=tool)

                keys = ("import", "add", "change", "destroy")
                self.assertEqual([result.outputs[key] for key in keys], ["0", "3", "0", "0"])
                self.assertIn('resource "terraform_data" "single"', result.outputs["text"])
                self.assertIn(f"{product_name} will perform", result.outputs["text"])
                self.assertEqual(planned("text", IMPORTED, tool).outputs["import"], "1")

        # A delete needs state, so a stub prints the plan.
        actions = (["create"], ["update"], ["delete"], ["delete", "create"])
        changes = [{"change": {"actions": action}} for action in actions]
        changes.append({"change": {"actions": ["no-op"], "importing": {"id": "a"}}})
        for workflow in (WORKFLOW, "apply.yml"):
            with self.subTest(workflow):
                outputs = run_on_plan(workflow, "text", {"resource_changes": changes}).outputs
                self.assertEqual([outputs[key] for key in keys], ["1", "2", "1", "2"])

    def test_a_cut_text_keeps_whole_lines_only(self) -> None:
        note = "The plan text is cut here. The run log holds the full plan."
        token = "made-up-token-of-forty-characters-000000"
        filler = "a" * 59_979
        line = "€" * 100
        cases = {
            "short": ("one\ntwo", "one\ntwo"),
            # Byte 60,000 falls in the middle of the token.
            "token across the cut": (f"{filler}\n{token}\n", f"{filler}\n{note}"),
            "one long line": (f"{filler}a{token}\n", note),
            "a character across the cut": (f"{line}\n" * 300, f"{line}\n" * 199 + note),
        }
        for workflow, (name, (full, text)) in product((WORKFLOW, "apply.yml"), cases.items()):
            with self.subTest(name, workflow=workflow):
                self.assertEqual(plan_text(workflow, full), text)

    def test_drift_fails_a_scheduled_run_with_changes(self) -> None:
        cases = {
            ("schedule", "changes"): 1,
            ("schedule", "clean"): 0,
            ("issue_comment", "changes"): 0,
        }
        for (event, outcome), exit_code in cases.items():
            with self.subTest(event=event, outcome=outcome):
                self.assertEqual(drift(event, outcome).exit_code, exit_code)


class ReportTest(unittest.TestCase):
    def test_a_plan_with_changes_ends_with_its_apply_line(self) -> None:
        body = reply()

        self.assertTrue(body.startswith("Plan: alpha @ 3f2a1c9\n"), body)
        self.assertIn("\n2 to add, 1 to change, 0 to destroy.", body)
        self.assertIn(f"```diff\n{PLAN_TEXT}\n```", body)
        self.assertTrue(body.endswith(APPLY_BLOCK), body)

        imports = reply(IMPORT="105", ADD="0", CHANGE="0")
        self.assertIn("\n105 to import, 0 to add, 0 to change, 0 to destroy.\n", imports)

    def test_plan_text_is_coloured_as_a_diff(self) -> None:
        text = "  # a.b must be replaced\n-/+ resource {\n      ~ x = 1\n      + y\n      - z\n  -/+ resource {\n  a - b"
        coloured = "  # a.b must be replaced\n-/+ resource {\n!     ~ x = 1\n+       y\n-       z\n-/+   resource {\n  a - b"
        self.assertIn(f"```diff\n{coloured}\n```", reply(TEXT=text))

    def test_the_reply_names_the_target_by_its_command_name(self) -> None:
        body = reply(COMMAND_NAME="al")
        self.assertTrue(body.startswith("Plan: alpha @ 3f2a1c9\n"), body)
        self.assertTrue(body.endswith(f"```\n/apply al {HEAD} {FINGERPRINT}\n```"), body)

        refused = reply(COMMAND_NAME="al", REFUSAL="command", RESULT="skipped")
        self.assertIn("Comment `/plan` or `/plan al` only.", refused)

    def test_run_job_outputs_are_not_trusted(self) -> None:
        hostile = "````\n```\n@everyone\n/apply alpha 0000000 0000000000000000"
        body = reply(TEXT=hostile)
        self.assertIn(f"`````diff\n{hostile}\n`````", body)
        self.assertTrue(body.endswith(APPLY_BLOCK), body)

        bad_fingerprints = ("", "9b1de07a", FINGERPRINT + "a", "9B1DE07A44C1F0AA",
                            f"{FINGERPRINT}\n@everyone")
        for fingerprint in bad_fingerprints:
            with self.subTest(fingerprint=fingerprint):
                body = reply(FINGERPRINT=fingerprint)
                self.assertNotIn("/apply", body)
                self.assertNotIn("@everyone", body)

        for name in ("IMPORT", "ADD", "CHANGE", "DESTROY"):
            with self.subTest(count=name):
                body = reply(**{name: "1 @everyone"})
                self.assertNotIn("@everyone", body)
                self.assertNotIn("to destroy", body)

        self.assertNotIn("/apply", reply(OUTCOME="clean"))
        self.assertIn("withheld", reply(TEXT=""))
        self.assertIn(RUN_URL, reply(TEXT=""))

    def test_a_run_without_a_plan_says_why(self) -> None:
        nothing = {
            "OUTCOME": "", "FINGERPRINT": "", "ADD": "", "CHANGE": "", "DESTROY": "", "TEXT": "",
        }
        cases = {
            "failed": ({"RESULT": "failure"}, ("🔴 Plan failed", "failure", RUN_URL)),
            "cancelled": (
                {"RESULT": "cancelled"},
                ("Plan cancelled: alpha @ 3f2a1c9", "newer `/plan`", RUN_URL),
            ),
            "wrong words": (
                {"RESULT": "skipped", "REFUSAL": "command"},
                ("🔴 Plan refused: alpha @ 3f2a1c9", "Extra words after the target.", "`/plan alpha`"),
            ),
            "rerun": (
                {"RESULT": "skipped", "REFUSAL": "rerun"},
                ("🔴 Plan refused: alpha @ 3f2a1c9\nThis is a re-run. Comment the command again.",),
            ),
            "fork": (
                {"RESULT": "skipped", "REFUSAL": "same-repo"},
                ("🔴 Plan refused: alpha @ 3f2a1c9", "Branch is in a fork. Push it to this repository."),
            ),
        }
        for name, (changed, expected) in cases.items():
            with self.subTest(name):
                body = reply(**(nothing | changed))
                for part in expected:
                    self.assertIn(part, body)
                self.assertNotIn("/apply", body)

    def test_report_takes_commit_and_pull_request_from_the_gate(self) -> None:
        env = find_step(WORKFLOW, "report", "report")["env"]

        self.assertEqual(env["COMMIT"], "${{ needs.gate.outputs.commit }}")
        self.assertEqual(env["PULL"], "${{ needs.gate.outputs.pull }}")
        self.assertEqual(env["COMMAND_NAME"], "${{ inputs.command_name }}")
        self.assertEqual(env["IMPORT"], "${{ needs.run.outputs.import }}")
        outputs = load_workflow(WORKFLOW)["jobs"]["run"]["outputs"]
        self.assertEqual(outputs["import"], "${{ steps.text.outputs.import }}")


if __name__ == "__main__":
    unittest.main()
