"""view.py, how `rat code` looks at a terminal: each line the seat says is
drawn as a coding CLI's step, and each question is a box with numbered
choices. The owner's word (2026-12-19): the plain lines were hard to read as
a person, with nothing to say what the model was doing."""

from __future__ import annotations

import pytest
from conftest import ROOT  # noqa: F401  (rat's modules on the path)

import view

DIFF = """  (this changes a test)
  --- a/tests/test_tally.py
  +++ b/tests/test_tally.py
  @@ -23,2 +23,3 @@
   def test_largest():
       assert tally.largest([]) is None
  +def test_empty():"""


def drawn(*lines: str) -> list[str]:
    out: list[str] = []
    c = view.Cli(out=out.append, color=False)
    for s in lines:
        c(s)
    return out


def test_each_line_is_a_step_with_what_came_of_it_under():
    out = "\n".join(drawn(
        "  look   3 places hold its words",
        "  thinks to see the tests",
        "  read   tests/test_tally.py",
        "  checks tests/test_tally.py compiles; 1 test file reaches it (tests/test_tally.py), and failed:",
        "  why    fixture 'self' not found",
        "  done   The task is done.",
        "  result nothing in the repository changed",
    ))  # fmt: skip
    for want in ("⏺ Look(the task's words)\n  ⎿  3 places hold its words",
                 "⏺ To see the tests", "⏺ Read(tests/test_tally.py)",
                 "⏺ Checks(tests/test_tally.py)\n  ⎿  failed · tests/test_tally.py\n"
                 "  ⎿  fixture 'self' not found",
                 "⏺ The task is done.\n  ⎿  nothing in the repository changed"):  # fmt: skip
        assert want in out, (want, out)


def test_a_task_ends_with_the_tests_under_its_result():
    out = drawn("  result 1 file changed: a.py", "  tests  all pass (test_a.py)")
    assert out[-1] == "  ⎿  tests all pass (test_a.py)"
    assert drawn("  tests  a.py compiles; 1 test file reaches it (t.py): 1 passed.")[
        -1
    ].startswith("  ⎿  tests  a.py compiles")


def test_a_mends_tries_are_drawn_small_under_it_till_the_model_steps_again():
    out = drawn(
        "  mend   code's own fixes first, on by_category in src/tally.py",
        "  shape  0 to 1 (172 human fixes): fails",
        "  edit   `for i in items:` to `for i in i:`: fails",
        "  thinks try again",
        "  edit   src/tally.py",
    )
    assert "⏺ Mend(by_category in src/tally.py)" in "\n".join(out)
    assert "     · shape  0 to 1 (172 human fixes): fails" in out
    assert "     · edit   `for i in items:` to `for i in i:`: fails" in out
    assert out[-1] == "\n⏺ Update(src/tally.py)", "the model's own step again"


def test_a_diff_has_line_numbers():
    out: list[str] = []
    c = view.Cli(out=out.append, color=False)
    c.draw("\n".join(DIFF.split("\n")[1:]))
    assert out == [
        "     23   def test_largest():",
        "     24       assert tally.largest([]) is None",
        "     25 + def test_empty():",
    ]


@pytest.mark.parametrize(
    "typed, yes, note",
    [("1", True, ""), ("y", True, ""), ("2", False, ""), ("", False, ""),
     ("n", False, ""), ("3", False, "use plain asserts")],
)  # fmt: skip
def test_a_question_is_a_box_with_numbered_choices(typed, yes, note):
    out: list[str] = []
    c = view.Cli(out=out.append, color=False)
    answers = iter([typed, "  use   plain asserts "])
    assert c.ask(DIFF, lambda prompt: next(answers)) is yes
    assert c.note == note
    text = "\n".join(out)
    assert "This changes a test" in text
    assert "Make this edit to tests/test_tally.py?" in text
    assert "3. No, and tell the model what to do instead" in text
    assert "Enter alone is No" in text


def test_the_undo_question_has_no_word_for_the_model():
    out: list[str] = []
    c = view.Cli(out=out.append, color=False)
    show = "  undo   the tests passed before this edit; put it back as it was?\n" + DIFF
    assert c.ask(show, lambda p: "3") is False, "3 isn't a choice here"
    text = "\n".join(out)
    assert "The tests passed before this edit; put it back as it was?" in text
    assert "3. No, and tell" not in text


def test_no_colour_when_asked_not_to(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    out: list[str] = []
    view.Cli(out=out.append)("  read   a.py")
    assert "\x1b[" not in "".join(out)


@pytest.mark.parametrize(
    "keys, got",
    [
        (["down", "down", "enter"], 3),
        (["up", "enter"], 0),  # from the second, up is the first
        (["up", "up", "enter"], 3),  # past the top, round to the last
        (["j", "k", "j", "enter"], 2),
        (["down", "esc"], None),
        (["q"], None),
        (["ctrl-c"], None),
        ([], None),  # the keys run out: nothing chosen
    ],
)
def test_a_list_is_chosen_from_with_the_arrow_keys(keys, got):
    """The owner's word (2026-12-20): the models selectable with the arrow
    keys and Enter to select."""
    drawn: list[str] = []
    cli = view.Cli(color=False)
    rows = ["a", "b", "c", "d"]
    assert cli.pick("Switch model", rows, 1, keys=keys, write=drawn.append) == got
    assert "  ❯ b" in drawn[0], "it opens on the one now"
    assert all(d.count("\x1b[2K") == 6 for d in drawn), "the list redrawn in place"
    assert all(d.startswith("\x1b[6F") for d in drawn[1:])


def test_a_long_list_scrolls_with_the_choice(monkeypatch):
    import os
    import shutil

    monkeypatch.setattr(shutil, "get_terminal_size", lambda *_: os.terminal_size((80, 10)))  # fmt: skip
    drawn: list[str] = []
    rows = [f"m{i}" for i in range(15)]
    got = view.Cli(color=False).pick("t", rows, 0, keys=["up", "enter"], write=drawn.append)  # fmt: skip
    assert got == 14
    assert (
        "  ❯ m14" in drawn[-1] and "m0\r" not in drawn[-1] and "15 of 15" in drawn[-1]
    )


def test_a_list_shorter_than_three_is_chosen_from():
    """One model offered, or two: the list is as long as its rows."""
    drawn: list[str] = []
    cli = view.Cli(color=False)
    assert (
        cli.pick("Switch model", ["only"], 0, keys=["enter"], write=drawn.append) == 0
    )
    assert cli.pick("t", ["a", "b"], 0, keys=["down", "enter"], write=drawn.append) == 1


def test_fixs_trail_under_a_mend_draws_and_doesnt_stop_the_sitting():
    """fix's suspects are said nine spaces in, with nothing in the label's
    column: drawn as a line under, not taken for a try."""
    out = drawn(
        "rat fix in src/tally.py",
        "         0.85  total in src/tally.py:3 (ran by 1 failing, 0 passing)",
        "  done   The task is done.",
    )
    assert any("0.85  total in src/tally.py:3" in line for line in out), out
