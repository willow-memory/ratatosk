"""plant.py: a fix people make, undone inside a function and nowhere else,
and the bug put where the fix was."""

from __future__ import annotations

import sys

import plant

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
                 "--python", "p", "--model-only"]):  # fmt: skip
        got = subprocess.run([sys.executable, str(ROOT / "plant.py"), *argv],
                             capture_output=True, text=True, check=False)  # fmt: skip
        assert got.returncode == 2 and "plant.py make" in got.stderr


def test_a_test_that_grows_without_end_fails_and_kills_nothing(tmp_path):
    repo = tmp_path / "repo"
    (repo / "test").mkdir(parents=True)
    (repo / "test" / "test_grow.py").write_text(
        "def test_grow():\n    keep = []\n    while True:\n        keep.append(bytearray(10**8))\n"
    )
    ok, last = plant.tests_pass(repo, "grow", sys.executable)
    assert not ok and "failed" in last
