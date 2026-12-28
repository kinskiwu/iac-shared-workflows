import re
import unittest
from pathlib import Path

from workflow_steps import load_workflow

DESIGN = Path(__file__).parent.parent / "docs" / "design.md"


def run_steps(workflow: str) -> list[tuple[str, dict]]:
    """The run job's steps, each named by its id or by the action it uses."""
    steps = load_workflow(workflow)["jobs"]["run"]["steps"]
    return [(step.get("id") or step["uses"].split("@")[0], step) for step in steps]


class SharedStepsTest(unittest.TestCase):
    def test_the_run_jobs_hold_the_same_steps(self) -> None:
        *plan, (plan_only, _) = run_steps("plan.yml")
        *apply, (apply_only, _) = run_steps("apply.yml")

        self.assertEqual((plan_only, apply_only), ("drift", "apply"))
        self.assertEqual([name for name, _ in plan], [name for name, _ in apply])
        for (name, first), (_, second) in zip(plan, apply):
            with self.subTest(name):
                # Only an apply takes the state lock, and only plan.yml's plan step sets an outcome.
                if name == "plan":
                    scripts = first.pop("run"), second.pop("run")
                    init, also_init = (re.findall(r".* init .*", script) for script in scripts)
                    self.assertEqual(len(init), 1)
                    self.assertEqual(init, also_init)
                self.assertEqual(first, second)

    # modules/gcp-trust grants each identity by these environment names.
    def test_the_run_jobs_name_their_environment_and_record_only_real_runs(self) -> None:
        names = {"plan.yml": "${{ inputs.target }}-plan", "apply.yml": "${{ inputs.target }}"}
        for workflow, name in names.items():
            with self.subTest(workflow):
                self.assertEqual(
                    load_workflow(workflow)["jobs"]["run"]["environment"],
                    {
                        "name": name,
                        "deployment": "${{ github.event_name == 'issue_comment' || github.event_name == 'schedule' }}",
                    },
                )

    def test_the_design_shows_the_fingerprint_filter(self) -> None:
        documented = re.search(r"jq -cS '([^']+)'", DESIGN.read_text(encoding="utf-8")).group(1)

        script = dict(run_steps("plan.yml"))["fingerprint"]["run"]
        built = re.search(r"jq -cS '([^']+)'", script).group(1)

        self.assertEqual(documented.split(), built.split())


if __name__ == "__main__":
    unittest.main()
