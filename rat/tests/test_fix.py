"""fix.py, `rat fix`: each failure is one small task for a new chat, run N
times; code compiles and tests each answer, and a passing one waits for
your y. The model is the stand-in server."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import ROOT, rat

UNITS = 'def seconds_to_ms(seconds):\n    """Seconds as milliseconds."""\n    return seconds * 100\n'
CLIENT = (
    "from config import load\nfrom units import seconds_to_ms\n\n\n"
    "def make_client(overrides=None):\n    conf = load(overrides)\n"
    '    return {"timeout_ms": seconds_to_ms(conf["timeout"]), "retries": conf["retry"]}\n'
)
UNITS_FIXED = "```python\ndef seconds_to_ms(seconds):\n    return seconds * 1000\n```"
CLIENT_FIXED = (
    "```python\ndef make_client(overrides=None):\n    conf = load(overrides)\n"
    '    return {"timeout_ms": seconds_to_ms(conf["timeout"]), "retries": conf["retries"]}\n```'
)


def two_near(repo):
    """Units right, and two keys near 'retry': code leaves it to the model."""
    (repo / "src" / "units.py").write_text(UNITS.replace("100", "1000"))
    conf = repo / "src" / "config.py"
    conf.write_text(
        conf.read_text().replace('"retries": 3}', '"retries": 3, "retried": 0}')
    )


@pytest.fixture
def bug(tmp_path):
    """A KeyError in client.py and a wrong value from units.py below it."""
    r = tmp_path / "repo"
    (r / "src").mkdir(parents=True)
    (r / "tests").mkdir()
    (r / "src" / "config.py").write_text(
        'DEFAULTS = {"timeout": 30, "retries": 3}\n\n\ndef load(overrides=None):\n'
        "    conf = dict(DEFAULTS)\n    conf.update(overrides or {})\n    return conf\n"
    )
    (r / "src" / "units.py").write_text(UNITS)
    (r / "src" / "client.py").write_text(CLIENT)
    (r / "tests" / "conftest.py").write_text(
        "import sys\nfrom pathlib import Path\n\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))\n"
    )
    (r / "tests" / "test_client.py").write_text(
        "from client import make_client\n\n\ndef test_defaults():\n"
        '    assert make_client() == {"timeout_ms": 30000, "retries": 3}\n'
    )
    (r / "tests" / "test_units.py").write_text(
        "from units import seconds_to_ms\n\n\ndef test_seconds_to_ms():\n"
        "    assert seconds_to_ms(2) == 2000\n"
    )
    got = rat(
        "start", "--box", tmp_path / "box", "--key", tmp_path / "key", "--mirror", r
    )
    assert got.returncode == 0, got.stderr
    return r


def fix(repo, server, *answers, runs=3, tests=()) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", repo.parent / "box",
         "--url", server.url, "--model", "gemma3:4b", "--to", repo, "--runs", str(runs), *tests],
        input="".join(f"{a}\n" for a in answers), capture_output=True, text=True,
        encoding="utf-8", cwd=ROOT, check=False,
    )  # fmt: skip


def test_two_files_fixed_leaf_first_one_small_task_each(bug, server):
    server.replies = [UNITS_FIXED] * 3 + [CLIENT_FIXED] * 3
    got = fix(bug, server, "y", "y")
    assert got.returncode == 0, got.stdout + got.stderr
    out = got.stdout
    assert out.index("task   seconds_to_ms in src/units.py:1") < out.index(
        "task   make_client in src/client.py:5"), "what client.py imports goes first"  # fmt: skip
    assert out.count("3 of 3 runs pass; 3 gave this fix") == 1, "units.py, by the model"
    assert "code   'retry' to 'retries': passes" in out, "client.py, by code"
    assert len(server.sent) == 3, "the model asked for units.py only"
    assert "every test asked for passes" in out
    assert "return seconds * 1000" in (bug / "src" / "units.py").read_text()
    assert 'conf["retries"]' in (bug / "src" / "client.py").read_text()
    first = server.sent[0]
    assert len(first["messages"]) == 1, "a new chat, one message, no history"
    text = first["messages"][0]["content"]
    assert text.startswith(
        "THIS IS YOUR TASK. FIX THE BUG IN THIS CODE.\n\nWhat fails:\n"
    )
    assert "assert 200 == 2000" in text
    assert (
        "The code, from src/units.py:\n```python\ndef seconds_to_ms(seconds):" in text
    )
    assert "make_client" not in text, "only the one function"
    assert [m["temperature"] for m in server.sent[:3]] == [0, 0.7, 0.7]
    assert [m["seed"] for m in server.sent[:3]] == [0, 1, 2]
    assert "response_format" not in first


def test_a_repository_s_odd_escape_is_parsed_without_a_warning(bug, server):
    units = bug / "src" / "units.py"
    units.write_text('WORD = "\\S+"\n' + units.read_text())  # \S: no escape
    server.replies = [UNITS_FIXED] * 3 + [CLIENT_FIXED] * 3
    got = fix(bug, server, "y", "y")
    assert "SyntaxWarning" not in got.stderr + got.stdout


def test_a_suite_s_own_skip_and_expected_failure_are_no_failure(bug, server):
    (bug / "src" / "marks.py").write_text(
        "class Skipped(Exception):\n    pass\n\n\nclass XFail(Exception):\n    pass\n\n\n"
        "def skip(why):\n    raise Skipped(why)\n\n\n"
        "def XFAIL(func):\n    def wrapper():\n        try:\n            func()\n"
        "        except Exception:\n            raise XFail(func.__name__)\n    return wrapper\n"
    )
    units = bug / "tests" / "test_units.py"
    units.write_text(
        "from marks import XFAIL, skip\n"
        + units.read_text()
        + "\n\ndef test_numpy():\n    skip('numpy not installed')\n"
        + "\n\n@XFAIL\ndef test_someday():\n    assert 1 == 2\n"
    )
    server.replies = [UNITS_FIXED] * 3 + [CLIENT_FIXED] * 3
    got = fix(bug, server, "y", "y")
    out = got.stdout
    assert got.returncode == 0, out + got.stderr
    assert "marks.py" not in out, "no task in the suite's own skip"
    assert "every test asked for passes" in out


def test_skips_past_what_the_checks_show_whole_are_no_failure(bug, server):
    # 2026-12-27: sympy-15011's lambdify tests skip 29 times for want of
    # numpy; hook-checks shows the first few whole, and the rest only on
    # their FAILED line, cut to the terminal's width: fix was handed 22
    (bug / "src" / "marks.py").write_text(
        "class Skipped(Exception):\n    pass\n\n\n"
        "def skip(why):\n    raise Skipped(why)\n"
    )
    units = bug / "tests" / "test_units.py"
    units.write_text(
        "from marks import skip\n"
        + units.read_text()
        + "".join(
            f"\n\ndef test_a_long_name_for_a_test_that_needs_numpy_{i}():\n"
            "    skip('numpy not installed')\n"
            for i in range(30)
        )
    )
    server.replies = [UNITS_FIXED] * 3 + [CLIENT_FIXED] * 3
    got = fix(bug, server, "y", "y")
    out = got.stdout
    assert got.returncode == 0, out + got.stderr
    assert "needs_numpy" not in out, "no skip is a failure"
    assert "every test asked for passes" in out


def test_the_same_bug_again_is_fixed_from_the_book_with_no_model(bug, server):
    server.replies = [UNITS_FIXED] * 3
    got = fix(bug, server, "y", "y")
    assert got.returncode == 0, got.stdout
    assert got.stdout.count("kept   fix row") == 2, "the model's fix and code's"
    (bug / "src" / "units.py").write_text(UNITS)
    (bug / "src" / "client.py").write_text(CLIENT)
    asked = len(server.sent)
    again = fix(bug, server, "y", "y")
    assert again.returncode == 0, again.stdout
    assert again.stdout.count("no model was asked: a kept fix passes") == 2
    assert "kept   fix row" not in again.stdout, "a fix from the book isn't kept twice"
    assert len(server.sent) == asked, "no model was asked the second time"
    assert "return seconds * 1000" in (bug / "src" / "units.py").read_text()
    assert 'conf["retries"]' in (bug / "src" / "client.py").read_text()


def test_a_fix_most_people_make_needs_no_model_and_is_kept(tmp_path, server):
    r = tmp_path / "repo"
    r.mkdir()
    (r / "pages.py").write_text("def pages(items, per):\n    return items / per\n")
    (r / "test_pages.py").write_text(
        "from pages import pages\n\n\ndef test_pages():\n    assert pages(7, 2) == 3\n"
    )
    assert (
        rat(
            "start", "--box", tmp_path / "box", "--key", tmp_path / "key", "--mirror", r
        ).returncode
        == 0
    )
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--url", server.url, "--model", "m", "--to", r],
        input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    assert got.returncode == 0, got.stdout
    assert "shape  / to // (169 human fixes): passes" in got.stdout
    assert "no model was asked: a fix most people make passes" in got.stdout
    assert "kept   fix row" in got.stdout, "allowed, it is kept like any other"
    assert server.sent == []
    assert "items // per" in (r / "pages.py").read_text()


def test_two_bugs_in_one_file_and_the_fix_that_leaves_fewest_failing(tmp_path, server):
    """Another bug's test in the same file still fails while this one is
    fixed; and of the fixes that pass, the one that leaves fewest failing wins,
    not the first: False to True makes one more test pass, if not to if two."""
    r = tmp_path / "repo"
    r.mkdir()
    (r / "shop.py").write_text(
        'def can_ship(order):\n    if not order.get("paid"):\n        return True\n    return False\n\n\n'
        "def first_items(items, n):\n    return items[1:n]\n"
    )
    (r / "test_shop.py").write_text(
        "from shop import can_ship, first_items\n\n\n"
        'def test_paid():\n    assert can_ship({"paid": True}) is True\n\n\n'
        'def test_unpaid():\n    assert can_ship({"paid": False}) is False\n\n\n'
        'def test_first():\n    assert first_items(["a", "b", "c"], 2) == ["a", "b"]\n'
    )
    assert (
        rat(
            "start", "--box", tmp_path / "box", "--key", tmp_path / "key", "--mirror", r
        ).returncode
        == 0
    )
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--url", server.url, "--model", "m", "--to", r],
        input="y\ny\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    assert got.returncode == 0, got.stdout
    out = got.stdout
    assert (
        "shape  False to True (488 human fixes): passes, 2 other still failing" in out
    )
    assert (
        "shape  if not x to if x (52 human fixes): passes, 1 other still failing" in out
    )
    assert "shape  1 to 0 (156 human fixes): passes" in out
    text = (r / "shop.py").read_text()
    assert (
        'if order.get("paid")' in text
        and "return False" in text
        and "items[0:n]" in text
    )
    assert server.sent == []


def test_no_try_fixes_where_it_lands_so_up_the_trail_to_its_caller(tmp_path, server):
    r = tmp_path / "repo"
    r.mkdir()
    (r / "paint.py").write_text(
        "def lookup(table, key):\n    return table[key]\n\n\n"
        'def colour(name):\n    return lookup({"red": 1}, name.upper())\n'
    )
    (r / "test_paint.py").write_text(
        'from paint import colour\n\n\ndef test_colour():\n    assert colour("Red") == 1\n'
    )
    assert (
        rat(
            "start", "--box", tmp_path / "box", "--key", tmp_path / "key", "--mirror", r
        ).returncode
        == 0
    )
    same = "```python\ndef lookup(table, key):\n    return table[key]\n```"
    right = (
        '```python\ndef colour(name):\n    return lookup({"red": 1}, name.lower())\n```'
    )
    server.replies = [same] * 3 + [right] * 3
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--url", server.url, "--model", "m", "--to", r, "--model-only"],
        input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    assert got.returncode == 0, got.stdout
    out = got.stdout
    assert "task   lookup in paint.py:1" in out
    assert "no run fixed lookup; nothing was changed" in out
    assert "up     no try fixed lookup; colour calls it" in out
    assert "task   colour in paint.py:5" in out
    assert "name.lower()" in (r / "paint.py").read_text()
    assert "book" not in out and "shape" not in out, "--model-only: the model alone"
    assert len(server.sent) == 6


def test_code_only_walks_up_the_trail_with_no_model(tmp_path):
    """getopt: the shape that fixes it is in the caller, and with no model
    to ask at the callee, code only still walks up to it."""
    r = tmp_path / "repo"
    r.mkdir()
    (r / "paint.py").write_text(
        "def lookup(table, key):\n    return table[key]\n\n\n"
        'def colour(names):\n    return lookup({"red": 1}, names[1])\n'
    )
    (r / "test_paint.py").write_text(
        'from paint import colour\n\n\ndef test_colour():\n    assert colour(["red", "x"]) == 1\n'
    )
    assert (
        rat(
            "start", "--box", tmp_path / "box", "--key", tmp_path / "key", "--mirror", r
        ).returncode
        == 0
    )

    def fix(*more):
        return subprocess.run(
            [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
             "--to", r, "--code-only", *more],
            input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
        )  # fmt: skip

    for more in (["--url", "http://127.0.0.1:9/v1", "--model", "m"], ["--model-only"],
                 ["--runs", "2"]):  # fmt: skip
        assert fix(*more).returncode == 2, more
    got = fix()
    assert got.returncode == 0, got.stdout + got.stderr
    out = got.stdout
    assert "code only" in out.splitlines()[0]
    assert "up     no try fixed lookup; colour calls it" in out
    assert "names[0]" in (r / "paint.py").read_text()
    assert "run 1" not in out, "no model was asked"


def test_a_module_the_test_runs_in_a_process_of_its_own_is_found(tmp_path):
    """base64: the test runs `python -m base64` and compares what it
    printed, so no trail of the child's reaches the failure; its main is
    the task."""
    r = tmp_path / "repo"
    r.mkdir()
    (r / "shout.py").write_text(
        "import sys\n\n\ndef loud(s):\n    return s.upper()\n\n\n"
        "def main():\n    args = sys.argv[1:]\n    if not args:\n"
        "        print(loud(args[0]))\n    else:\n        print('nothing')\n\n\n"
        "if __name__ == '__main__':\n    main()\n"
    )
    (r / "test_shout.py").write_text(
        "import subprocess\nimport sys\n\n\ndef test_shout():\n"
        "    out = subprocess.run([sys.executable, '-m', 'shout', 'hi'],\n"
        "                         capture_output=True, text=True).stdout\n"
        "    assert out == 'HI\\n'\n"
    )
    assert (
        rat(
            "start", "--box", tmp_path / "box", "--key", tmp_path / "key", "--mirror", r
        ).returncode
        == 0
    )
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--to", r, "--code-only"],
        input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    assert got.returncode == 0, got.stdout + got.stderr
    assert (
        "runs shout.py in a process of its own; main is what runs there" in got.stdout
    )
    assert "    if args:\n" in (r / "shout.py").read_text()


def test_a_try_that_leaves_its_own_test_failing_runs_no_other_test(tmp_path):
    """sched: a slow test file, and twenty-odd tries at the function; each
    that leaves the task's own test failing is known in that test's time."""
    r = tmp_path / "repo"
    r.mkdir()
    (r / "rate.py").write_text(
        "def rate(a, b, c):\n    if a and b:\n        return 1 + c\n    return 0\n"
    )
    log = tmp_path / "ran.txt"
    (r / "test_rate.py").write_text(
        "from rate import rate\n\n\ndef test_rate():\n    assert rate(True, False, 1) == 2\n\n\n"
        f"def test_other():\n    open({str(log)!r}, 'a').write('ran\\n')\n"
    )
    assert (
        rat(
            "start", "--box", tmp_path / "box", "--key", tmp_path / "key", "--mirror", r
        ).returncode
        == 0
    )
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--to", r, "--code-only"],
        input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    assert got.returncode == 0, got.stdout + got.stderr
    assert "a or b" in (r / "rate.py").read_text()
    tries = got.stdout.count("  shape  ")
    assert tries > 2
    # the first run, what fails before, the try that passes, the last run,
    # and each other change to the fixed line that passes as well (loose)
    loose = next(
        (ln for ln in got.stdout.splitlines() if "  loose  the tests" in ln), ""
    )
    also = loose.split(": ", 1)[1].count("; ") + 1 if loose else 0
    assert len(log.read_text().splitlines()) <= 4 + also
    assert 4 < tries


def test_what_fails_before_is_run_once_a_file_till_a_fix(tmp_path):
    """Walking up from lookup to colour, one file: what fails before any try
    is the same for both, so the file's tests run for it once."""
    r = tmp_path / "repo"
    r.mkdir()
    (r / "paint.py").write_text(
        "def lookup(table, key):\n    return table[key]\n\n\n"
        'def colour(names):\n    return lookup({"red": 1}, names[1])\n'
    )
    log = tmp_path / "ran.txt"
    (r / "test_paint.py").write_text(
        'from paint import colour\n\n\ndef test_colour():\n    assert colour(["red", "x"]) == 1\n\n\n'
        f"def test_other():\n    open({str(log)!r}, 'a').write('ran\\n')\n"
    )
    assert (
        rat(
            "start", "--box", tmp_path / "box", "--key", tmp_path / "key", "--mirror", r
        ).returncode
        == 0
    )
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--to", r, "--code-only"],
        input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    assert got.returncode == 0, got.stdout + got.stderr
    assert "up     no try fixed lookup; colour calls it" in got.stdout
    # the first run, what fails before, the try that passes, the last run
    assert len(log.read_text().splitlines()) == 4


