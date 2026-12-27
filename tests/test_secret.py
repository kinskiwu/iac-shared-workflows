import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from workflow_steps import StepResult, load_workflow, parse_outputs, run_step

WORKFLOWS = ("plan.yml", "apply.yml")
SECRET = "projects/made-up/secrets/vendor/versions/latest"
VALUE = "made-up-value"
MASK = "::add-mask::"
STUB_GCLOUD = """#!/bin/sh
[ "$*" = "secrets versions access $SECRET" ] || exit 64
printf '%s' "$PAYLOAD"
exit "$GCLOUD_EXIT"
"""


STUB_JQ = """#!/bin/sh
case "$*" in *"$JQ_FAILS"*) exit 5 ;; esac
exec "$REAL_JQ" "$@"
"""


def load_secret(
    workflow: str, payload: str, gcloud_exit: int = 0, jq_fails: str = ""
) -> StepResult:
    """Run the secret step with a stub `gcloud`. GITHUB_ENV is stdout, so the order shows.

    A `jq` call whose arguments hold `jq_fails` fails.
    """
    with tempfile.TemporaryDirectory() as temporary:
        stubs = {"gcloud": STUB_GCLOUD} | ({"jq": STUB_JQ} if jq_fails else {})
        for name, script in stubs.items():
            stub = Path(temporary, name)
            stub.write_text(script)
            stub.chmod(0o755)
        env = {
            "JQ_FAILS": jq_fails,
            "REAL_JQ": shutil.which("jq"),
            "PATH": f"{temporary}{os.pathsep}{os.environ['PATH']}",
            "SECRET": SECRET,
            "GITHUB_ENV": "/dev/stdout",
            "PAYLOAD": payload,
            "GCLOUD_EXIT": str(gcloud_exit),
        }
        return run_step(workflow, "run", "secret", env, {}, Path(temporary))


