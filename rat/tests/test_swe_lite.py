"""swe_lite.py's parts that decide a result: the tests a task runs, what
counts as resolved, and the task the seat is given."""

from __future__ import annotations

from conftest import ROOT  # noqa: F401  (rat's modules on the path)

import swe_lite

ROW = {
    "instance_id": "sympy__sympy-1",
    "test_patch": "--- a/sympy/core/tests/test_a.py\n+++ b/sympy/core/tests/test_a.py\n@@ -1 +1 @@\n",
    "FAIL_TO_PASS": '["test_new"]',
    "PASS_TO_PASS": ["test_old"],
    "problem_statement": "Add gives\n  the wrong answer.",
}


def test_the_tests_a_task_runs_are_its_test_patchs_files():
    assert swe_lite.tests_of(ROW) == ["sympy/core/tests/test_a.py"]


def test_resolved_only_when_every_named_test_passed():
    assert swe_lite.holds(ROW, {"test_new": "PASSED", "test_old": "PASSED"}) == (
        True,
        [],
    )
    assert swe_lite.holds(ROW, {"test_new": "PASSED"}) == (False, ["test_old"])
    assert swe_lite.holds(ROW, {"test_new": "FAILED", "test_old": "PASSED"})[0] is False


def test_the_task_names_the_tests_and_keeps_them():
    t = swe_lite.task_text(ROW)
    assert (
        "ISSUE.md" in t and "Don't change sympy/core/tests/test_a.py or ISSUE.md" in t
    )
    assert "The issue they test: Add gives the wrong answer." in t
    assert "\n" not in t, "typed at one prompt"