def test_a_failure_no_trail_places_goes_to_the_suspects(tmp_path, server):
    """The assert names only the test; the tests that ran a function and
    failed, against the ones that passed, say where to look."""
    r = tmp_path / "repo"
    r.mkdir()
    (r / "money.py").write_text(
        "def cents(amount):\n    return round(amount * 10)\n\n\n"
        "def label(amount):\n    return f'${amount:.2f}'\n"
    )
    (r / "test_money.py").write_text(
        "import unittest\n\nimport money\n\n\nclass T(unittest.TestCase):\n"
        "    def test_cents(self):\n        to = money.cents\n        self.assertEqual(to(2.5), 250)\n\n"
        "    def test_label(self):\n        self.assertEqual(money.label(2.5), '$2.50')\n"
    )
    assert rat("start", "--box", tmp_path / "box", "--key", tmp_path / "key",
               "--mirror", r).returncode == 0  # fmt: skip
    server.replies = [
        "```python\ndef cents(amount):\n    return round(amount * 100)\n```"
    ] * 3
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--url", server.url, "--model", "m", "--to", r, "--model-only"],
        input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    assert got.returncode == 0, got.stdout + got.stderr
    out = got.stdout
    assert "trail  places no failure; the suspects, by the tests that ran them:" in out
    assert "1.00  cents in money.py:1  (1 failing ran it, 0 passing)" in out
    assert "label" not in out.split("task")[0], "label ran only in a passing test"
    assert "task   cents in money.py:1" in out
    assert "amount * 100" in (r / "money.py").read_text()
    assert "self.assertEqual(to(2.5), 250)" in server.sent[0]["messages"][0]["content"]


def test_your_no_doesn_t_walk_up(tmp_path, server):
    r = tmp_path / "repo"
    r.mkdir()
    (r / "paint.py").write_text(
        "def lookup(table, key):\n    return table[key]\n\n\n"
        'def colour(name):\n    return lookup({"red": 1}, name.upper())\n'
    )
    (r / "test_paint.py").write_text(
        'from paint import colour\n\n\ndef test_colour():\n    assert colour("Red") == 1\n'
    )
    assert (
        rat(
            "start", "--box", tmp_path / "box", "--key", tmp_path / "key", "--mirror", r
        ).returncode
        == 0
    )
    server.replies = [
        "```python\ndef lookup(table, key):\n    return table.get(key, 1)\n```"
    ] * 3
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--url", server.url, "--model", "m", "--to", r, "--model-only"],
        input="n\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    assert got.returncode == 42 and "not changed" in got.stdout
    assert "  up     " not in got.stdout and len(server.sent) == 3


def test_your_no_keeps_nothing(bug, server):
    server.replies = [UNITS_FIXED] * 3
    fix(bug, server, "n")
    rows = [
        json.loads(x)
        for x in (bug.parent / "box" / "record.jsonl").read_text().splitlines()
    ]
    assert not [r for r in rows if r["kind"] == "fix"]


def test_how_many_runs_pass_and_agree_is_shown(bug, server):
    other = "```python\ndef seconds_to_ms(s):\n    return 1000 * s\n```"
    server.replies = [UNITS_FIXED, "```python\ndef seconds_to_ms(seconds):\n    return seconds * 10\n```",
                      UNITS_FIXED, CLIENT_FIXED, other, CLIENT_FIXED]  # fmt: skip
    got = fix(bug, server, "y", "y", tests=["tests/test_units.py"])
    assert "2 of 3 runs pass; 2 gave this fix" in got.stdout, got.stdout
    assert got.returncode == 0


def test_among_fixes_as_agreed_the_smallest_change_wins(bug, server):
    """Both pass; the one that hides the wrong key with a default changes more."""
    masked = CLIENT_FIXED.replace('conf["retries"]', 'conf.get("retry", 3)')
    two_near(bug)
    server.replies = [masked, CLIENT_FIXED, "no"]
    got = fix(bug, server, "y", tests=["tests/test_client.py"])
    assert "2 of 3 runs pass; 1 gave this fix" in got.stdout, got.stdout
    assert 'conf["retries"]' in (bug / "src" / "client.py").read_text()


def test_the_task_carries_what_the_function_uses_and_the_names_near(bug, server):
    server.replies = [CLIENT_FIXED] * 3
    fix(bug, server, "n", tests=["tests/test_client.py"])
    text = server.sent[0]["messages"][0]["content"]
    assert "What it uses, for reading only:" in text
    assert 'src/config.py:1\nDEFAULTS = {"timeout": 30, "retries": 3}' in text
    assert "src/config.py:4\ndef load(overrides=None):" in text
    assert "There is no key 'retry'. The keys near it in this code: 'retries'." in text
    assert "'return'" not in text, "only string keys for a missing key"


def test_one_that_reads_what_is_there_beats_one_more_runs_agree_on(bug, server):
    two_near(bug)
    masked = CLIENT_FIXED.replace('conf["retries"]', 'conf.get("retry", 3)')
    server.replies = [masked, masked, CLIENT_FIXED]
    got = fix(bug, server, "y", tests=["tests/test_client.py"])
    assert "3 of 3 runs pass; 1 gave this fix" in got.stdout, got.stdout
    assert "note" not in got.stdout
    assert 'conf["retries"]' in (bug / "src" / "client.py").read_text()


def test_a_fix_that_passes_by_a_default_is_said(bug, server):
    two_near(bug)
    server.replies = [
        CLIENT_FIXED.replace('conf["retries"]', 'conf.get("retry", 3)')
    ] * 3
    got = fix(bug, server, "n", tests=["tests/test_client.py"])
    assert (
        "note   it still reads 'retry', which isn't there: it passes by a default"
        in got.stdout
    )