class SecretTest(unittest.TestCase):
    def test_values_are_masked_then_exported(self) -> None:
        values = {
            "GITHUB_APP_ID": "12345",
            # A backslash and an `n`, which the provider turns into a new line.
            "GITHUB_APP_PEM_FILE": "-----BEGIN KEY-----\\nMIIEmadeUpLine\\n-----END KEY-----\\n",
            "MULTI_LINE": "first made-up line\nsecond made-up line\n",
            "CRLF": "crlf made-up line\r\nab",
            "ENVIRONMENT": "made%0Aup%",
            "MY_PATH": "abcdefgh\\nabcdefg",
            # `jsonencode` writes `&`, `<` and `>` as `\u0026`, `\u003c` and `\u003e`.
            "MARKUP": "made&up<value>",
            "MARKUP_LINES": "a&b-made-up-line\\nplain-made-up",
            # Ends a heredoc that has a fixed delimiter.
            "DELIMITER": "made-up\nEOF\nBASH_ENV=made-up",
        }
        masks = {
            "12345",
            "-----BEGIN KEY-----\\nMIIEmadeUpLine\\n-----END KEY-----\\n",
            "-----BEGIN KEY-----",
            "MIIEmadeUpLine",
            "-----END KEY-----",
            "first made-up line%0Asecond made-up line%0A",
            "first made-up line",
            "second made-up line",
            "crlf made-up line%0D%0Aab",
            "crlf made-up line",
            "made%250Aup%25",
            "abcdefgh\\nabcdefg",
            "abcdefgh",
            "made&up<value>",
            "made\\u0026up\\u003cvalue\\u003e",
            "a&b-made-up-line\\nplain-made-up",
            "a\\u0026b-made-up-line\\nplain-made-up",
            "a&b-made-up-line",
            "a\\u0026b-made-up-line",
            "plain-made-up",
            "made-up%0AEOF%0ABASH_ENV=made-up",
            "BASH_ENV=made-up",
        }
        for workflow in WORKFLOWS:
            with self.subTest(workflow):
                result = load_secret(workflow, json.dumps(values))

                self.assertEqual(result.exit_code, 0, result.stdout + result.stderr)
                lines = result.stdout.splitlines()
                first_export = next(i for i, line in enumerate(lines) if not line.startswith(MASK))
                self.assertEqual({line.removeprefix(MASK) for line in lines[:first_export]}, masks)
                exports = "\n".join(lines[first_export:])
                self.assertNotIn(MASK, exports)
                # This harness reads `\r\n` as `\n`.
                self.assertEqual(
                    parse_outputs(exports), values | {"CRLF": "crlf made-up line\nab"}
                )

    def test_a_bad_payload_exports_nothing(self) -> None:
        refused = (
            "PATH", "HOME", "BASH_ENV", "ENV", "NODE_OPTIONS", "LD_PRELOAD", "RUNNER_TEMP",
            "ACTIONS_RUNTIME_TOKEN", "GOOGLE_APPLICATION_CREDENTIALS", "CLOUDSDK_CONFIG",
            "", "1A", "A-B", "A=B", "A<<B", "A\n", "A\nPATH",
        )
        payloads = {
            "not JSON": f'{{"A": "{VALUE}"',
            "two objects": f'{{"A": "{VALUE}"}} {{"B": "{VALUE}"}}',
            "nothing": "",
            "a list": json.dumps([VALUE]),
            "a string": json.dumps(VALUE),
            "an empty object": "{}",
            "a number value": json.dumps({"A": VALUE, "B": 1234567}),
            "an object value": json.dumps({"A": {"B": VALUE}}),
            "an empty value": json.dumps({"A": VALUE, "B": ""}),
            "a NUL in a value": json.dumps({"A": f"{VALUE}\0"}),
        }
        shape = "must hold one JSON object of non-empty strings"
        cases = {name: (payload, 0, "", shape) for name, payload in payloads.items()}
        cases |= {
            f"the name {name!r}": (
                json.dumps({"A": VALUE, name: VALUE}), 0, "", "holds a name that is not allowed"
            )
            for name in refused
        }
        good = json.dumps({"A": VALUE})
        cases["gcloud fails"] = (good, 1, "", "could not be read")
        cases["the mask command fails"] = (good, 0, MASK, "could not be masked")

        for workflow in WORKFLOWS:
            for name, (payload, gcloud_exit, jq_fails, reason) in cases.items():
                with self.subTest(name, workflow=workflow):
                    result = load_secret(workflow, payload, gcloud_exit, jq_fails)

                    self.assertNotEqual(result.exit_code, 0)
                    # One line means no mask and no export.
                    self.assertEqual(result.stdout, f"::error::The secret {SECRET} {reason}\n")
                    for value in (VALUE, "1234567"):
                        self.assertNotIn(value, result.stdout + result.stderr)

            with self.subTest("the export command fails", workflow=workflow):
                result = load_secret(workflow, good, jq_fails="--arg end")

                self.assertNotEqual(result.exit_code, 0)
                self.assertEqual(
                    result.stdout,
                    f"{MASK}{VALUE}\n{MASK}{VALUE}\n::error::The secret {SECRET} could not be exported\n",
                )

    def test_sign_in_comes_first(self) -> None:
        found = []
        for workflow in WORKFLOWS:
            parsed = load_workflow(workflow)
            inputs = parsed["on"]["workflow_call"]["inputs"]
            for name in ("workload_identity_provider", "service_account", "secret"):
                self.assertEqual(inputs[name]["default"], "")
                self.assertFalse(inputs[name].get("required", False))

            steps = parsed["jobs"]["run"]["steps"][:6]
            self.assertEqual(
                [step.get("id") or step["uses"].split("@")[0] for step in steps],
                ["attempt", "actions/checkout", "jdx/mise-action",
                 "google-github-actions/auth", "secret", "plan"],
            )
            sign_in, load, plan = steps[3:]
            self.assertEqual(sign_in["if"], "inputs.workload_identity_provider != ''")
            self.assertEqual(
                sign_in["with"],
                {
                    "workload_identity_provider": "${{ inputs.workload_identity_provider }}",
                    "service_account": "${{ inputs.service_account }}",
                },
            )
            self.assertEqual(load["if"], "inputs.secret != ''")
            self.assertEqual(load["env"], {"SECRET": "${{ inputs.secret }}"})
            self.assertIn(" init ", plan["run"])
            found.append((sign_in, load))
        self.assertEqual(found[0], found[1])


if __name__ == "__main__":
    unittest.main()
