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


def test_start_mirror_lays_the_box_on_a_mirror_of_the_repository(tmp_path):
    r = tmp_path / "repo"
    (r / "src").mkdir(parents=True)
    (r / "src" / "net.py").write_text("RETRY_LIMIT = 3\n")
    (r / ".git").mkdir()
    (r / ".git" / "HEAD").write_text("ref: main\n")
    (r / "logo.png").write_bytes(b"\x89PNG\0\0data")
    (r / "big.txt").write_text("x" * 1_000_001)
    got = start(tmp_path, "--mirror", r)
    assert got.returncode == 0, got.stderr
    assert f"it reads a mirror of {r}, beside it, so rat may write {r}" in got.stdout
    m = tmp_path / "box.rat" / "mirror"
    assert sorted(p.relative_to(m).as_posix() for p in m.rglob("*") if p.is_file()) == [
        "src/net.py"
    ], "text only: no .git, no binary, nothing too big"
    doc = json.loads((tmp_path / "box" / "kernel.json").read_text())
    assert doc["pile"] == str(m)
    install = json.loads((tmp_path / "box.rat" / "install.json").read_text())
    assert install["mirror_of"] == str(r)
    got = rat("ask", "--box", tmp_path / "box", "retry", "limit")
    assert '"where": "src/net.py:1"' in got.stdout


def test_a_mirror_follows_the_repository_and_only_reads_it(tmp_path):
    import runtime

    r, m = tmp_path / "repo", tmp_path / "mirror"
    (r / "a").mkdir(parents=True)
    (r / "a" / "one.py").write_text("one\n")
    (r / "two.py").write_text("two\n")
    m.mkdir()
    assert runtime.mirror(r, m) == (2, 0, 0)
    assert runtime.mirror(r, m) == (0, 0, 0), "nothing changed, nothing copied"
    (r / "two.py").write_text("two, changed\n")
    (r / "a" / "one.py").unlink()
    (r / "a").rmdir()
    assert runtime.mirror(r, m) == (0, 1, 1)
    assert (m / "two.py").read_text() == "two, changed\n"
    assert not (m / "a").exists(), "a folder emptied is taken out"
    assert sorted(p.name for p in r.iterdir()) == ["two.py"]


def test_rat_never_writes_what_a_box_reads(tmp_path):
    import runtime

    r = tmp_path / "repo"
    r.mkdir()
    assert start(tmp_path, "--pile", r).returncode == 0
    box = tmp_path / "box"
    assert "never writes an original" in runtime.writable(box, r)
    assert "never writes an original" in runtime.writable(box, tmp_path)
    assert "never writes an original" in runtime.writable(box, r / "src")
    got = rat("fix", "--box", box, "--code-only", "--to", r)
    assert got.returncode != 0 and "start --mirror REPO" in got.stderr
    other = tmp_path / "elsewhere"
    other.mkdir()
    assert runtime.writable(box, other) == ""


def test_start_mirror_refuses_a_box_inside_the_repository(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    got = rat("start", "--box", r / "box", "--key", tmp_path / "key", "--mirror", r)
    assert got.returncode != 0 and "lay the box outside it" in got.stderr
    assert not (r / "box").exists()
    got = start(tmp_path, "--mirror", r, "--pile", r)
    assert got.returncode != 0


def test_one_file_rat_wrote_goes_to_the_mirror_alone(tmp_path):
    import runtime

    r = tmp_path / "repo"
    r.mkdir()
    (r / "a.py").write_text("a\n")
    assert start(tmp_path, "--mirror", r).returncode == 0
    box, m = tmp_path / "box", tmp_path / "box.rat" / "mirror"
    (r / "b.py").write_text("b\n")
    (r / "a.py").write_text("a, changed\n")
    runtime.mirror_one(box, r, r / "a.py")
    assert (m / "a.py").read_text() == "a, changed\n"
    assert not (m / "b.py").exists(), "no walk: only the file named"
    (r / "a.py").write_bytes(b"now\0binary")
    runtime.mirror_one(box, r, r / "a.py")
    assert not (m / "a.py").exists(), "a file a mirror can't hold leaves it"
    assert runtime.keep_mirror(box, r) == (1, 0, 0)
    assert runtime.keep_mirror(box, tmp_path) is None, "not the repository it mirrors"
    with runtime.box_lock(box), runtime.box_lock(box):
        pass  # the process that holds it takes it again