def test_one_near_key_code_fixes_it_and_asks_no_model(bug, server):
    (bug / "src" / "units.py").write_text(UNITS.replace("100", "1000"))
    got = fix(bug, server, "y", tests=["tests/test_client.py"])
    assert got.returncode == 0, got.stdout
    assert "code   'retry' to 'retries': passes" in got.stdout
    assert "no model was asked: code's own fix passes" in got.stdout
    assert "runs pass" not in got.stdout
    assert server.sent == []
    assert 'conf["retries"]' in (bug / "src" / "client.py").read_text()


def test_when_code_s_fix_fails_the_model_is_asked(bug, server):
    """units.py still wrong: the rename alone can't pass."""
    server.replies = [CLIENT_FIXED] * 3
    got = fix(bug, server, "n", tests=["tests/test_client.py"])
    assert "code   'retry' to 'retries': fails" in got.stdout, got.stdout
    # config.py is imported by no test, only through client.py: a change to it
    # is judged by the tests asked for, so None to False there fails, where it
    # once passed for want of a test; then the suspects' own runs
    assert "shape  None to False (64 human fixes): passes" not in got.stdout
    assert "task   load in src/config.py:4" in got.stdout
    assert len(server.sent) == 9, got.stdout


def test_more_than_one_near_name_is_left_to_the_model():
    import fix as fx

    failure = "E   KeyError: 'retry'"
    src = 'def f(c):\n    return c["retry"]\n'
    assert fx.renamed(failure, src, 'D = {"retries": 1, "retrys": 2}') == []
    assert fx.renamed(failure, src, 'D = {"retries": 1}') == [
        ("retry", "retries", 'def f(c):\n    return c["retries"]\n')
    ]
    assert fx.renamed(
        "E   NameError: name 'lenght' is not defined",
        "def f(x):\n    return lenght(x)\n",
        "len",
    ) == [("lenght", "len", "def f(x):\n    return len(x)\n")]
    # sympy-13480: of the names near, the one the function sets is meant
    src = (
        "def f(m):\n    cothm = coth(m)\n    if cotm is None:\n        return cot(m)\n"
    )
    assert fx.renamed(
        "E   NameError: name 'cotm' is not defined", src, "def coth(x): pass"
    ) == [("cotm", "cothm", src.replace("if cotm", "if cothm"))]


def test_the_same_fix_spaced_otherwise_counts_as_one(bug, server):
    spaced = UNITS_FIXED.replace("seconds * 1000", "seconds*1000")
    server.replies = [UNITS_FIXED, spaced, UNITS_FIXED]
    got = fix(bug, server, "y", tests=["tests/test_units.py"])
    assert "3 of 3 runs pass; 2 gave this fix" in got.stdout, got.stdout


def test_no_run_that_passes_changes_nothing(bug, server):
    wrong = "```python\ndef seconds_to_ms(seconds):\n    return seconds * 10\n```"
    server.replies = [wrong] * 3
    got = fix(bug, server, "y")
    assert got.returncode == 42
    assert "no run fixed seconds_to_ms; nothing was changed" in got.stdout
    assert "+++ b/src/units.py" not in got.stdout, "no failed try is offered"
    assert (bug / "src" / "units.py").read_text() == UNITS, "each try put back"


def test_an_answer_that_isnt_the_function(bug, server):
    server.replies = ["return seconds * 1000", "sure!", "```python\nx = 1\n```"]
    got = fix(bug, server)
    assert got.stdout.count("it didn't answer with seconds_to_ms") == 3
    assert (bug / "src" / "units.py").read_text() == UNITS


def test_an_answer_that_doesnt_compile_is_said(bug, server):
    server.replies = ["```python\ndef seconds_to_ms(seconds):\n    return = 1\n```"] * 3
    got = fix(bug, server)
    assert "run 1  src/units.py doesn't compile" in got.stdout
    assert (bug / "src" / "units.py").read_text() == UNITS


def test_your_no_changes_nothing(bug, server):
    server.replies = [UNITS_FIXED] * 3
    got = fix(bug, server, "n")
    assert got.returncode == 42 and "not changed" in got.stdout
    assert (bug / "src" / "units.py").read_text() == UNITS


def test_a_method_keeps_its_indent(tmp_path, server):
    r = tmp_path / "repo"
    r.mkdir()
    (r / "calc.py").write_text(
        "class Calc:\n    def double(self, x):\n        return x * 3\n"
    )
    (r / "test_calc.py").write_text(
        "from calc import Calc\n\n\ndef test_double():\n    assert Calc().double(2) == 4\n"
    )
    assert (
        rat(
            "start", "--box", tmp_path / "box", "--key", tmp_path / "key", "--mirror", r
        ).returncode
        == 0
    )
    server.replies = ["```python\ndef double(self, x):\n    return x * 2\n```"] * 3
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--url", server.url, "--model", "m", "--to", r],
        input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    assert got.returncode == 0, got.stdout
    assert (
        r / "calc.py"
    ).read_text() == "class Calc:\n    def double(self, x):\n        return x * 2\n"


def test_nothing_failing_asks_no_model(bug, server):
    (bug / "src" / "units.py").write_text(UNITS.replace("100", "1000"))
    got = fix(bug, server, tests=["tests/test_units.py"])
    assert got.returncode == 0 and "every test asked for passes" in got.stdout
    assert server.sent == []


@pytest.mark.parametrize("argv,said", [
    (["--url", "http://127.0.0.1:1/v1", "--model", "m"], "fix --box BOX"),
    (["--url", "http://example.com/v1", "--model", "m"], "is not on this machine"),
    (["--url", "http://127.0.0.1:1/v1", "--model", "m", "--runs", "0"], "fix --box BOX"),
    (["--url", "http://127.0.0.1:1/v1", "--model", "m", "nowhere.py"], "is not a file of"),
])  # fmt: skip
def test_what_is_refused_before_anything_is_sent(bug, argv, said):
    box = (
        []
        if argv[0] == "--url" and said == "fix --box BOX" and "--runs" not in argv
        else []
    )
    box = (
        ["--box", bug.parent / "box"]
        if said != "fix --box BOX" or "--runs" in argv
        else box
    )
    got = rat("fix", *box, "--to", bug, *argv)
    assert got.returncode == 2 and said in got.stderr, got.stderr


# ── --layered: a model run a layer at a time, through Willow's layered ─────


def test_layered_asks_through_the_add_on_once_a_task(tmp_path):
    """A stand-in plays the Python that has AirLLM: it is handed
    layered_chat.py, the pinned Willow, the model and its layers, and the
    chat on standard input."""
    r = tmp_path / "repo"
    r.mkdir()
    (r / "money.py").write_text("def cents(amount):\n    return round(amount * 10)\n")
    (r / "test_money.py").write_text(
        "from money import cents\n\n\ndef test_cents():\n    assert cents(2.5) == 250\n"
    )
    assert rat("start", "--box", tmp_path / "box", "--key", tmp_path / "key",
               "--mirror", r).returncode == 0  # fmt: skip
    model, layers, heard = (
        tmp_path / "Coder-7B",
        tmp_path / "layers",
        tmp_path / "heard.json",
    )
    model.mkdir()
    split(layers)
    stub = tmp_path / "airllm-python"
    stub.write_text(
        f"#!{sys.executable}\nimport json, sys\n"
        f"open({str(heard)!r}, 'w').write(json.dumps([sys.argv[1:], json.load(sys.stdin)]))\n"
        "print(json.dumps({'reply': '```python\\ndef cents(amount):\\n"
        "    return round(amount * 100)\\n```'}))\n"
    )
    stub.chmod(0o755)
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--layered", model, "--layers", layers, "--layered-python", stub, "--to", r,
         "--model-only"],
        input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    assert got.returncode == 0, got.stdout + got.stderr
    out = got.stdout
    assert "layered answers greedily, so one run, not 3" in out
    assert "rat fix in" in out and "Coder-7B (a layer at a time): 1 test fail" in out
    assert "run 1  passes" in out and "run 2" not in out
    assert "amount * 100" in (r / "money.py").read_text()
    argv, chat = json.loads(heard.read_text())
    assert argv[0].endswith("layered_chat.py") and argv[2:] == [
        str(model),
        str(layers),
        "--checked",
    ]
    assert (Path(argv[1]) / "adapters/deps/layered/layered.py").is_file(), (
        "the pinned Willow"
    )
    assert chat[0]["role"] == "user" and "THIS IS YOUR TASK" in chat[0]["content"]


def test_half_a_model_or_none_is_refused(tmp_path):
    base = [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path]
    for more in ([], ["--url", "http://127.0.0.1:1/v1"],
                 ["--layered", tmp_path, "--layers", tmp_path],
                 ["--url", "http://127.0.0.1:1/v1", "--model", "m", "--layered", tmp_path]):  # fmt: skip
        got = subprocess.run([*base, *more], capture_output=True, text=True, cwd=ROOT)
        assert got.returncode == 2 and "--layered MODEL" in got.stderr, more


def split(layers: Path) -> Path:
    """A split as layered's split leaves one: a layer file and the list of
    every file with its SHA-256."""
    import hashlib

    (layers / "splitted_model").mkdir(parents=True)
    (layers / "splitted_model" / "model.layers.0.safetensors").write_bytes(b"layer")
    digest = hashlib.sha256(b"layer").hexdigest()
    (layers / "layered.json").write_text(json.dumps(
        {"model": "m", "files": {"splitted_model/model.layers.0.safetensors": digest}}))  # fmt: skip
    return layers


def stand_in_layered(tmp_path, reply: str) -> tuple[Path, Path]:
    """A stand-in for the Python that has AirLLM: it keeps what it heard."""
    heard, stub = tmp_path / "heard.json", tmp_path / "airllm-python"
    stub.write_text(
        f"#!{sys.executable}\nimport json, sys\n"
        f"open({str(heard)!r}, 'w').write(json.dumps([sys.argv[1:], json.load(sys.stdin)]))\n"
        f"print(json.dumps({{'reply': {reply!r}}}))\n"
    )
    stub.chmod(0o755)
    return stub, heard


def money(tmp_path) -> Path:
    r = tmp_path / "repo"
    r.mkdir()
    (r / "money.py").write_text("def cents(amount):\n    return round(amount * 10)\n")
    (r / "test_money.py").write_text(
        "from money import cents\n\n\ndef test_cents():\n    assert cents(2.5) == 250\n"
    )
    assert rat("start", "--box", tmp_path / "box", "--key", tmp_path / "key",
               "--mirror", r).returncode == 0  # fmt: skip
    return r


RIGHT = "```python\ndef cents(amount):\n    return round(amount * 100)\n```"
WRONG = "```python\ndef cents(amount):\n    return round(amount * 1)\n```"


def ladder(tmp_path, server, stub) -> subprocess.CompletedProcess:
    (tmp_path / "Coder-7B").mkdir(exist_ok=True)
    if not (tmp_path / "layers").exists():
        split(tmp_path / "layers")
    return subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--url", server.url, "--model", "small", "--layered", tmp_path / "Coder-7B",
         "--layers", tmp_path / "layers", "--layered-python", stub,
         "--to", tmp_path / "repo", "--model-only"],
        input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip


