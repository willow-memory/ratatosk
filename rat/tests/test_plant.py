"""plant.py: a fix people make, undone inside a function and nowhere else,
and the bug put where the fix was."""

from __future__ import annotations

import sys

import plant
import runtime

CODE = '''def ready(xs, n=1):
    """True when there are n of them."""
    if xs:
        return len(xs) >= n + 1
    return False


LIMIT = 1
'''


def test_a_plant_undoes_a_fix_people_make_inside_a_function():
    ps = plant.plants(CODE)
    fixes = {p["fix"] for p in ps}
    assert {"True to False", "0 to 1", "if not to if", "- to +"} <= fixes
    assert all(p["function"] == "ready" for p in ps)
    one = next(p for p in ps if p["fix"] == "0 to 1")
    assert plant.planted(CODE, one).count("n + 0") == 1, (
        "the 1 in the body, not n=1 or LIMIT"
    )


def test_if_and_if_not_are_undone_each_their_own_way():
    ps = {p["fix"]: p for p in plant.plants(CODE)}
    assert "    if not xs:\n" in plant.planted(CODE, ps["if not to if"])
    neg = "def f(x):\n    if not x:\n        return 1\n    return 2\n"
    qs = {p["fix"]: p for p in plant.plants(neg)}
    assert "if not to if" not in qs, "if not isn't the place to put another not"
    assert "    if x:\n" in plant.planted(neg, qs["if to if not"])


def test_the_docstring_and_a_function_of_only_one_are_left_alone():
    code = 'def f():\n    """1 and 2."""\n\n\ndef g():\n    """Only this."""\n'
    assert plant.plants(code) == []


def test_minus_one_both_ways():
    """-1 is two tokens, - and 1, as Python reads it."""
    code = "def f(xs):\n    return xs[-1]\n"
    (p,) = [p for p in plant.plants(code) if p["fix"] == "0 to - 1"]
    assert plant.planted(code, p).endswith("xs[0]\n")
    code = "def f(xs):\n    return xs[0]\n"
    (q,) = [p for p in plant.plants(code) if p["fix"] == "- 1 to 0"]
    assert plant.planted(code, q).endswith("xs[-1]\n")


def test_the_command_line():
    import subprocess
    import sys

    from conftest import ROOT

    for argv in ([], ["make"], ["run", "--plants", "x"], ["make", "--lib", "a", "--to", "b",
                 "--python", "p", "--model-only"],
                 ["run", "--plants", "x", "--python", "p", "--code-only", "--model", "m"],
                 ["run", "--plants", "x", "--python", "p", "--code-only", "--model-only"]):  # fmt: skip
        got = subprocess.run([sys.executable, str(ROOT / "plant.py"), *argv],
                             capture_output=True, text=True, check=False)  # fmt: skip
        assert got.returncode == 2 and "plant.py make" in got.stderr


def test_a_test_that_grows_without_end_fails_and_kills_nothing(tmp_path):
    repo = tmp_path / "repo"
    (repo / "test").mkdir(parents=True)
    (repo / "test" / "test_grow.py").write_text(
        "def test_grow():\n    keep = []\n    while True:\n        keep.append(bytearray(10**8))\n"
    )
    # a cap of its own, small: held to half the machine, the test filled real
    # memory toward 7 GiB and the kernel killed the run, and the terminal
    # with it (2026-12-20, twice)
    small = runtime.capped(256 * 1024**2)
    ok, last = plant.tests_pass(repo, "grow", sys.executable, held=small)
    assert not ok and "failed" in last


def test_a_long_run_splits_into_parts_that_take_about_as_long(tmp_path):
    import json

    past = tmp_path / "results.json"
    past.write_text(json.dumps([{"id": "a", "seconds": 900}, {"id": "b", "seconds": 600},
                                {"id": "c", "seconds": 300}, {"id": "d", "seconds": 300}]))  # fmt: skip
    got = plant.parts(["a", "b", "c", "d", "e"], plant.past_ms([str(past)]), 2)
    # e, unseen, counts the median (450 s): a 900 | b 600 + e 450 ... longest first
    assert sorted(sum(got, [])) == ["a", "b", "c", "d", "e"]
    assert got == [["a", "c"], ["b", "d", "e"]]
    # no earlier run: each counts the same
    assert [len(p) for p in plant.parts(["a", "b", "c"], {}, 3)] == [1, 1, 1]


def test_two_runs_count_as_their_average(tmp_path):
    import json

    one, two = tmp_path / "1.json", tmp_path / "2.json"
    one.write_text(json.dumps([{"id": "a", "seconds": 10}, {"id": "b", "seconds": 1}]))
    two.write_text(json.dumps([{"id": "a", "seconds": 20}]))
    assert plant.past_ms([str(one), str(two)]) == {"a": 15000, "b": 1000}


def test_a_part_is_one_of_at_least_one():
    assert plant.part_of("2/3") == (2, 3)
    for bad in ("0/3", "4/3", "1/0", "3", "1/3/4", "a/b", " 1/3"):
        assert plant.part_of(bad) is None


