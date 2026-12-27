import shutil
import subprocess
import tempfile
import unittest
from itertools import product
from pathlib import Path

from workflow_steps import TOOLS

FIXTURE = Path(__file__).parent / "fixture"
ROOTS = ("alpha", "beta", "imported")
CHANGES_PENDING = 2


def run(tool: str, directory: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        (tool, f"-chdir={directory}", *args), capture_output=True, text=True
    )


class FixtureTest(unittest.TestCase):
    def test_each_root_plans_changes(self) -> None:
        for root, tool in product(ROOTS, TOOLS):
            with self.subTest(root=root, tool=tool), tempfile.TemporaryDirectory() as temporary:
                # Local .terraform and state files would hide a pending change.
                copy = shutil.copytree(
                    FIXTURE / root,
                    Path(temporary, root),
                    ignore=shutil.ignore_patterns(".terraform", "*.tfstate*", "tfplan"),
                )

                init = run(tool, copy, "init", "-input=false", "-lockfile=readonly")
                self.assertEqual(init.returncode, 0, init.stderr)

                plan = run(tool, copy, "plan", "-input=false", "-detailed-exitcode")
                self.assertEqual(plan.returncode, CHANGES_PENDING, plan.stderr)

    # The self-test's Terraform jobs prove their tool only while OpenTofu cannot run their root.
    def test_only_terraform_can_run_the_terraform_root(self) -> None:
        for tool in TOOLS:
            with self.subTest(tool), tempfile.TemporaryDirectory() as temporary:
                copy = shutil.copytree(
                    FIXTURE / "terraform-only",
                    Path(temporary, "root"),
                    ignore=shutil.ignore_patterns(".terraform", "*.tfstate*", "tfplan"),
                )

                init = run(tool, copy, "init", "-input=false", "-lockfile=readonly")
                self.assertEqual(init.returncode, 0, init.stderr)

                plan = run(tool, copy, "plan", "-input=false", "-detailed-exitcode")
                expected = CHANGES_PENDING if tool == "terraform" else 1
                self.assertEqual(plan.returncode, expected, plan.stderr)


if __name__ == "__main__":
    unittest.main()
