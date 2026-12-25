import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

FIXTURE = Path(__file__).parent / "fixture"
ROOTS = ("alpha", "beta")
CHANGES_PENDING = 2


def tofu(directory: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ("tofu", f"-chdir={directory}", *args), capture_output=True, text=True
    )


class FixtureTest(unittest.TestCase):
    def test_each_root_plans_changes(self) -> None:
        for root in ROOTS:
            with self.subTest(root=root), tempfile.TemporaryDirectory() as temporary:
                # Local .terraform and state files would hide a pending change.
                copy = shutil.copytree(
                    FIXTURE / root,
                    Path(temporary, root),
                    ignore=shutil.ignore_patterns(".terraform", "*.tfstate*", "tfplan"),
                )

                init = tofu(copy, "init", "-input=false", "-lockfile=readonly")
                self.assertEqual(init.returncode, 0, init.stderr)

                plan = tofu(copy, "plan", "-input=false", "-detailed-exitcode")
                self.assertEqual(plan.returncode, CHANGES_PENDING, plan.stderr)


if __name__ == "__main__":
    unittest.main()
