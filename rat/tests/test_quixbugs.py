"""quixbugs.py: the Hugging Face copy's rows as a plants dir plant.py runs."""

from __future__ import annotations

import json

import plant
import quixbugs

ROW = {
    "name": "add",
    "buggy_program": "def add(a, b):\n    return a - b",
    "docstring": '"""\nAdd\n\nOutput:\n    a and b added\n"""',
    "solution": "def add(a, b):\n    return a + b",
    "tests": "assert add(*[1, 2]) == 3\nassert add(*[0, 0]) == 0",
}


def test_a_plant_puts_the_bug_back_in_the_documented_solution(tmp_path):
    rows = tmp_path / "rows.jsonl"
    rows.write_text(json.dumps(ROW) + "\n")
    (p,) = quixbugs.make(rows, tmp_path / "plants")
    clean = (tmp_path / "plants" / "add" / "clean" / "add.py").read_text()
    assert clean.startswith('def add(a, b):\n    """\n    Add\n') and clean.endswith(
        "return a + b\n"
    )
    assert p["bug"] == "-" and clean[p["start"] : p["end"]] == "+"
    assert plant.planted(clean, p).endswith("return a - b\n")
    assert json.loads((tmp_path / "plants" / "plants.json").read_text()) == [p]


def test_bare_asserts_become_one_test_and_top_level_calls_go():
    assert quixbugs.tests("add", "assert add(1, 2) == 3") == (
        "from add import *\n\n\ndef test_add():\n    assert add(1, 2) == 3\n"
    )
    own = quixbugs.tests("g", "def test1():\n    assert g()\n\ntest1()\n")
    assert "def test1():" in own and "\ntest1()" not in own