def test_the_ladder_climbs_only_when_no_run_of_the_small_model_fixes_it(
    tmp_path, server
):
    r = money(tmp_path)
    stub, heard = stand_in_layered(tmp_path, RIGHT)
    server.replies = [WRONG] * 3
    got = ladder(tmp_path, server, stub)
    assert got.returncode == 0, got.stdout + got.stderr
    out = got.stdout
    assert "rat fix in" in out and "small: 1 test fail" in out
    assert (
        "climb  no run of small fixed cents; Coder-7B (a layer at a time) next" in out
    )
    assert out.count("  run 1  ") == 2 and out.count("  run 3  ") == 1, "3 small, 1 big"
    assert "1 of 4 runs pass; 1 gave this fix" in out
    assert "amount * 100" in (r / "money.py").read_text()
    assert len(server.sent) == 3 and heard.is_file()


def test_the_ladder_never_climbs_past_a_fix(tmp_path, server):
    r = money(tmp_path)
    stub, heard = stand_in_layered(tmp_path, RIGHT)
    server.replies = [RIGHT] * 3
    got = ladder(tmp_path, server, stub)
    assert got.returncode == 0, got.stdout + got.stderr
    assert "  climb  " not in got.stdout and not heard.exists(), (
        "the big one, never asked"
    )
    assert "amount * 100" in (r / "money.py").read_text()


