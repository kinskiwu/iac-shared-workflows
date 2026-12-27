import re
import unittest
from pathlib import Path

from workflow_steps import load_workflow

DESIGN = Path(__file__).parent.parent / "docs" / "design.md"


def run_steps(workflow: str) -> dict[str, dict]:
    """The run job's steps, named by id or by the action they use."""
    steps = load_workflow(workflow)["jobs"]["run"]["steps"]
    return {step.get("id") or step["uses"].split("@")[0]: step for step in steps}


class SharedStepsTest(unittest.TestCase):
    def test_the_run_jobs_hold_the_same_steps(self) -> None:
        plan, apply = run_steps("plan.yml"), run_steps("apply.yml")
        *shared, plan_only = plan
        *also_shared, apply_only = apply

        self.assertEqual((plan_only, apply_only), ("drift", "apply"))
        self.assertEqual(shared, also_shared)
        for name in shared:
            with self.subTest(name):
                first, second = dict(plan[name]), dict(apply[name])
                # Only an apply takes the state lock, and only a plan reports an outcome.
                if name == "plan":
                    self.assertNotEqual(first.pop("run"), second.pop("run"))
                self.assertEqual(first, second)

    def test_the_design_shows_the_fingerprint_filter(self) -> None:
        documented = re.search(r"jq -cS '([^']+)'", DESIGN.read_text(encoding="utf-8")).group(1)

        script = run_steps("plan.yml")["fingerprint"]["run"]

        self.assertIn(" ".join(documented.split()), " ".join(script.split()))


if __name__ == "__main__":
    unittest.main()
