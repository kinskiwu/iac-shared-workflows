import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from workflow_steps import TOOLS

MODULE = Path(__file__).parent.parent / "modules" / "gcp-trust"


class GcpTrustTest(unittest.TestCase):
    def test_the_module_tests_pass(self) -> None:
        for tool in TOOLS:
            with self.subTest(tool=tool), tempfile.TemporaryDirectory() as temporary:
                # A local lock file would pin the provider that another tool or run chose.
                copy = shutil.copytree(
                    MODULE,
                    Path(temporary, MODULE.name),
                    ignore=shutil.ignore_patterns(".terraform", ".terraform.lock.hcl"),
                )

                for command in (("init", "-input=false"), ("test", "-no-color")):
                    result = subprocess.run(
                        (tool, f"-chdir={copy}", *command), capture_output=True, text=True
                    )
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

                # A module with no tests also exits 0.
                self.assertRegex(result.stdout, r"[1-9]\d* passed, 0 failed")


if __name__ == "__main__":
    unittest.main()
