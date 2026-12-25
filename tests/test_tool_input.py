import re
import unittest
from pathlib import Path

from workflow_steps import TOOLS, StepResult, load_workflow, run_step

WORKFLOWS = ("plan.yml", "apply.yml")
COMMIT = "0a1b2c3d4e5f60718293a4b5c6d7e8f901234567"


def gate(workflow: str, tool: str) -> StepResult:
    env = {
        "GITHUB_EVENT_NAME": "push",
        "GITHUB_SHA": COMMIT,
        "FINGERPRINT": "9b1de07a44c1f0aa",
        "TOOL": tool,
    }
    return run_step(workflow, "gate", "gate", env, {}, Path(__file__).parent)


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


if __name__ == "__main__":
    unittest.main()