def test_the_parts_add_up_and_say_what_no_part_ran(tmp_path, capsys):
    import json

    (tmp_path / "plants.json").write_text(json.dumps([{"id": i} for i in "abc"]))
    row = {"fixed": True, "restored": True, "model_calls": 2}
    (tmp_path / "results-m-part-1-of-2.json").write_text(
        json.dumps([{**row, "id": "b"}])
    )
    (tmp_path / "results-m-model-only-part-1-of-2.json").write_text(
        json.dumps([{**row, "id": "c"}]))  # fmt: skip
    assert plant.main(["sum", "--plants", str(tmp_path), "--model", "m"]) == 42
    assert "2 of 3 plants in no part yet: a, c" in capsys.readouterr().out
    (tmp_path / "results-m-part-2-of-2.json").write_text(
        json.dumps([{**row, "id": "a", "fixed": False}, {**row, "id": "c"}]))  # fmt: skip
    assert plant.main(["sum", "--plants", str(tmp_path), "--model", "m"]) == 0
    assert "2 of 3 fixed" in capsys.readouterr().out
    got = json.loads((tmp_path / "results-m.json").read_text())
    assert [r["id"] for r in got] == ["a", "b", "c"]


def test_a_part_or_past_that_isnt_one_is_refused(capsys):
    base = ["run", "--plants", "d", "--url", "u", "--model", "m", "--python", "p"]
    for extra in (["--part", "0/2"], ["--part", "3/2"], ["--past", "r.json"],
                  ["--part", "1/2", "--past", ""]):  # fmt: skip
        assert plant.main(base + extra) == 2


def test_what_is_left_goes_on_in_parts_of_its_own(tmp_path, capsys):
    import json

    (tmp_path / "plants.json").write_text(json.dumps([{"id": i} for i in "abc"]))
    row = {"fixed": True, "restored": True, "model_calls": 1}
    (tmp_path / "results-m-part-1-of-3.json").write_text(
        json.dumps([{**row, "id": "a"}])
    )
    (tmp_path / "results-m-left2-part-1-of-2.json").write_text(
        json.dumps([{**row, "id": "b"}])
    )
    (tmp_path / "results-m-model-only-part-1-of-1.json").write_text(
        json.dumps([{**row, "id": "c"}]))  # fmt: skip
    assert sorted(plant.done(tmp_path, "m")) == ["a", "b"]
    # c is all that's left: one part of it, and a second part with nothing
    run = ["run", "--plants", str(tmp_path), "--url", "u", "--model", "m", "--python", "p",
           "--left"]  # fmt: skip
    assert plant.main(run + ["--part", "2/2"]) == 0
    assert "part 2/2: 0 plants" in capsys.readouterr().out
    assert json.loads((tmp_path / "results-m-left1-part-2-of-2.json").read_text()) == []
    assert plant.main(run) == 2  # --left is of parts only


STMT = """class Box:
    def __init__(self, w, h):
        self.w = w
        self.h = h

    def area(self, pad):
        if self.w and self.h:
            return max(self.w, pad) * int(self.h + pad)
        return round(pad, 2)

    def name(self, s):
        return s.lower().startswith("b")
"""


def test_a_statement_plant_undoes_a_fix_of_one_statement():
    ps = plant.statements(STMT)
    by = {}
    for p in ps:
        by.setdefault(p["fix"], []).append(plant.planted(STMT, p))
    assert any("        if self.w:\n" in c for c in by["More Specific If"])
    assert any("max(self.w) *" in c for c in by["Same Function More Args"])
    assert any("max(pad, self.w)" in c for c in by["Same Function Swap Args"])
    assert any("min(self.w, pad)" in c for c in by["Wrong Method/Function Name"])
    assert any("s.lower().endswith" in c for c in by["Wrong Method/Function Name"])
    assert any("* (self.h + pad)" in c or "* self.h + pad" in c
               for c in by["Add Function Around Expression"])  # fmt: skip
    assert any("return s.startswith" in c for c in by["Add Method Call"])
    assert any("max(self.h, pad)" in c for c in by["Change Attribute Used"])
    assert any("round(self, 2)" not in c and "round(s, 2)" not in c
               for c in by["Change Identifier Used"])  # fmt: skip
    for p in ps:
        compile(plant.planted(STMT, p), "<plant>", "exec")
        assert p["function"] in ("area", "name", "__init__") and not p["starter"]


def test_a_keyword_argument_is_dropped_whole_and_a_plant_outside_a_function_never():
    code = "X = g(1, 2)\n\n\ndef f(a, b):\n    return g(a, b=1)\n"
    got = sorted(plant.planted(code, p) for p in plant.statements(code))
    assert got == [
        code.replace("g(a, b=1)", "g(a)"),
        code.replace("g(a, b=1)", "g(b, b=1)"),
    ]


CODE_ROW = """  edit   `a = min(` to `b = min(`: passes, 3 other still failing
  no model was asked: a change of one statement passes
  allow? [y/N]   kept   fix row 1 kept: a AssertionError, 2 edits
  now    3 tests fail
"""
MODEL_ROW = """  run 2  passes
  1 of 3 runs pass; 1 gave this fix
  allow? [y/N]   kept   fix row 2 kept: a AssertionError, 4 edits
  now    0 tests fail
"""


def test_the_last_row_kept_is_what_fixed_it():
    assert plant.credit(CODE_ROW + MODEL_ROW, True, False) == "model", (
        "a model's fix after a code row that left tests failing is the model's"
    )
    assert (
        plant.credit(MODEL_ROW + CODE_ROW.replace("3 tests", "0 tests"), True, False)
        == "statement change"
    )
    assert plant.credit(CODE_ROW, False, True) == "statement change"
    assert plant.credit(CODE_ROW + MODEL_ROW, False, False) == "none"
    assert plant.credit("  run 1  passes\n", True, True) == "unknown"
    assert (
        plant.credit("a failure lands in no function\n", False, False) == "not located"
    )
