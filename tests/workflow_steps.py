"""Run one workflow step's script offline, with a stub `gh` and a `sleep` that returns at once."""

import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

WORKFLOWS = Path(__file__).parent.parent / ".github" / "workflows"
TOOLS = {"tofu": "OpenTofu", "terraform": "Terraform"}
STUB_GH = f"""#!{sys.executable}
import json, os, sys
from pathlib import Path

args = sys.argv[1:]
with open(os.environ["STUB_CALLS"], "a") as calls:
    calls.write(json.dumps(args) + "\\n")

responses = json.loads(Path(os.environ["STUB_RESPONSES"]).read_text())
path = next((arg for arg in args if arg.startswith("repos/")), None)
if path not in responses:
    sys.exit(f"gh: Not Found: {{path}}")
made = sum(path in json.loads(line) for line in Path(os.environ["STUB_CALLS"]).read_text().splitlines())
print(json.dumps(responses[path][:made][-1]))
"""


class InTurn(list):
    """Answers for successive calls to one path; the last one repeats."""


@dataclass(frozen=True)
class StepResult:
    exit_code: int
    outputs: dict[str, str]
    calls: list[list[str]]
    stdout: str
    stderr: str


def load_workflow(workflow: str) -> dict:
    converted = subprocess.run(
        ("yq", "-o=json", ".", str(WORKFLOWS / workflow)),
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(converted.stdout)


def find_step(workflow: str, job: str, step: str) -> dict:
    steps = load_workflow(workflow)["jobs"][job]["steps"]
    return next(entry for entry in steps if entry.get("id") == step)


def parse_outputs(text: str) -> dict[str, str]:
    """Read the `name=value` and `name<<delimiter` forms of GITHUB_OUTPUT."""
    outputs = {}
    lines = iter(text.splitlines())
    for line in lines:
        name, heredoc, delimiter = line.partition("<<")
        if heredoc and "=" not in name:
            outputs[name] = "\n".join(iter(lines.__next__, delimiter))
        else:
            name, _, value = line.partition("=")
            outputs[name] = value
    return outputs


def run_step(
    workflow: str,
    job: str,
    step: str,
    env: dict[str, str],
    responses: dict[str, object],
    cwd: Path,
) -> StepResult:
    script = find_step(workflow, job, step)["run"]

    with tempfile.TemporaryDirectory() as temporary:
        scratch = Path(temporary)
        gh = scratch / "gh"
        gh.write_text(STUB_GH)
        gh.chmod(0o755)
        sleep = scratch / "sleep"
        sleep.write_text("#!/bin/sh\n")
        sleep.chmod(0o755)
        answers = {
            path: answer if isinstance(answer, InTurn) else [answer]
            for path, answer in responses.items()
        }
        (scratch / "responses.json").write_text(json.dumps(answers))
        output, calls = scratch / "output", scratch / "calls"
        output.touch()
        calls.touch()

        # Only HOME and PATH pass through, so a runner's own GITHUB_* cannot stand in for `env`.
        result = subprocess.run(
            ("bash", "-e", "-c", script),
            cwd=cwd,
            capture_output=True,
            text=True,
            env={
                "HOME": os.environ.get("HOME", ""),
                "PATH": f"{scratch}{os.pathsep}{os.environ['PATH']}",
                "GITHUB_OUTPUT": str(output),
                "STUB_CALLS": str(calls),
                "STUB_RESPONSES": str(scratch / "responses.json"),
                **env,
            },
        )

        return StepResult(
            exit_code=result.returncode,
            outputs=parse_outputs(output.read_text(encoding="utf-8")),
            calls=[json.loads(line) for line in calls.read_text().splitlines()],
            stdout=result.stdout,
            stderr=result.stderr,
        )


def run_on_plan(workflow: str, step: str, plan: dict | None) -> StepResult:
    """Run a run-job step with a stub `terraform` that prints `plan`, or fails if it is None."""
    body = "exit 1" if plan is None else f"cat <<'PLAN'\n{json.dumps(plan)}\nPLAN"
    with tempfile.TemporaryDirectory() as temporary:
        stub = Path(temporary, "terraform")
        stub.write_text(f"#!/bin/sh\n{body}\n")
        stub.chmod(0o755)
        env = {
            "PATH": f"{temporary}{os.pathsep}{os.environ['PATH']}",
            "RUNNER_TEMP": temporary,
            "TOOL": "terraform",
        }
        return run_step(workflow, "run", step, env, {}, Path(temporary))
