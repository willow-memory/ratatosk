"""runtime.py start: the box made the first time, by the kernel's own init."""

from __future__ import annotations

import json
import subprocess
import sys

import pytest
from conftest import NOW, rat, rows

import willow_pin


@pytest.fixture
def notes(tmp_path):
    d = tmp_path / "notes"
    d.mkdir()
    (d / "garden.txt").write_text("The first frost comes in late October.\n")
    return d


def start(tmp_path, *more):
    return rat("start", "--box", tmp_path / "box", "--key", tmp_path / "key", *more)


def test_start_lays_the_box_on_the_folder_where_it_is(tmp_path, notes):
    before = sorted(p.name for p in notes.iterdir())
    got = start(tmp_path, "--pile", notes)
    assert got.returncode == 0, got.stderr
    assert f"it reads {notes}, where it is" in got.stdout
    assert sorted(p.name for p in notes.iterdir()) == before  # read, never written
    assert [r["kind"] for r in rows(tmp_path / "box")] == ["boot"]
    kernel = willow_pin.default_root() / "kernel.py"
    verify = subprocess.run([sys.executable, str(kernel), "verify", "--box", tmp_path / "box"],
                            capture_output=True, text=True, check=False)  # fmt: skip
    assert verify.returncode == 0, verify.stdout + verify.stderr


def test_the_starter_words_are_copied_for_the_person_and_read(tmp_path, notes):
    start(tmp_path, "--pile", notes)
    words = tmp_path / "box-words.txt"
    assert words.is_file() and oct(words.stat().st_mode & 0o777) == "0o600"
    starter = willow_pin.default_root() / "adapters/stdlib/starter-words/words.txt"
    assert words.read_text() == starter.read_text()
    kept = json.loads((tmp_path / "box.rat" / "install.json").read_text())
    assert kept == {"willow": willow_pin.load()["commit"], "add_ons": willow_pin.load()["add_ons"],
                    "key": str(tmp_path / "key"), "words": str(words)}  # fmt: skip


def test_a_words_list_of_their_own_is_used_as_it_is(tmp_path, notes):
    mine = tmp_path / "mine.txt"
    mine.write_text("frost = freeze\n")
    mine.chmod(0o600)
    got = start(tmp_path, "--pile", notes, "--words", mine)
    assert got.returncode == 0, got.stderr
    assert not (tmp_path / "box-words.txt").exists()
    assert mine.read_text() == "frost = freeze\n"


def test_with_no_folder_named_one_is_made_beside_the_box(tmp_path):
    got = start(tmp_path)
    assert got.returncode == 0, got.stderr
    assert (tmp_path / "box-files").is_dir()
    assert f"it reads {tmp_path / 'box-files'}, made for you" in got.stdout


def test_several_places_are_read_where_they_are(tmp_path, notes):
    more = tmp_path / "more"
    more.mkdir()
    (more / "kitchen.txt").write_text("Biscochitos: lard, not butter.\n")
    got = start(tmp_path, "--from", f"garden={notes}", "--from", f"kitchen={more}")
    assert got.returncode == 0, got.stderr
    assert not (tmp_path / "box-files").exists()
    asked = rat("suggest", "--box", tmp_path / "box", "--url", "http://127.0.0.1:9/v1",
                "--model", "m", *NOW, "when does the first frost come")  # fmt: skip
    assert [r["kind"] for r in rows(tmp_path / "box")][-1] == "bite"
    assert asked.returncode == 42  # served, and no model was there to ask


@pytest.mark.parametrize("there", ["box", "key", "box.rat", "box-words.txt"])
def test_whatever_is_there_already_is_never_laid_over(tmp_path, notes, there):
    (tmp_path / there).write_text("theirs\n")
    got = start(tmp_path, "--pile", notes)
    assert got.returncode == 2 and "is there already" in got.stderr
    assert (tmp_path / there).read_text() == "theirs\n"
    assert not (tmp_path / "box").is_dir()


def test_a_start_the_kernel_refuses_leaves_nothing_behind(tmp_path):
    got = start(tmp_path, "--from", "not-a-name-and-folder")
    assert got.returncode == 2 and "the kernel refused the box" in got.stderr
    assert sorted(p.name for p in tmp_path.iterdir()) == []


@pytest.mark.parametrize("argv", [[], ["--box", "b"], ["--box", "b", "--key", "k", "--x", "y"],
                                  ["--box", "b", "--box", "c", "--key", "k"]])  # fmt: skip
def test_a_bad_start_is_refused(tmp_path, argv):
    got = rat("start", *argv)
    assert got.returncode == 2 and got.stderr.startswith("refused: start --box BOX")


def test_a_words_list_others_can_read_is_refused_and_nothing_left(tmp_path, notes):
    mine = tmp_path / "mine.txt"
    mine.write_text("frost = freeze\n")
    mine.chmod(0o644)
    got = start(tmp_path, "--pile", notes, "--words", mine)
    assert got.returncode == 2 and "readable beyond its owner" in got.stderr
    assert sorted(p.name for p in tmp_path.iterdir()) == ["mine.txt", "notes"]
