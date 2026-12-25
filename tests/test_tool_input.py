import json
import os
import re
import tempfile
import unittest
from pathlib import Path

from workflow_steps import TOOLS, StepResult, load_workflow, run_step

WORKFLOWS = ("plan.yml", "apply.yml")
COMMIT = "0a1b2c3d4e5f60718293a4b5c6d7e8f901234567"
# What the v0.1.0 filter gives, so a plan without actions keeps its fingerprint.
WITHOUT_ACTIONS = "14269ec17ba2759c"


def gate(workflow: str, tool: str) -> StepResult:
    env = {
        "GITHUB_EVENT_NAME": "push",
        "GITHUB_SHA": COMMIT,
        "FINGERPRINT": "9b1de07a44c1f0aa",
        "TOOL": tool,
    }
    return run_step(workflow, "gate", "gate", env, {}, Path(__file__).parent)


def fingerprint(workflow: str, action_arguments: list[str]) -> str:
    """The fingerprint of a plan with one change and one action per argument."""
    plan = {
        "resource_changes": [
            {"address": "terraform_data.a", "change": {"actions": ["create"], "after": {"input": "a"}}}
        ]
    }
    if action_arguments:
        plan["action_invocations"] = [
            {"address": "action.local_command.a", "config_values": {"arguments": [argument]}}
            for argument in action_arguments
        ]

    with tempfile.TemporaryDirectory() as temporary:
        # A provider with actions needs a registry, so a stub prints the plan.
        stub = Path(temporary, "terraform")
        stub.write_text(f"#!/bin/sh\ncat <<'PLAN'\n{json.dumps(plan)}\nPLAN\n")
        stub.chmod(0o755)
        env = {
            "PATH": f"{temporary}{os.pathsep}{os.environ['PATH']}",
            "RUNNER_TEMP": temporary,
            "TOOL": "terraform",
        }
        result = run_step(workflow, "run", "fingerprint", env, {}, Path(temporary))
        return result.outputs["fingerprint"]


class ToolInputTest(unittest.TestCase):
    def test_gate_lets_only_known_tools_reach_the_run_job(self) -> None:
        unknown = ("", "terragrunt", "Terraform", "tofu ", "tofu\nterraform", "sh -c id #")
        for workflow in WORKFLOWS:
            for tool in TOOLS:
                with self.subTest(workflow=workflow, tool=tool):
                    self.assertEqual(gate(workflow, tool).outputs.get("proceed"), "true")

            for tool in unknown:
                with self.subTest(workflow=workflow, tool=tool):
                    result = gate(workflow, tool)
                    self.assertEqual(result.exit_code, 1)
                    self.assertEqual(result.outputs, {})
                    self.assertIn("::error::The tool input must be tofu or terraform", result.stdout)

    def test_a_caller_that_sets_nothing_gets_tofu(self) -> None:
        for workflow in WORKFLOWS:
            with self.subTest(workflow):
                tool = load_workflow(workflow)["on"]["workflow_call"]["inputs"]["tool"]
                self.assertEqual(tool["default"], "tofu")
                self.assertFalse(tool.get("required", False))

    def test_every_step_takes_its_tool_from_the_input(self) -> None:
        for workflow in WORKFLOWS:
            jobs = load_workflow(workflow)["jobs"]
            for step in jobs["gate"]["steps"] + jobs["run"]["steps"]:
                script = step.get("run", "")
                with self.subTest(workflow=workflow, step=step.get("id")):
                    if step.get("id") != "gate":
                        self.assertNotRegex(script, r"\b(tofu|terraform)\b")
                    if re.search(r"\$TOOL\b", script):
                        self.assertEqual(step["env"]["TOOL"], "${{ inputs.tool }}")

    def test_fingerprint_covers_terraform_actions(self) -> None:
        for workflow in WORKFLOWS:
            with self.subTest(workflow):
                reviewed = fingerprint(workflow, ["reviewed"])

                self.assertNotEqual(reviewed, fingerprint(workflow, ["changed"]))
                self.assertNotEqual(reviewed, fingerprint(workflow, ["reviewed", "added"]))
                self.assertEqual(fingerprint(workflow, []), WITHOUT_ACTIONS)

        # Terraform lists one entry per trigger, in the order it planned them.
        either_order = {
            fingerprint(workflow, arguments)
            for workflow in WORKFLOWS
            for arguments in (["left", "right"], ["right", "left"])
        }
        self.assertEqual(len(either_order), 1)


if __name__ == "__main__":
    unittest.main()
