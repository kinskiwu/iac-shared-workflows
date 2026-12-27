import unittest

from workflow_steps import run_on_plan

WORKFLOWS = ("plan.yml", "apply.yml")
REPOSITORY = {
    "id": "infra",
    "etag": "W/1",
    "allow_auto_merge": False,
    "archive_on_destroy": False,
    "topics": ["iac", None],
}
ARCHIVES = {"archive_on_destroy": True}
ADDRESS = "github_repository.changed"


def change(
    address: str, action: str, before: dict | None, after: dict | None, **extra: object
) -> dict:
    detail = {"actions": [action], "before": before, "after": after, "after_unknown": {}}
    return {"address": address, "change": detail | extra}


def update(
    old: dict | None = None,
    new: dict | None = None,
    address: str = ADDRESS,
    **extra: object,
) -> dict:
    before = REPOSITORY | (old or {})
    return change(address, "update", before, before | ARCHIVES | (new or {}), **extra)


def delete(object_id: str = "gone") -> dict:
    return change("github_repository.gone", "delete", {"id": object_id}, None)


def adoption(import_id: str = "adopted") -> dict:
    state = {"id": "adopted"}
    return change(
        "github_repository.adopted", "no-op", state, state, importing={"id": import_id}
    )


def delete_without_id(name: str) -> dict:
    return change("example_thing.gone", "delete", {"name": name}, None)


def adoption_by_identity(name: str) -> dict:
    state = {"name": "adopted"}
    return change(
        "example_thing.adopted", "no-op", state, state, importing={"identity": {"name": name}}
    )


def create(after: dict, after_unknown: dict) -> dict:
    return change("example_thing.new", "create", None, after, after_unknown=after_unknown)


def fingerprint(workflow: str, changes: list[dict]) -> str:
    result = run_on_plan(workflow, "fingerprint", {"resource_changes": changes})
    if result.exit_code != 0:
        raise AssertionError(result.stdout)
    return result.outputs["fingerprint"]


BASE = [update(), delete(), adoption()]


class FingerprintTest(unittest.TestCase):
    def test_two_sign_ins_get_the_same_fingerprint(self) -> None:
        sign_ins = (
            {"etag": "W/plan", "allow_auto_merge": False},
            {"etag": "W/apply", "allow_auto_merge": True},
        )
        cases = {
            "an update": [[update(old)] for old in sign_ins],
            "a delete": [
                [change("github_repository.gone", "delete", {"id": "gone"} | old, None)]
                for old in sign_ins
            ],
            "a value that becomes unknown": [
                [update(old, {"etag": None}, after_unknown={"etag": True})] for old in sign_ins
            ],
        }
        for workflow in WORKFLOWS:
            for name, (first, second) in cases.items():
                with self.subTest(name, workflow=workflow):
                    self.assertEqual(fingerprint(workflow, first), fingerprint(workflow, second))

    def test_fingerprint_changes_with(self) -> None:
        cases = {
            "another new value": [
                update(new={"archive_on_destroy": None}),
                delete(),
                adoption(),
            ],
            "another old value": [
                update(old={"archive_on_destroy": None}),
                delete(),
                adoption(),
            ],
            "another action": [
                change(ADDRESS, "create", REPOSITORY, REPOSITORY | ARCHIVES),
                delete(),
                adoption(),
            ],
            "another address": [
                update(address="github_repository.other"),
                delete(),
                adoption(),
            ],
            "another import ID": [update(), delete(), adoption("other")],
            "another ID on a delete": [update(), delete("other"), adoption()],
            "an import that also changes a setting": [
                update(),
                delete(),
                update(address="github_repository.adopted", importing={"id": "adopted"}),
            ],
            "a value that becomes unknown inside a list": [
                update(after_unknown={"topics": [False, True]}),
                delete(),
                adoption(),
            ],
        }
        pairs = {name: (BASE, changes) for name, changes in cases.items()} | {
            "deletes without an id": ([delete_without_id("a")], [delete_without_id("b")]),
            "identities without an id": ([adoption_by_identity("a")], [adoption_by_identity("b")]),
            # The tools leave a wholly unknown setting out of `after`.
            "a setting that is unknown, not null": (
                [create({}, {"n": True})],
                [create({"n": None}, {})],
            ),
        }
        for workflow in WORKFLOWS:
            for name, (first, second) in pairs.items():
                with self.subTest(name, workflow=workflow):
                    self.assertNotEqual(fingerprint(workflow, first), fingerprint(workflow, second))

    def test_no_change_and_data_reads_are_left_out(self) -> None:
        state = {"id": "same"}
        left_out = [
            change("github_repository.same", "no-op", state, state),
            change("data.github_repository.read", "read", None, state),
        ]
        for workflow in WORKFLOWS:
            with self.subTest(workflow):
                with_them = fingerprint(workflow, BASE + left_out)
                self.assertEqual(with_them, fingerprint(workflow, BASE))

    def test_a_failing_tool_gives_no_fingerprint(self) -> None:
        for workflow in WORKFLOWS:
            with self.subTest(workflow):
                result = run_on_plan(workflow, "fingerprint", None)

                self.assertNotEqual(result.exit_code, 0, result.outputs)
                self.assertNotIn("fingerprint", result.outputs)


if __name__ == "__main__":
    unittest.main()