def test_layered_chat_refuses_a_split_that_isnt_whole(tmp_path):
    import willow_pin

    got = subprocess.run(
        [sys.executable, str(ROOT / "layered_chat.py"), str(willow_pin.default_root()),
         str(tmp_path), str(tmp_path)],
        input="[]", capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert got.returncode == 42 and "has no layered.json: split it first" in got.stderr
    got = subprocess.run([sys.executable, str(ROOT / "layered_chat.py")], capture_output=True,
                         text=True)  # fmt: skip
    assert got.returncode == 2 and "layered_chat.py" in got.stderr


def test_when_no_try_fixes_what_the_trail_points_at_the_suspects_are_next(
    tmp_path, server
):
    r = tmp_path / "repo"
    r.mkdir()
    (r / "money.py").write_text(
        "def rate():\n    return 10\n\n\n"
        "def cents(amount, get):\n    r = get()\n    if r != 100:\n"
        "        raise ValueError('bad rate')\n    return round(amount * r)\n\n\n"
        "def label(amount):\n    return f'${amount:.2f}'\n"
    )
    (r / "test_money.py").write_text(
        "from money import cents, label, rate\n\n\ndef test_cents():\n    assert cents(2.5, rate) == 250\n\n\n"
        "def test_label():\n    assert label(2.5) == '$2.50'\n"
    )
    assert rat("start", "--box", tmp_path / "box", "--key", tmp_path / "key",
               "--mirror", r).returncode == 0  # fmt: skip
    same = (
        "```python\ndef cents(amount, get):\n    r = get()\n    if r != 100:\n"
        "        raise ValueError('bad rate')\n    return round(amount * r)\n```"
    )
    server.replies = [same] * 3 + ["```python\ndef rate():\n    return 100\n```"] * 3
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--url", server.url, "--model", "m", "--to", r, "--model-only"],
        input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    assert got.returncode == 0, got.stdout + got.stderr
    out = got.stdout
    assert "task   cents in money.py:5" in out and "no run fixed cents" in out
    assert "down   " not in out, "a call through a parameter names nothing"
    assert (
        "trail  no try fixed what it points at; the suspects, by the tests that ran them:"
        in out
    )
    assert "1.00  rate in money.py:1" in out
    assert "task   rate in money.py:1" in out
    assert "return 100" in (r / "money.py").read_text()
    assert len(server.sent) == 6


def test_a_split_that_doesnt_hold_is_never_asked(tmp_path, server):
    money(tmp_path)
    stub, heard = stand_in_layered(tmp_path, RIGHT)
    server.replies = [WRONG] * 3
    (tmp_path / "Coder-7B").mkdir()
    layers = split(tmp_path / "layers")
    (layers / "splitted_model" / "model.layers.0.safetensors").write_bytes(b"changed")
    got = ladder(tmp_path, server, stub)
    assert got.returncode == 42
    assert (
        "the model didn't answer: Coder-7B (a layer at a time) (OSError)" in got.stdout
    )
    assert not heard.exists(), "held before it is asked"


def test_layered_chat_stops_at_the_closing_fence():
    import layered_chat

    assert not layered_chat.closed("```python\ndef f():\n    return 1\n")
    assert layered_chat.closed("```python\ndef f():\n    return 1\n```")


def test_a_bad_value_set_in_a_constructor_is_found_by_the_sweep(tmp_path, server):
    """The None set in __init__ fails in bump, which the trail names; three
    functions only the failing test ran outrank __init__, which the passing
    test ran too. The sweep tries the starter shapes on all of them before a
    model is asked of any, and None to 0 in __init__ passes."""
    r = tmp_path / "repo"
    r.mkdir()
    (r / "count.py").write_text(
        "class Counter:\n    def __init__(self):\n        self.n = None\n\n\n"
        "def one():\n    return 1\n\n\ndef two():\n    return one() + 1\n\n\n"
        "def three():\n    return two() + 1\n\n\ndef bump(c):\n    return c.n + three()\n"
    )
    (r / "test_count.py").write_text(
        "from count import Counter, bump\n\n\ndef test_bump():\n    assert bump(Counter()) == 3\n\n\n"
        "def test_made():\n    assert Counter() is not None\n"
    )
    assert rat("start", "--box", tmp_path / "box", "--key", tmp_path / "key",
               "--mirror", r).returncode == 0  # fmt: skip
    same = "```python\ndef bump(c):\n    return c.n + three()\n```"
    server.replies = [same] * 3
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--url", server.url, "--model", "m", "--to", r],
        input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    assert got.returncode == 0, got.stdout + got.stderr
    out = got.stdout
    assert "task   bump in count.py:18" in out and "no run fixed bump" in out
    assert "sweep  the fixes no model is needed for, on 4 suspects first" in out
    assert "task   __init__ in count.py:2" in out
    # None to False comes first (64 human fixes to 46) and passes too
    assert "self.n = None" not in (r / "count.py").read_text()
    assert "shape  None to False (64 human fixes): passes" in out
    assert len(server.sent) == 3, "only bump's runs: the sweep asked no model"


def test_a_suspect_s_try_runs_the_first_failing_test_first(tmp_path):
    """sched: no trail places it, so the suspects do, and each try at them
    runs the whole slow file unless the first failure is its own test."""
    r = tmp_path / "repo"
    r.mkdir()
    (r / "count.py").write_text(
        "class Counter:\n    def __init__(self):\n        self.n = None\n\n\n"
        "def one():\n    return 1\n\n\ndef two():\n    return one() + 1\n\n\n"
        "def three():\n    return two() + 1\n\n\ndef bump(c):\n    return c.n + three()\n"
    )
    log = tmp_path / "ran.txt"
    (r / "test_count.py").write_text(
        "from count import Counter, bump\n\n\ndef test_bump():\n    assert bump(Counter()) == 3\n\n\n"
        f"def test_made():\n    open({str(log)!r}, 'a').write('ran\\n')\n    assert Counter() is not None\n"
    )
    assert rat("start", "--box", tmp_path / "box", "--key", tmp_path / "key",
               "--mirror", r).returncode == 0  # fmt: skip
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--to", r, "--code-only"],
        input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    assert got.returncode == 0, got.stdout + got.stderr
    assert "task   __init__ in count.py:2" in got.stdout
    tries = got.stdout.count("  shape  ")
    runs = len(log.read_text().splitlines())
    assert runs <= 5 < tries, (runs, tries)


def test_two_constructors_of_one_name_are_two_suspects(tmp_path, server):
    """Box.__init__, which only the failing test ran, outranks
    Counter.__init__, whose None is the bug, and so do four others: the
    sweep reaches the sixth function (bump, the first, is the trail's), and trying the first __init__ doesn't
    count as trying the second."""
    r = tmp_path / "repo"
    r.mkdir()
    (r / "count.py").write_text(
        "class Box:\n    def __init__(self):\n        self.k = 1\n\n\n"
        "class Counter:\n    def __init__(self):\n        self.n = None\n\n\n"
        "def one():\n    return 1\n\n\ndef two():\n    return one() + 1\n\n\n"
        "def three():\n    return two() + 1\n\n\n"
        "def bump(c):\n    return three() + Box().k + c.n\n"
    )
    (r / "test_count.py").write_text(
        "from count import Counter, bump\n\n\ndef test_bump():\n    assert bump(Counter()) == 4\n\n\n"
        "def test_made():\n    assert Counter() is not None\n"
    )
    assert rat("start", "--box", tmp_path / "box", "--key", tmp_path / "key",
               "--mirror", r).returncode == 0  # fmt: skip
    same = "```python\ndef bump(c):\n    return three() + Box().k + c.n\n```"
    server.replies = [same] * 3
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--url", server.url, "--model", "m", "--to", r],
        input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    assert got.returncode == 0, got.stdout + got.stderr
    out = got.stdout
    assert "sweep  the fixes no model is needed for, on 5 suspects first" in out
    assert "task   __init__ in count.py:2" in out
    assert "task   __init__ in count.py:7" in out
    assert "self.n = None" not in (r / "count.py").read_text()
    assert len(server.sent) == 3, "only bump's runs: the sweep asked no model"


def test_a_shape_is_tried_first_nearest_the_failing_line(tmp_path, server):
    """`and` twice in one function, the second the bug, and the failure
    raised two lines below it: `and to or` there is the first tried."""
    r = tmp_path / "repo"
    r.mkdir()
    (r / "gate.py").write_text(
        "def gate(a, b, c, d):\n    if a and b:\n        return 1\n"
        + "    x = 1\n" * 6
        + "    if c and d:\n        return 2\n    raise ValueError(x)\n"
    )
    (r / "test_gate.py").write_text(
        "from gate import gate\n\n\ndef test_gate():\n    assert gate(0, 0, 1, 0) == 2\n"
    )
    assert rat("start", "--box", tmp_path / "box", "--key", tmp_path / "key",
               "--mirror", r).returncode == 0  # fmt: skip
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--url", server.url, "--model", "m", "--to", r],
        input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    assert got.returncode == 0, got.stdout + got.stderr
    assert "shape  and to or (32 human fixes): passes" in got.stdout, got.stdout
    assert "shape  and to or (32 human fixes): fails" not in got.stdout
    assert "if c or d:" in (r / "gate.py").read_text()
    assert not server.sent


def test_a_test_that_never_ends_fails_and_says_where_it_is_stuck(tmp_path, monkeypatch):
    """A run that names no failing test, since it never ended, is one
    failure, and faulthandler's stack puts it in the function that loops."""
    import fix
    from types import SimpleNamespace

    r = tmp_path / "repo"
    r.mkdir()
    (r / "spin.py").write_text(
        "def decode(s):\n    i, out = 0, ''\n    while i < len(s):\n"
        "        out += s[i]\n        i = i + 0\n    return out\n"
    )
    (r / "test_spin.py").write_text(
        "from spin import decode\n\n\ndef test_decode():\n    assert decode('ab') == 'ab'\n"
    )
    monkeypatch.setattr(fix, "STUCK", 2)
    f = fix.Fix.__new__(fix.Fix)
    f.s = SimpleNamespace(python=sys.executable, repo=r, say=print, cap={})
    f.tests = ["test_spin.py"]
    f.hung, f.ended, f.limit = False, 0.0, None
    f.checks = lambda rel: (
        False,
        f"{rel} failed:\nthe tests ran past 120 seconds and were stopped",
    )
    n, said = f.failing()
    assert n == 1
    import re

    assert re.search(r"^spin\.py:[345]: in decode$", said, re.M), said
    ts = fix.targets(r, said)
    assert [t.name for t in ts] == ["decode"]
    # each try from here is given HUNG_LIMIT, not hook-checks' 120 seconds
    assert f.limit == fix.HUNG_LIMIT
    sent = []
    f.s.root, f.s.rt = (
        r,
        SimpleNamespace(
            willow=lambda *a, **k: (
                sent.append(a) or SimpleNamespace(returncode=0, stdout="")
            )
        ),
    )
    fix.Fix.checks(f, "spin.py")
    assert sent[0][sent[0].index("--timeout") + 1] == str(fix.HUNG_LIMIT)
    # that run ended at once: the next try's limit is HUNG_FLOOR, and a run
    # that ran past it again doesn't lengthen it
    assert f.limit == fix.HUNG_FLOOR
    f.s.rt = SimpleNamespace(willow=lambda *a, **k: (
        sent.append(a) or SimpleNamespace(returncode=1, stdout="the tests ran past 5 seconds")))  # fmt: skip
    fix.Fix.checks(f, "spin.py")
    assert sent[-1][sent[-1].index("--timeout") + 1] == str(fix.HUNG_FLOOR)
    assert f.limit == fix.HUNG_FLOOR
    # a run that failed for another reason, naming no test, still counts one
    f.checks = lambda rel: (False, "conftest.py doesn't import")
    assert f.failing() == (1, "conftest.py doesn't import")


def test_a_try_the_same_size_in_the_same_second_is_tested_as_itself(tmp_path):
    """base64: `and to or`, then `- 1 to 0`, each one character shorter, in
    one second: Python ran the compiled copy of the first, and the right fix
    failed."""
    import fix as fixpy

    m = tmp_path / "m.py"
    run = [sys.executable, "-c", "import m; print(m.f())"]
    fixpy.written(m, "def f():\n    return 1\n")
    assert (
        subprocess.run(run, cwd=tmp_path, capture_output=True, text=True).stdout
        == "1\n"
    )
    st = m.stat()
    fixpy.written(m, "def f():\n    return 2\n")
    os.utime(m, ns=(st.st_atime_ns, st.st_mtime_ns))  # the same second, for sure
    assert (
        subprocess.run(run, cwd=tmp_path, capture_output=True, text=True).stdout
        == "2\n"
    )


def test_spawned_takes_only_a_module_a_process_is_started_with(tmp_path):
    """review: '.py' alone crashed it, and a file a test only reads was
    taken for one it runs."""
    import fix as fixpy

    r = tmp_path
    (r / "setup.py").write_text("def main():\n    pass\n")
    (r / "tool.py").write_text(
        "def main():\n    pass\n\n\nif __name__ == '__main__':\n    main()\n"
    )
    (r / "test_t.py").write_text(
        "import subprocess, sys\n\n\ndef test_t():\n"
        "    assert all(f.endswith('.py') for f in ['a.py'])\n"
        "    open('setup.py').read()\n"
        "    subprocess.run([sys.executable, 'tool.py'])\n    assert 0\n"
    )
    said = "____ test_t ____\nE   assert 0\nFAILED test_t.py::test_t - assert 0\n"
    got = fixpy.spawned(r, said)
    assert [(t.rel, t.name) for t in got] == [("tool.py", "main")]


def test_own_keeps_a_parameter_s_dots():
    import fix as fixpy

    assert fixpy.own("t.py::C::test_x[1.5]", "C.test_x[1.5]")
    assert fixpy.own("t.py::test_x", "test_x")
    assert not fixpy.own("t.py::test_xy", "test_x")


def test_a_suspect_s_try_that_fixes_another_failing_test_is_judged_by_the_file(
    tmp_path,
):
    """review: two bugs, two failing tests; a suspect's right fix makes
    test_b pass and leaves test_a failing. Run first, test_a still fails,
    so only the whole file says it fixed one and broke nothing."""
    from types import SimpleNamespace

    import fix as fixpy

    (tmp_path / "g.py").write_text("def g():\n    return 1\n")
    f = fixpy.Fix.__new__(fixpy.Fix)
    import runtime

    f.s = SimpleNamespace(repo=tmp_path, box=tmp_path / "box", rt=runtime)
    f.tried_before, f.around, f.hung = {}, {}, False
    f.base = {"t.py::test_a", "t.py::test_b"}
    asked = []

    ran = "g.py compiles; 1 test file reaches it (t.py), and failed:\n"

    def judged(rel, first=None):
        asked.append(first)
        if first:  # the failing tests alone: test_b passes now
            return False, ran + "FAILED t.py::test_a - assert 0"
        return False, ran + "FAILED t.py::test_a - assert 0"

    f.judged = judged
    fn = fixpy.defs(tmp_path / "g.py")[0]
    t = fixpy.Target(tmp_path, tmp_path / "g.py", fn, "E   assert 0")
    ok, _, left = f.tested(t, "def g():\n    return 2\n")
    assert ok and left == 1
    assert asked == [["t.py::test_a", "t.py::test_b"], None]
    # every test that failed before still fails: no second run
    asked.clear()
    f.judged = lambda rel, first=None: (
        asked.append(first),
        (False, ran + "FAILED t.py::test_a - x\nFAILED t.py::test_b - x"),
    )[1]
    ok, _, _ = f.tested(t, "def g():\n    return 3\n")
    assert not ok and asked == [["t.py::test_a", "t.py::test_b"]]


def test_a_try_s_tests_are_given_ten_times_the_first_run_s_time(monkeypatch):
    """sched: its tests take a tenth of a second, and a try that made them
    hang waited out hook-checks' two minutes."""
    import time as clock
    from types import SimpleNamespace

    import fix as fixpy

    f = fixpy.Fix.__new__(fixpy.Fix)
    f.s, f.tests, f.limit, f.hung = SimpleNamespace(), ["t.py"], None, False
    f.checks = lambda rel: (clock.sleep(0.2), (False, "FAILED t.py::test_a - x"))[1]
    f.failing()
    assert f.limit == fixpy.FLOOR, "never less than FLOOR"
    monkeypatch.setattr(fixpy, "TIMES", 100)
    f.failing()
    assert 20 <= f.limit < 40
    monkeypatch.setattr(fixpy, "TIMES", 10_000)
    f.failing()
    assert f.limit == fixpy.CEILING, "never more than hook-checks' own"


def test_code_s_own_tries_on_one_function_stop_at_their_time(monkeypatch):
    """2026-12-27: sympy-14817's sweep tried 60 swaps of parse_expr's
    arguments, each a run of test_pretty, and the 7B was never asked before
    the sitting's 40 minutes were out. None of 2278 such tries across the
    studies and their check runs fixed a task."""
    import time as clock
    from types import SimpleNamespace

    import fix as fixpy

    said = []
    f = fixpy.Fix.__new__(fixpy.Fix)
    f.s, f.recalled = SimpleNamespace(say=said.append), False
    f.tested = lambda t, code: (clock.sleep(0.05), (False, "", 1))[1]
    tries = [(f"edit   `a` to `b{i}`", f"code {i}") for i in range(40)]
    monkeypatch.setattr(fixpy, "CODE_SECONDS", 0.3)
    assert f.stage(None, tries, clock.monotonic() + fixpy.CODE_SECONDS) == []
    assert 3 <= len(said) < 12 and f.cut, said
    said.clear()
    assert f.stage(None, tries[:5]) == [] and len(said) == 5, "no time given, no cap"
    assert not f.cut


def test_a_wrong_value_from_a_function_that_returned_is_found_down_the_graph(tmp_path):
    """The traceback lands in pad, which raised; the bug is in size, which
    pad called and which had returned: no frame shows it. call-graph does."""
    r = tmp_path / "repo"
    r.mkdir()
    (r / "text.py").write_text(
        "def pad(s, n):\n    w = size(s)\n    if w > n:\n"
        "        raise ValueError('too wide')\n    return s + ' ' * (n - w)\n\n\n"
        "def size(s):\n    return len(s) * 2\n"
    )
    (r / "test_text.py").write_text(
        "from text import pad\n\n\ndef test_pad():\n    assert pad('ab', 3) == 'ab '\n"
    )
    assert rat("start", "--box", tmp_path / "box", "--key", tmp_path / "key",
               "--mirror", r).returncode == 0  # fmt: skip
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--to", r, "--code-only"],
        input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    assert "down   no try fixed pad; pad calls size" in got.stdout, (
        got.stdout + got.stderr
    )
    assert (
        "return len(s) * 1" in (r / "text.py").read_text()
        or "return len(s)\n" in (r / "text.py").read_text()
    ), got.stdout
    assert "suspects" not in got.stdout, "found before the suspects are run"


def test_a_one_token_change_no_shape_has_is_tried_with_no_model(tmp_path):
    """colorsys' `4.0+gc-rc`, planted as `-`: `- to +` was made 12 times,
    too few for a starter shape, and a 3B model never wrote it."""
    r = tmp_path / "repo"
    r.mkdir()
    (r / "hue.py").write_text(
        "def hue(r, g, b):\n    if r > g:\n        return 2.0 * r - g\n"
        "    return 4.0 - g - r\n"
    )
    (r / "test_hue.py").write_text(
        "from hue import hue\n\n\ndef test_hue():\n    assert hue(1, 2, 3) == 5.0\n"
        "    assert hue(3, 2, 1) == 4.0\n"
    )
    assert rat("start", "--box", tmp_path / "box", "--key", tmp_path / "key",
               "--mirror", r).returncode == 0  # fmt: skip
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--to", r, "--code-only"],
        input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    assert got.returncode == 0, got.stdout + got.stderr
    assert "swap   `return 4.0 - g - r` to `return 4.0 + g - r`: passes" in got.stdout
    assert "no model was asked: a one-token change passes" in got.stdout
    assert "return 4.0 + g - r" in (r / "hue.py").read_text()


def test_a_change_of_one_statement_is_each_kind_and_compiles():
    import fix as fx

    code = "def area(self, pad, q):\n    return max(self.w, pad) * f(q, pad)\n"
    got = [b for _, b, _ in fx.edits(code, ["h", "w"])]
    assert got[:4] == ["return max(pad, self.w) * f(q, pad)",
                       "return max(self.w, pad) * f(pad, q)",
                       "return min(self.w, pad) * f(q, pad)",
                       "return max(self.h, pad) * f(q, pad)"]  # fmt: skip
    assert "return max(self.w, q) * f(q, pad)" in got
    assert len(got) == 7, "self is no local name: self for pad, pad for self, are none"
    assert fx.edits("x = 1\n") == [] and fx.edits("def f(:\n") == []


def test_two_swapped_arguments_are_swapped_back_with_no_model(tmp_path):
    """`elapsed(then, now)` with its arguments swapped, as fractions'
    `a._richcmp(b, operator.le)` was planted: no token's change puts it back."""
    r = tmp_path / "repo"
    r.mkdir()
    (r / "span.py").write_text(
        "def elapsed(start, end):\n    return end - start\n\n\n"
        "def ago(now, then):\n    return elapsed(now, then)\n"
    )
    (r / "test_span.py").write_text(
        "from span import ago\n\n\ndef test_ago():\n    assert ago(5, 2) == 3\n"
    )
    assert rat("start", "--box", tmp_path / "box", "--key", tmp_path / "key",
               "--mirror", r).returncode == 0  # fmt: skip
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--to", r, "--code-only"],
        input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    assert got.returncode == 0, got.stdout + got.stderr
    assert "no model was asked: a change of one statement passes" in got.stdout, (
        got.stdout
    )
    assert "return elapsed(then, now)" in (r / "span.py").read_text()


def test_a_model_fix_is_trimmed_to_what_the_tests_need(tmp_path, server):
    r = tmp_path / "repo"
    r.mkdir()
    (r / "base.py").write_text(
        "import string\n\n\n"
        "def to_base(num, b):\n"
        '    """num in base b."""\n'
        "    result = ''\n"
        "    alphabet = string.digits + string.ascii_uppercase\n"
        "    while num > 0:\n"
        "        i = num % b\n"
        "        num = num // b\n"
        "        result = result + alphabet[i]\n"
        "    return result\n"
    )
    (r / "test_base.py").write_text(
        "from base import to_base\n\n\n"
        "def test_to_base():\n    assert to_base(31, 16) == '1F'\n"
    )
    assert (
        rat(
            "start", "--box", tmp_path / "box", "--key", tmp_path / "key", "--mirror", r
        ).returncode
        == 0
    )
    noisy = (
        "```python\nimport string\n\n"
        "def to_base(num, b):\n"
        '    """num in base b,\n    as a string."""\n'
        "    if b < 2:\n        raise ValueError('base')\n"
        "    result = ''\n"
        "    alphabet = string.digits + string.ascii_uppercase\n"
        "    while num > 0:\n"
        "        i = num % b\n"
        "        num = num // b\n"
        "        result = alphabet[i] + result  # prepend, not append\n"
        "    return result\n```"
    )
    server.replies = [noisy] * 3
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--url", server.url, "--model", "m", "--to", r, "--model-only"],
        input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    assert got.returncode == 0, got.stdout
    assert "trim   took out 1 comment it added and " in got.stdout
    text = (r / "base.py").read_text()
    assert "result = alphabet[i] + result\n" in text, "the fix stays"
    assert text.count("import string") == 1
    assert "ValueError" not in text and "as a string" not in text and "#" not in text


def test_a_line_setting_a_name_nothing_reads_is_trimmed(tmp_path, server):
    """lcs_length: the model's fix sets a name it never reads, beside the
    change the tests need, where undoing the piece undoes the fix too."""
    r = tmp_path / "repo"
    r.mkdir()
    (r / "base.py").write_text(
        "def digits(num):\n    out = []\n    while num > 0:\n"
        "        out.append(num % 10)\n        num = num // 10\n    return out\n"
    )
    (r / "test_base.py").write_text(
        "from base import digits\n\n\n"
        "def test_digits():\n    assert digits(123) == [1, 2, 3]\n"
    )
    got = rat(
        "start", "--box", tmp_path / "box", "--key", tmp_path / "key", "--mirror", r
    )
    assert got.returncode == 0, got.stderr
    server.replies = [
        "```python\ndef digits(num):\n    out = []\n    while num > 0:\n"
        "        out.insert(0, num % 10)\n        last = num\n"
        "        num = num // 10\n    return out\n```"
    ] * 3
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--url", server.url, "--model", "m", "--to", r, "--model-only"],
        input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    assert got.returncode == 0, got.stdout
    assert "1 line setting a name nothing reads" in got.stdout
    text = (r / "base.py").read_text()
    assert "out.insert(0, num % 10)" in text and "last" not in text
    assert "loose  it leaves" not in got.stdout, "said of the fix shown, not the answer"


def digits_repo(tmp_path) -> Path:
    r = tmp_path / "repo"
    r.mkdir()
    (r / "base.py").write_text(
        "def digits(num):\n    out = []\n    while num > 0:\n"
        "        out.append(num % 10)\n        num = num // 10\n    return out\n"
    )
    (r / "test_base.py").write_text(
        "from base import digits\n\n\n"
        "def test_digits():\n    assert digits(123) == [1, 2, 3]\n"
    )
    got = rat(
        "start", "--box", tmp_path / "box", "--key", tmp_path / "key", "--mirror", r
    )
    assert got.returncode == 0, got.stderr
    return r


def model_fix(tmp_path, server, r, *replies) -> subprocess.CompletedProcess:
    server.replies = [f"```python\n{x}```" for x in replies]
    return subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--url", server.url, "--model", "m", "--to", r, "--model-only"],
        input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip


SHORT = "def digits(num):\n    return [int(c) for c in str(num)]\n"


def test_a_fix_that_sets_a_name_it_never_reads_ranks_after_one_that_doesnt(
    tmp_path, server
):
    r = digits_repo(tmp_path)
    dirty = ("def digits(num):\n    out = []\n    while num > 0:\n"
             "        out.insert(0, num % 10)\n        last = num\n"
             "        num = num // 10\n    return out\n")  # fmt: skip
    clean = ("def digits(num):\n    out = []\n    while num > 0:\n"
             "        out = [num % 10] + out\n        num = num // 10\n    return out\n")  # fmt: skip
    got = model_fix(tmp_path, server, r, dirty, dirty, clean)
    assert got.returncode == 0, got.stdout
    assert "3 of 3 runs pass; 1 gave this fix" in got.stdout
    assert "out = [num % 10] + out" in (r / "base.py").read_text()


def test_a_rewrite_is_asked_for_once_more_as_the_least_change(tmp_path, server):
    r = digits_repo(tmp_path)
    small = ("def digits(num):\n    out = []\n    while num > 0:\n"
             "        out.insert(0, num % 10)\n        num = num // 10\n    return out\n")  # fmt: skip
    got = model_fix(tmp_path, server, r, SHORT, SHORT, SHORT, small)
    assert got.returncode == 0, got.stdout
    assert "least  asked once more: 1 line changed in place of " in got.stdout
    text = (r / "base.py").read_text()
    assert "out.insert(0, num % 10)" in text and "str(num)" not in text


def test_a_least_change_that_fails_leaves_the_rewrite(tmp_path, server):
    r = digits_repo(tmp_path)
    got = model_fix(tmp_path, server, r, SHORT, SHORT, SHORT,
                    "def digits(num):\n    out = []\n    while num > 0:\n"
                    "        out.append(num % 9)\n        num = num // 10\n    return out\n")  # fmt: skip
    assert got.returncode == 0, got.stdout
    assert "fails; the " in got.stdout and "-line rewrite stays" in got.stdout
    assert "str(num)" in (r / "base.py").read_text()


def test_trimming_takes_out_added_comments_and_undoes_one_change():
    import fix as fx

    before = "def f(x):\n    # kept\n    return x  # kept too\n"
    after = "def f(x):\n    # kept\n    # new\n    return x + 1  # kept too\n"
    out, n = fx.uncommented(before, after)
    assert (out, n) == ("def f(x):\n    # kept\n    return x + 1  # kept too\n", 1)
    out, n = fx.uncommented(before, "def f(x):\n    return x + 1  # why\n")
    assert (out, n) == ("def f(x):\n    return x + 1\n", 1)
    import difflib

    b, a = "a\nb\nc\n", "z\nb\nc\nd\n"
    ops = difflib.SequenceMatcher(
        None, b.splitlines(True), a.splitlines(True)
    ).get_opcodes()
    changes = [k for k, o in enumerate(ops) if o[0] != "equal"]
    assert fx.undone(b, a, ops, {changes[0]}) == "a\nb\nc\nd\n"
    assert fx.undone(b, a, ops, {changes[1]}) == "z\nb\nc\n"


def test_a_block_added_after_a_blank_line_is_a_piece_of_its_own():
    import fix as fx

    before = "def f(d):\n    for k in d:\n        d[k] = 0\n\n    return d\n"
    after = (
        "def f(d):\n    for k in d:\n        d[k] = 1\n\n"
        "    for k in d:\n        assert d[k]\n\n    return d\n"
    )
    ops = fx.pieces(before, after)
    changes = [k for k, o in enumerate(ops) if o[0] != "equal"]
    assert len(changes) == 2
    assert fx.undone(before, after, ops, {changes[1]}) == (
        "def f(d):\n    for k in d:\n        d[k] = 1\n\n    return d\n"
    )
    assert fx.undone(before, after, ops, set(changes)) == before


def over(tmp_path, *cases) -> subprocess.CompletedProcess:
    """`over` with its comparison turned round, fixed by code only, tested
    on CASES: (x, hi, what over gives)."""
    r = tmp_path / "repo"
    r.mkdir()
    (r / "bound.py").write_text("def over(x, hi):\n    return x < hi\n")
    (r / "test_bound.py").write_text(
        "from bound import over\n\n\ndef test_over():\n"
        + "".join(f"    assert over({x}, {hi}) is {want}\n" for x, hi, want in cases)
    )
    got = rat(
        "start", "--box", tmp_path / "box", "--key", tmp_path / "key", "--mirror", r
    )
    assert got.returncode == 0, got.stderr
    return subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--to", r, "--code-only"],
        input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip


def test_tests_that_dont_decide_the_fixed_line_are_said(tmp_path):
    got = over(tmp_path, (5, 3, True))
    assert got.returncode == 0, got.stdout + got.stderr
    assert "loose  the tests don't decide this line: " in got.stdout
    assert "passing them doesn't say it's right" in got.stdout


def test_tests_that_decide_it_say_nothing_loose(tmp_path):
    got = over(tmp_path, (5, 3, True), (3, 3, False), (1, 3, False))
    assert got.returncode == 0, got.stdout + got.stderr
    assert "x > hi" in (tmp_path / "repo" / "bound.py").read_text()
    assert "loose" not in got.stdout


def test_a_name_a_change_stops_reading_is_said(tmp_path):
    import fix

    p = tmp_path / "walk.py"
    p.write_text(
        "def reach(node, goal):\n    return any(see(n, goal) for n in node.next)\n"
    )
    t = fix.Target(tmp_path, p, fix.defs(p)[0], "")
    wrong = (
        "def reach(node, goal):\n    return any(see(goal, goal) for n in node.next)\n"
    )
    assert fix.Fix.unread(None, t, wrong) == ["n"]
    right = "def reach(node, goal):\n    return all(see(n, goal) for n in node.next)\n"
    assert fix.Fix.unread(None, t, right) == []


def test_suspects_arent_asked_once_the_tests_hang(tmp_path):
    """suspects runs every test to its end; with one that never ends it
    would wait out its own limit and give nothing, so it isn't run."""
    from types import SimpleNamespace

    import fix

    said, ran = [], []
    f = fix.Fix.__new__(fix.Fix)
    f.s = SimpleNamespace(
        python=sys.executable,
        repo=tmp_path,
        root=tmp_path,
        say=said.append,
        rt=SimpleNamespace(willow=lambda *a, **k: ran.append(a)),
    )
    f.tests, f.hung = ["test_spin.py"], True
    assert f.suspected("test_spin.py failed", set()) == []
    assert ran == [], "suspects never run"
    assert said == [
        "  suspects not asked: the tests hang, so their run would never end"
    ]


def test_a_try_is_judged_by_the_task_s_whole_test_file_when_it_imports_another(
    tmp_path,
):
    """sympy-24213: the task's test file reaches the function only through
    another module, so the tests run for the function's file left the rest
    of the task's file out; a try that fixed the task's test and broke its
    neighbour was kept. The whole of the task's file decides it."""
    r = tmp_path / "repo"
    r.mkdir()
    (r / "core.py").write_text(
        "def lo(a, b):\n    if not a < b:\n        raise ValueError(a)\n    return True\n"
    )
    (r / "api.py").write_text(
        "from core import lo\n\n\ndef check(a, b):\n    return lo(a, b)\n"
    )
    (r / "test_core.py").write_text(
        "from core import lo\n\n\ndef test_lo():\n    assert lo(1, 2)\n"
    )
    (r / "test_api.py").write_text(
        "import pytest\n\nfrom api import check\n\n\n"
        "def test_task():\n    assert check(2, 2)\n\n\n"
        "def test_other():\n    with pytest.raises(ValueError):\n        check(3, 3)\n"
    )
    assert (
        rat(
            "start", "--box", tmp_path / "box", "--key", tmp_path / "key", "--mirror", r
        ).returncode
        == 0
    )
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--to", r, "--code-only", "test_api.py"],
        input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    # every change that lets 2 equal 2 lets 3 equal 3 as well
    assert "not a < b" in (r / "core.py").read_text(), got.stdout + got.stderr
    assert "  kept   " not in got.stdout


def test_fewer_failing_is_no_keep_while_the_task_s_test_is_unseen(tmp_path):
    """sympy-14024: a try that left the function's own tests fewer failing
    but not passing was kept, and the task's test file, which reaches the
    function through another module, was never run: it still failed."""
    r = tmp_path / "repo"
    r.mkdir()
    (r / "core.py").write_text(
        "def lo(a, b):\n    if not a < b:\n        raise ValueError(a)\n    return True\n"
    )
    (r / "api.py").write_text(
        "from core import lo\n\n\ndef check(a, b):\n    return lo(a, b)\n"
    )
    (r / "test_core.py").write_text(
        "from core import lo\n\n\ndef test_eq():\n    assert lo(2, 2)\n\n\n"
        "def test_other_bug():\n    assert lo(1, 2) is False\n"
    )
    (r / "test_api.py").write_text(
        "from api import check\n\n\ndef test_task():\n    assert check(2, 2) == 'eq'\n"
    )
    assert (
        rat(
            "start", "--box", tmp_path / "box", "--key", tmp_path / "key", "--mirror", r
        ).returncode
        == 0
    )
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--to", r, "--code-only", "test_api.py"],
        input="y\n", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    # no change to lo makes check(2, 2) 'eq'
    assert "not a < b" in (r / "core.py").read_text(), got.stdout + got.stderr
    assert "  kept   " not in got.stdout


def test_a_name_defined_in_more_than_one_place_is_no_target(tmp_path):
    """sympy-11870: the failing line's `.rewrite(` was taken for the first
    `rewrite` the repository defines, an unrelated one in another package,
    and the sitting spent its time on it."""
    import fix as fx

    (tmp_path / "groups.py").write_text("def rewrite(C, alpha, w):\n    return w\n")
    (tmp_path / "basic.py").write_text(
        "class Basic:\n    def rewrite(self, *a):\n        return self\n"
    )
    (tmp_path / "trig.py").write_text("def exptrigsimp(e):\n    return e\n")
    assert fx.defined(tmp_path, "rewrite") is None
    p, f = fx.defined(tmp_path, "exptrigsimp")
    assert (p.name, f.name) == ("trig.py", "exptrigsimp")


def shop(tmp_path):
    """Two functions the failing test runs, no trail to either: the total is
    wrong in `add_tax`, and `subtotal`, right, is run by it as often."""
    r = tmp_path / "repo"
    r.mkdir()
    (r / "shop.py").write_text(
        "def subtotal(prices):\n    return sum(prices)\n\n\n"
        "def add_tax(amount):\n    rate = 7\n    return amount + rate\n\n\n"
        "def total(prices):\n    return add_tax(subtotal(prices))\n"
    )
    (r / "test_shop.py").write_text(
        "import shop\n\n\ndef test_total():\n"
        "    got = [shop.total([100, 100])]\n    assert got == [214]\n"
    )
    assert rat("start", "--box", tmp_path / "box", "--key", tmp_path / "key",
               "--mirror", r).returncode == 0  # fmt: skip
    issue = tmp_path / "issue.txt"
    issue.write_text("The tax is a flat 7 and should be 7 percent of the amount.")
    return r, issue


TAXED = "```python\ndef add_tax(amount):\n    return amount * 107 / 100\n```"


def test_with_the_task_s_words_the_model_is_asked_first_where_they_fit(tmp_path, server):  # fmt: skip
    r, issue = shop(tmp_path)
    server.replies = [TAXED]
    got = fix(r, server, "y", tests=("--issue", str(issue)))
    assert got.returncode == 0, got.stdout + got.stderr
    out = got.stdout
    assert "  words  the " in out
    assert out.split("  task   ")[1].startswith("add_tax in shop.py:5"), out
    first = server.sent[0]["messages"][0]["content"]
    assert "What is wrong:\nThe tax is a flat 7" in first
    assert "  shape  " not in out and "  swap   " not in out, "the model came first"
    assert "107 / 100" in (r / "shop.py").read_text()


def test_the_greedy_run_the_words_asked_isnt_asked_again(tmp_path, server):
    """No function's one asking fixes it, so the trail and code's tries come
    as without words; the model's runs there begin at the second."""
    r, issue = shop(tmp_path)
    server.replies = ["I can't."] * 40
    got = fix(r, server, tests=("--issue", str(issue)))
    assert got.returncode == 42, got.stdout + got.stderr
    asked = [
        (m["messages"][0]["content"], m["temperature"])
        for m in server.sent
        if m["temperature"] == 0
    ]
    assert asked and len(asked) == len(set(asked)), "each greedy question once"
    assert any(m["temperature"] for m in server.sent), "then its other runs"
    assert (r / "shop.py").read_text().count("rate = 7") == 1, "nothing changed"


def test_an_answer_that_mends_nothing_runs_only_the_tests_that_failed(tmp_path, server):  # fmt: skip
    """A file at a big project's core is reached by twenty test files: they
    run for an answer that makes a failing test pass, and for no other."""
    for name, answer in (
        ("fails", "def add_tax(amount):\n    return amount"),
        ("odd", "def add_tax(amount):\n    return amount +"),
    ):
        at = tmp_path / name
        at.mkdir()
        r, issue = shop(at)
        # add_tax in a file of its own, which test_other.py reaches alone
        tax, rest = (r / "shop.py").read_text().split("def total")
        (r / "tax.py").write_text(tax.rstrip() + "\n")
        (r / "shop.py").write_text(
            "from tax import add_tax, subtotal\n\n\ndef total" + rest
        )
        log = at / "ran.txt"
        (r / "test_other.py").write_text(
            "import tax\n\n\ndef test_other():\n"
            f"    open({str(log)!r}, 'a').write('ran\\n')\n"
            "    assert tax.subtotal([1]) == 1\n"
        )
        server.replies = [f"```python\n{answer}\n```"]
        server.reply = (
            "```python\ndef total(prices):\n    return sum(prices) * 107 / 100\n```"
        )
        got = fix(r, server, "y", tests=("--issue", str(issue), "test_shop.py"))
        assert got.returncode == 0, got.stdout + got.stderr
        assert "  no run fixed add_tax" in got.stdout
        assert "  trail  " not in got.stdout, "the words found it"
        assert not log.exists(), got.stdout


def test_your_no_to_what_the_words_found_ends_it(tmp_path, server):
    r, issue = shop(tmp_path)
    server.replies = [TAXED] * 9
    got = fix(r, server, "n", tests=("--issue", str(issue)))
    assert got.returncode == 42
    assert got.stdout.count("allow?") == 1, got.stdout
    assert "rate = 7" in (r / "shop.py").read_text()


def test_words_rank_by_the_parts_of_a_name_and_leave_out_what_holds_none():
    import fix as fixes

    codes = ["def _print_MatAdd(self): pass", "def other(self): pass", "x = 1"]
    assert fixes.by_words("MatAdd prints wrong", codes)[0] == 0
    assert 2 not in fixes.by_words("MatAdd prints wrong", codes)
    assert fixes.by_words("nothing here fits", ["zzz"]) == []
    assert fixes.by_words("words", []) == []


def two_bugs(tmp_path):
    """The shop, and a parser whose test fails for a reason of its own, in a
    file and a test that come first by name."""
    r, issue = shop(tmp_path)
    (r / "grammar.py").write_text("def parse(text):\n    return int(text) + 1\n")
    (r / "test_grammar.py").write_text(
        "import grammar\n\n\nclass TestParse:\n    def test_number(self):\n"
        "        assert grammar.parse('2') == 2\n"
    )
    (r / "test_shop.py").write_text(
        "import shop\n\n\ndef test_tax_is_percent_of_the_amount():\n"
        "    got = [shop.total([100, 100])]\n    assert got == [214]\n"
    )
    return r, issue


def test_of_several_failing_the_test_the_words_fit_is_worked_on(tmp_path, server):
    r, issue = two_bugs(tmp_path)
    server.replies = [TAXED]
    server.reply = "I can't."
    got = fix(r, server, "y", tests=("--issue", str(issue), "test_grammar.py", "test_shop.py"))  # fmt: skip
    assert "2 tests fail" in got.stdout, got.stdout + got.stderr
    first = server.sent[0]["messages"][0]["content"]
    failure = first.split("What fails:")[1].split("The code, from")[0]
    assert "214" in failure and "parse" not in failure, failure
    assert "107 / 100" in (r / "shop.py").read_text()


def test_the_trail_starts_at_the_test_the_words_fit_when_no_ask_helped(tmp_path, server):  # fmt: skip
    r, issue = two_bugs(tmp_path)
    server.replies = ["I can't."] * 60
    out = fix(r, server, tests=("--issue", str(issue), "test_grammar.py", "test_shop.py")).stdout  # fmt: skip
    after = out.split("  about  test_tax_is_percent_of_the_amount, of the failing")
    assert len(after) == 2, out
    assert "in shop.py" in after[1].split("  task   ")[1].splitlines()[0], out


def test_a_test_in_a_class_is_read_by_the_name_pytest_gives_it(tmp_path):
    import fix as fixes

    p = tmp_path / "test_x.py"
    p.write_text("class TestA:\n    def test_n(self):\n        pass\n\n\ndef test_n():\n    pass\n")  # fmt: skip
    assert fixes.tests_in(p) == {"test_n": (6, 7), "TestA.test_n": (2, 3)}


def test_what_a_function_uses_leaves_out_its_own_names_and_a_string_s_join(tmp_path):
    """sympy-13971 (2026-12-29): `s`, a parameter, brought a quantum circuit's
    s, and `", ".join` a pretty-printer's join."""
    import fix as fixes

    (tmp_path / "circuit.py").write_text("class Q:\n    def s(self, a):\n        return a\n")  # fmt: skip
    (tmp_path / "pretty.py").write_text("class F:\n    def join(self, d, a):\n        return d\n")  # fmt: skip
    (tmp_path / "helper.py").write_text("def shown(x):\n    return str(x)\n")
    at = tmp_path / "latex.py"
    at.write_text(
        "from helper import shown\n\n\nclass P:\n    def index(self, x):\n        return x\n\n"
        "    def seq(self, s):\n        return ', '.join(shown(self.index(e)) for e in s)\n"
    )
    fn = next(f for f in fixes.defs(at) if f.name == "seq")
    text = fixes.uses(fixes.Target(tmp_path, at, fn, ""))
    assert "helper.py" in text and "def index" in text, text
    assert "circuit.py" not in text and "pretty.py" not in text, text


def test_issue_words_are_refused_with_no_model_to_read_them(tmp_path):
    r, issue = shop(tmp_path)
    got = rat("fix", "--box", tmp_path / "box", "--code-only", "--to", r,
              "--issue", issue)  # fmt: skip
    assert got.returncode == 2 and "refused" in got.stderr


def test_a_name_is_looked_for_in_the_files_as_they_are_now(tmp_path, monkeypatch):
    """Only a file with the name after a `def` is parsed (sympy: five minutes
    to write one prompt), and a file changed since is read again."""
    import fix as fixes

    (tmp_path / "a.py").write_text("class A:\n    def one(self):\n        pass\n")
    (tmp_path / "b.py").write_text("def two():\n    return one\n")
    (tmp_path / "c.py").write_text("def one(:\n")  # doesn't parse: holds none
    parsed, parse = [], fixes.ast.parse
    monkeypatch.setattr(
        fixes.ast, "parse", lambda s, *a, **k: parsed.append(s) or parse(s, *a, **k)
    )
    p, n = fixes.defined(tmp_path, "one")
    assert (p.name, n.lineno) == ("a.py", 2)
    assert len(parsed) == 2 and not any("def two" in s for s in parsed)
    assert fixes.defined(tmp_path, "three") is None and len(parsed) == 2
    (tmp_path / "b.py").write_text("def two():\n    pass\n\n\ndef one():\n    pass\n")
    assert fixes.defined(tmp_path, "one") is None, "two places now"


def long_double(repo: Path, lines: int) -> None:
    """calc.py's double, wrong, under a docstring of LINES lines."""
    doc = "".join(
        f"    line {n} of what it says about doubling\n" for n in range(lines)
    )
    (repo / "calc.py").write_text(
        f'def double(x):\n    """Twice x.\n{doc}    """\n    return x\n'
    )
    (repo / "test_calc.py").write_text(
        "from calc import double\n\n\ndef test_double():\n    assert double(3) == 6\n"
    )
    assert rat("start", "--box", repo.parent / "box", "--key", repo.parent / "key",
               "--mirror", repo).returncode == 0  # fmt: skip


def test_the_reply_has_room_for_the_whole_function(tmp_path, server):
    """sympy-14317: latex() is 130 lines, and a reply of 1024 tokens stopped
    inside its docstring, three times."""
    r = tmp_path / "repo"
    r.mkdir()
    long_double(r, 150)
    server.n_ctx = 8192
    server.reply = "I can't."
    got = fix(r, server, runs=1)
    asked = [m["max_tokens"] for m in server.sent]
    assert asked and min(asked) > len((r / "calc.py").read_text()) // 3, got.stdout
    assert max(asked) < 8192


def test_a_function_the_window_cant_hold_twice_isnt_asked_about(tmp_path, server):
    r = tmp_path / "repo"
    r.mkdir()
    long_double(r, 700)
    server.n_ctx = 8192
    server.reply = "I can't."
    got = fix(r, server, runs=1)
    assert "not asked: double is about" in got.stdout, got.stdout + got.stderr
    assert server.sent == [] and got.returncode == 42


def test_a_long_function_waits_for_the_full_runs(tmp_path, server):
    """sympy-16792: sympify, mostly docstring, was the first asked about, 15
    minutes to write out, and the task ended there."""
    r, issue = shop(tmp_path)
    doc = "    the tax, the flat 7, and the percent of the amount\n" * 100
    code = (r / "shop.py").read_text()
    head = "def total(prices):\n"
    assert code.count(head) == 1
    (r / "shop.py").write_text(code.replace(head, f'{head}    """\n{doc}    """\n'))
    server.n_ctx = 8192
    server.replies = [TAXED]
    got = fix(r, server, "y", tests=("--issue", str(issue)))
    assert got.returncode == 0, got.stdout + got.stderr
    assert "  later  total in shop.py: about " in got.stdout, got.stdout
    assert "107 / 100" in (r / "shop.py").read_text()


def test_a_reply_past_the_time_is_that_function_s_miss_not_the_end(tmp_path, monkeypatch, capsys):  # fmt: skip
    import fix as fixes
    import seat

    r, issue = shop(tmp_path)
    replies = [TimeoutError(), TAXED.replace("add_tax", "total"), TAXED]

    def ask(text, run):
        got = replies.pop(0) if replies else TAXED
        if isinstance(got, Exception):
            raise got
        return got

    monkeypatch.setattr(sys, "stdin", io.StringIO("n\n" * 5))
    root = Path(os.environ["WILLOW"])
    s = seat.Seat(r, tmp_path / "box", root, "here", "slow")
    f = fixes.Fix(s, 1, ["test_shop.py"], False, [("slow", ask, 1)], issue.read_text())
    f.go()
    out = capsys.readouterr().out
    assert "no answer in 15 minutes" in out, out
    assert len(replies) < 2, "the next function was asked about"


def test_a_line_left_of_the_function_doesnt_shift_it(tmp_path):
    """sympy-16503: a 7B wrote a line inside brackets one space in, valid
    Python, and _print_Sum was put back three spaces off."""
    import ast

    import fix as fixes

    p = tmp_path / "shop.py"
    p.write_text(
        "class Shop:\n    a = 1\n\n    def total(self, n):\n        return n\n"
    )
    fn = ast.parse(p.read_text()).body[0].body[1]
    t = fixes.Target(tmp_path, p, fn, "")
    code = "    def total(self, n):\n        return max(n,\n 7)"
    got = t.put(fixes.code_of(f"```python\n{code}\n```"))
    ast.parse(got)
    assert "    def total(self, n):\n        return max(n,\n" in got
    # a string's text is never moved to make it fit
    text = '    def total(self, n):\n        return """\n 7"""'
    assert fixes.code_of(f"```python\n{text}\n```") == text


def test_a_fence_inside_a_docstring_doesnt_end_the_reply():
    """sympy-16503: Add.primitive's docstring came back with ``R```."""
    import fix as fixes

    code = 'def total(n):\n    """The ``n``` of it."""\n    return n'
    assert fixes.code_of(f"Here:\n```python\n{code}\n```\nDone.") == code
    assert (
        fixes.code_of("```python\ndef total(n): return n```")
        == "def total(n): return n"
    )


def test_an_edit_that_only_quiets_a_test_nobody_asked_about_isnt_kept(tmp_path, server):
    """sympy-13971: the asked tests failed in the parser; a flipped `if` there
    made the parser's own tests pass, broken by a newer Python, and was kept
    with the asked ones failing as before."""
    r = tmp_path / "repo"
    r.mkdir()
    (r / "parser.py").write_text(
        "def visit(node):\n    if node:\n        return 'skipped'\n    return 'read'\n"
    )
    (r / "latex.py").write_text(
        "from parser import visit\n\n\nclass Printer:\n    def __init__(self):\n"
        "        self.out = []\n\n    def go(self, node):\n"
        "        self.out.append(visit(node))\n        return self\n"
    )
    (r / "test_parser.py").write_text(
        "from parser import visit\n\n\ndef test_visit():\n    assert visit(1) == 'read'\n"
    )
    (r / "test_latex.py").write_text(
        "from latex import Printer\n\n\ndef test_latex():\n    p = Printer().go(1)\n"
        "    assert p.out == ['a frac']\n"
    )
    before = (r / "parser.py").read_text()
    got = rat(
        "start", "--box", tmp_path / "box", "--key", tmp_path / "key", "--mirror", r
    )
    assert got.returncode == 0
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--code-only", "--to", r, "test_latex.py"],
        input="y\n" * 6, capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    assert "visit in parser.py" in got.stdout, got.stdout  # it did try there
    assert "kept   fix row" not in got.stdout, got.stdout
    assert (r / "parser.py").read_text() == before


def in_time(monkeypatch, tmp_path, reply, slow):
    """`fix` on shop.py, in process, with SLOW as one more test file that
    reaches it, and a limit of four seconds."""
    import fix as fixes
    import seat

    r, issue = shop(tmp_path)
    (r / "test_slow.py").write_text(slow)
    monkeypatch.setattr(fixes, "FLOOR", 4)
    monkeypatch.setattr(fixes, "CEILING", 4)
    monkeypatch.setattr(sys, "stdin", io.StringIO("y\n" * 5))
    s = seat.Seat(r, tmp_path / "box", Path(os.environ["WILLOW"]), "here", "m")
    f = fixes.Fix(s, 1, ["test_shop.py"], True, [("m", lambda text, run: reply, 1)],
                  issue.read_text())  # fmt: skip
    f.go()
    return r


def test_a_test_file_that_never_ends_in_time_turns_down_no_fix(tmp_path, monkeypatch, capsys):  # fmt: skip
    """sympy-13480: the right word was turned down, from code and the model
    both, because files of series and solvers that reach it don't end in time."""
    slow = (
        "import shop, time\n\n\ndef test_slow():\n    assert shop\n    time.sleep(30)\n"
    )
    r = in_time(monkeypatch, tmp_path, TAXED, slow)
    out = capsys.readouterr().out
    assert "  slow   1 of the 2 test files that reach shop.py don't end in time" in out, out  # fmt: skip
    assert "107 / 100" in (r / "shop.py").read_text(), out


def test_a_fix_that_makes_a_test_hang_is_turned_down(tmp_path, monkeypatch, capsys):
    slow = (
        "import inspect\nimport time\n\nimport shop\n\n\ndef test_slow():\n"
        "    if '107 / 100' in inspect.getsource(shop):\n        time.sleep(30)\n"
    )
    r = in_time(monkeypatch, tmp_path, TAXED, slow)
    out = capsys.readouterr().out
    assert "  slow  " not in out, out
    assert "107 / 100" not in (r / "shop.py").read_text(), out


def in_a_try(tmp_path):
    """(the repository, a `fix` in the middle of a try): the try's tests hang."""
    import signal
    import time

    r, _ = shop(tmp_path)
    (r / "test_shop.py").write_text(
        "import inspect\nimport time\n\nimport shop\n\n\ndef test_total():\n"
        "    if 'return amount + rate' not in inspect.getsource(shop):\n"
        "        time.sleep(8)\n"
        "    assert shop.add_tax(200) == 214\n"
    )
    was = (r / "shop.py").read_text()
    p = subprocess.Popen(
        [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", tmp_path / "box",
         "--to", r, "--code-only", "test_shop.py"], stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=ROOT)  # fmt: skip
    end = time.monotonic() + 60
    while (r / "shop.py").read_text() == was and time.monotonic() < end:
        time.sleep(0.05)
    assert (r / "shop.py").read_text() != was, "no try began"
    return r, was, p, signal


@pytest.mark.skipif(os.name != "posix", reason="POSIX signals")
def test_a_fix_told_to_end_in_a_try_puts_the_file_back(tmp_path):
    r, was, p, signal = in_a_try(tmp_path)
    p.send_signal(signal.SIGTERM)
    p.communicate(timeout=30)
    assert (r / "shop.py").read_text() == was
    assert not (tmp_path / "box.rat" / "trying.json").exists()


@pytest.mark.skipif(os.name != "posix", reason="POSIX signals")
@pytest.mark.parametrize("since", ["", "# mine\n"])
def test_a_fix_killed_in_a_try_is_put_back_at_the_next(tmp_path, since, monkeypatch, capsys):  # fmt: skip
    import fix as fixes
    import seat

    r, was, p, signal = in_a_try(tmp_path)
    p.kill()
    p.communicate(timeout=30)
    left = (r / "shop.py").read_text() + since
    assert left != was
    (r / "shop.py").write_text(left)
    s = seat.Seat(r, tmp_path / "box", Path(os.environ["WILLOW"]), "here", "m")
    fixes.recover(s)
    out = capsys.readouterr().out
    # a file changed since is the person's: left, and said
    assert (r / "shop.py").read_text() == (left if since else was), out
    assert ("so it is left" if since else "shop.py as it was") in out, out
