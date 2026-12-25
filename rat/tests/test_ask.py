"""runtime.py ask: the kernel's bite from the kept index, with no model."""

from __future__ import annotations

import json
import subprocess
import sys

import pytest
from conftest import rat, rows

import willow_pin


@pytest.fixture
def made(tmp_path):
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "garden.txt").write_text(
        "The first frost comes in late October.\n"
        "Call the nursery at 505-555-0142 about frost cloth.\n\n"
        "Tomatoes go in after the last frost of spring.\n"
    )
    got = rat(
        "start", "--box", tmp_path / "box", "--key", tmp_path / "key", "--pile", notes
    )
    assert got.returncode == 0, got.stderr
    return tmp_path / "box", notes


def ask(box, *words):
    got = rat("ask", "--box", box, *words)
    return got, (json.loads(got.stdout) if got.stdout.startswith("{") else None)


def kernel_bite(box, question):
    kernel = willow_pin.default_root() / "kernel.py"
    got = subprocess.run([sys.executable, str(kernel), "bite", "--box", str(box), question],
                         capture_output=True, text=True, check=False)  # fmt: skip
    return got.returncode, json.loads(got.stdout)


def test_ask_serves_what_the_kernel_serves_from_the_index(made):
    box, _ = made
    got, doc = ask(box, "when", "does", "the", "first", "frost", "come")
    assert got.returncode == 0, got.stderr
    code, theirs = kernel_bite(box, "when does the first frost come")
    assert code == 0
    assert [s["where"] for s in doc["served"]] == [s["where"] for s in theirs["served"]]
    assert doc["bite_key"] == theirs["bite_key"]
    assert [r["kind"] for r in rows(box)] == ["boot", "bite", "bite"]


def test_the_index_is_kept_beside_the_box_for_its_owner_only(made):
    box, _ = made
    ask(box, "first frost")
    at = box.parent / "box.rat" / "index"
    assert at.is_dir() and oct(at.stat().st_mode & 0o777) == "0o700"


def test_each_passage_says_what_it_lacks(made):
    box, _ = made
    _, doc = ask(box, "when do tomatoes go in after frost")
    lacks = {s["where"]: s["lacks"] for s in doc["served"]}
    assert lacks["garden.txt:4"] == []
    assert all("tomatoes" in v for k, v in lacks.items() if k != "garden.txt:4")


def test_personal_numbers_are_withheld_from_what_prints_and_counted(made):
    box, notes = made
    _, doc = ask(box, "when does the first frost come")
    text = "".join(s["text"] for s in doc["served"])
    assert "505-555-0142" not in text and "[withheld: phone]" in text
    assert doc["withheld"] == {"phone": 1}
    assert "505-555-0142" in (notes / "garden.txt").read_text()  # the file, untouched


def test_a_file_changed_since_is_read_again(made):
    box, notes = made
    ask(box, "first frost")
    (notes / "orchard.txt").write_text("The apricots bloom in early March.\n")
    got, doc = ask(box, "when do the apricots bloom")
    assert got.returncode == 0
    assert [s["where"] for s in doc["served"]] == ["orchard.txt:1"]


def test_a_question_the_box_cant_answer_is_42(made):
    box, _ = made
    got, doc = ask(box, "how", "do", "I", "rebuild", "a", "carburetor")
    assert got.returncode == 42 and doc["state"] == "empty"


def test_ask_refuses_what_isnt_a_box(tmp_path):
    got = rat("ask", "--box", tmp_path, "frost")
    assert got.returncode == 2 and "is not a box" in got.stderr
    got = rat("ask", "frost")
    assert got.returncode == 2 and got.stderr == "refused: ask --box BOX QUESTION\n"
