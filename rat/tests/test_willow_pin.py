"""willow_pin.py (osier's, whole), against a Willow git made in a temporary
folder: osier has no tests of its own pin, so rat's are these."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time

import pytest

import willow_pin


def _git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True,
                          check=True).stdout.strip()  # fmt: skip


def _repo(at):
    at.mkdir(parents=True, exist_ok=True)
    _git(at, "init", "-q", "-b", "main")
    _git(at, "config", "user.email", "t@example.invalid")
    _git(at, "config", "user.name", "t")
    return at


def _write(root, files):
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)


@pytest.fixture
def willow(tmp_path, monkeypatch):
    """A Willow git (kernel.py, add-ons a and b, a's test), a pin naming a
    with nothing pinned yet, and WILLOW set to it."""
    if shutil.which("git") is None:
        pytest.skip("git is not on PATH")
    w = _repo(tmp_path / "Willow")
    _write(w, {"kernel.py": "print('one')\n",
               "adapters/stdlib/a/a.py": "A = 1\n",
               "adapters/stdlib/a/README.md": "# a\n",
               "adapters/stdlib/a/test_a.py": "def test(): pass\n",
               "adapters/stdlib/b/b.py": "B = 1\n"})  # fmt: skip
    _git(w, "add", "-A")
    _git(w, "commit", "-qm", "one")
    pin = tmp_path / "pin.json"
    pin.write_text(json.dumps({"commit": "", "add_ons": ["a"], "files": {}}))
    monkeypatch.setenv("WILLOW", str(w))
    return w, pin


def _commit(w, files, msg="more"):
    _write(w, files)
    _git(w, "add", "-A")
    _git(w, "commit", "-qm", msg)
    return _git(w, "rev-parse", "HEAD")


def test_repin_holds_the_kernel_and_every_file_of_an_add_on_but_its_tests(willow):
    w, pin = willow
    code, said = willow_pin.repin(w, pin)
    assert code == 0, said
    assert said.startswith(
        f"pinned Willow {_git(w, 'rev-parse', 'HEAD')[:12]}, 3 files"
    )
    assert list(json.loads(pin.read_text())["files"]) == [
        "kernel.py", "adapters/stdlib/a/README.md", "adapters/stdlib/a/a.py"]  # fmt: skip


def test_repin_refuses_a_pin_missing_what_an_add_on_reaches(willow):
    """A bundle carries the pinned files alone: an add-on that loads a
    sibling's code by path finds it only if the pin holds it too."""
    w, pin = willow
    _commit(w, {"adapters/stdlib/a/a.py": 'P = Path(__file__).resolve().parents[1] / "b"\n'})  # fmt: skip
    code, said = willow_pin.repin(w, pin)
    assert code == 2 and "--add its add-on" in said, said
    assert "adapters/stdlib/a/a.py reaches adapters/stdlib/b" in said, said
    assert json.loads(pin.read_text())["files"] == {}, "the pin is left as it was"
    code, said = willow_pin.repin(w, pin, add=["b"])
    assert code == 0, said


def test_the_copy_is_made_from_git_not_the_checkout_and_kept(willow):
    w, pin = willow
    willow_pin.repin(w, pin)
    commit = json.loads(pin.read_text())["commit"]
    _commit(w, {"kernel.py": "print('two')\n"})
    (w / "adapters/stdlib/a/a.py").write_text("A = 'not committed'\n")
    at = willow_pin.pinned_copy(w, commit)
    assert at == w / ".git" / "willow-pinned" / commit
    assert (at / "kernel.py").read_text() == "print('one')\n"
    assert (at / "adapters/stdlib/a/a.py").read_text() == "A = 1\n"
    assert willow_pin.problems(at, pin) == []
    assert willow_pin.pinned_copy(w, commit) == at
    assert willow_pin.pinned_copy(w, "f" * 40) is None


def test_problems_names_each_file_that_differs_is_missing_or_is_new(willow):
    w, pin = willow
    willow_pin.repin(w, pin)
    _write(
        w, {"adapters/stdlib/a/a.py": "A = 2\n", "adapters/stdlib/a/new.py": "N = 1\n"}
    )
    (w / "adapters/stdlib/a/README.md").unlink()
    (w / "adapters/stdlib/a/test_new.py").write_text("")  # a test is never pinned
    assert willow_pin.problems(w, pin) == [
        "missing: adapters/stdlib/a/README.md",
        "differs: adapters/stdlib/a/a.py",
        "not pinned: adapters/stdlib/a/new.py",
    ]
    assert willow_pin.problems(w, w / "no-pin.json") == [
        f"no pin at {w / 'no-pin.json'}"
    ]


def test_repin_refuses_what_isnt_committed_unless_read_at_a_commit(willow):
    w, pin = willow
    (w / "adapters/stdlib/a/a.py").write_text("A = 'edited'\n")
    code, said = willow_pin.repin(w, pin)
    assert code == 2 and said.startswith("refused: changes not committed")
    (w / "adapters/stdlib/a/a.py").write_text("A = 1\n")
    (w / "adapters/stdlib/a/test_a.py").write_text("def test(): assert 1\n")
    assert willow_pin.repin(w, pin)[0] == 0  # a test's change is no matter
    (w / "adapters/stdlib/a/a.py").write_text("A = 'edited'\n")
    assert willow_pin.repin(w, pin, at="HEAD")[0] == 0


def test_repin_adds_and_drops_add_ons_and_says_what_moved(willow):
    w, pin = willow
    willow_pin.repin(w, pin)
    code, said = willow_pin.repin(w, pin, add=["b"], drop=["a"])
    assert code == 0
    assert said.splitlines()[1:] == [
        "added: adapters/stdlib/b/b.py",
        "gone: adapters/stdlib/a/README.md",
        "gone: adapters/stdlib/a/a.py",
    ]
    assert json.loads(pin.read_text())["add_ons"] == ["b"]
    assert willow_pin.repin(w, pin, add=["zzz"])[1] == f"refused: Willow {_git(w, 'rev-parse', 'HEAD')[:12]} has no add-on zzz"  # fmt: skip
    assert (
        willow_pin.repin(w, pin, drop=["a"])[1]
        == "refused: a isn't an add-on the pin names"
    )


def test_repin_refuses_what_isnt_willow(tmp_path, willow):
    _, pin = willow
    assert willow_pin.repin(tmp_path / "nowhere", pin)[0] == 2
    assert willow_pin.repin(willow[0], pin, at="no-such-branch")[0] == 2


def _owner(tmp_path, monkeypatch, pin, passes: bool):
    """A repo that holds the pin, as rat does, with a check that passes or not."""
    here = _repo(tmp_path / "rat")
    shutil.copyfile(pin, here / "willow.pin.json")
    (here / "check.py").write_text(f"import sys; sys.exit({0 if passes else 1})\n")
    _git(here, "add", "-A")
    _git(here, "commit", "-qm", "rat")
    monkeypatch.setattr(willow_pin, "HERE", here)
    monkeypatch.setattr(willow_pin, "CHECK", [sys.executable, "check.py"])
    return here, here / "willow.pin.json"


def test_follow_commits_the_pin_only_when_the_check_passes(
    willow, tmp_path, monkeypatch
):
    w, pin = willow
    willow_pin.repin(w, pin)
    head = _commit(w, {"kernel.py": "print('two')\n"})
    here, mine = _owner(tmp_path, monkeypatch, pin, passes=True)
    code, said = willow_pin.follow("main", pin=mine)
    assert code == 0 and said.endswith("the check passed; committed, not pushed")
    assert json.loads(mine.read_text())["commit"] == head
    assert _git(here, "log", "-1", "--format=%s") == f"pin: Willow {head[:12]}"
    assert willow_pin.follow("main", pin=mine)[1].endswith("nothing moved")


def test_follow_puts_the_pin_back_when_the_check_fails(willow, tmp_path, monkeypatch):
    w, pin = willow
    willow_pin.repin(w, pin)
    _commit(w, {"kernel.py": "print('two')\n"})
    here, mine = _owner(tmp_path, monkeypatch, pin, passes=False)
    was = mine.read_bytes()
    code, said = willow_pin.follow("main", pin=mine)
    assert code == 1 and "the pin is back as it was" in said
    assert mine.read_bytes() == was
    assert _git(here, "log", "-1", "--format=%s") == "rat"


def test_prune_lets_go_of_old_copies_never_the_pinned_one(willow):
    w, _ = willow
    old = _git(w, "rev-parse", "HEAD")
    new = _commit(w, {"kernel.py": "print('two')\n"})
    for c in (old, new):
        mark = willow_pin.pinned_copy(w, c) / willow_pin.DONE
        then = time.time() - 30 * willow_pin.DAY
        os.utime(mark, (then, then))
    assert willow_pin.prune(w, keep=new) == [old]
    assert (w / ".git/willow-pinned" / new).is_dir()
    assert not (w / ".git/willow-pinned" / old).exists()


def test_a_willow_that_isnt_a_git_is_run_where_it_is(tmp_path, monkeypatch, willow):
    _, pin = willow
    plain = tmp_path / "plain"
    plain.mkdir()
    monkeypatch.setenv("WILLOW", str(plain))
    assert willow_pin.default_root(pin) == plain


def test_the_pin_rat_carries_holds():
    root = willow_pin.default_root()
    assert willow_pin.problems(root) == []
    assert willow_pin.load()["add_ons"] == [
        "batch-ask", "call-graph", "fix-book", "habits", "hook-checks", "hook-errors", "hook-guard", "hook-impact", "hook-leaks", "hook-pin",
        "hook-read-first", "index-cache", "indexed-bite", "local-model", "model-card",
        "model-drift", "model-shelf", "model-window", "openai-compatible", "privacy", "same-way",
        "sentence-check", "starter-words", "suspects", "test-shards", "todo",
        "weights-card",
        "weights-pin"]  # fmt: skip
    assert willow_pin.load()["deps"] == ["in-process", "layered"]


def test_a_bundle_carries_the_pinned_files_and_is_run_with_no_willow_set(
    willow, tmp_path, monkeypatch
):
    w, pin = willow
    _commit(w, {"LICENSE": "Apache\n"})
    assert willow_pin.repin(w, pin)[0] == 0
    _commit(w, {"kernel.py": "print('two')\n"}, "after the pin")
    to = tmp_path / "pkg" / "willow"
    code, said = willow_pin.bundle(to, pin, w)
    assert code == 0, said
    assert said.endswith(f"3 files, with LICENSE, at {to}")
    assert (to / "kernel.py").read_text() == "print('one')\n", "the pinned commit's"
    assert not (to / "adapters/stdlib/a/test_a.py").exists(), "no tests"
    assert not (to / "adapters/stdlib/b").exists(), "only what the pin names"
    assert (to / "LICENSE").is_file() and (
        to / pin.name
    ).read_bytes() == pin.read_bytes()
    assert willow_pin.problems(to, pin) == []
    monkeypatch.delenv("WILLOW")
    assert willow_pin.default_root(pin, to) == to
    monkeypatch.setenv("WILLOW", str(w))
    assert willow_pin.default_root(pin, to) != to, "WILLOW, set, wins"


def test_a_bundle_is_replaced_whole_and_nothing_else_is_written_over(willow, tmp_path):
    w, pin = willow
    assert willow_pin.repin(w, pin)[0] == 0
    to = tmp_path / "willow"
    assert willow_pin.bundle(to, pin, w)[0] == 0
    (to / "stale.py").write_text("x\n")
    assert willow_pin.bundle(to, pin, w)[0] == 0
    assert not (to / "stale.py").exists()
    other = tmp_path / "mine"
    other.mkdir()
    (other / "notes.txt").write_text("keep\n")
    code, said = willow_pin.bundle(other, pin, w)
    assert code == 2 and "isn't a bundle" in said
    assert (other / "notes.txt").read_text() == "keep\n"


def test_a_bundle_refuses_a_file_the_pin_doesn_t_hold(willow, tmp_path):
    w, pin = willow
    assert willow_pin.repin(w, pin)[0] == 0
    doc = json.loads(pin.read_text())
    doc["files"]["kernel.py"] = "0" * 64
    pin.write_text(json.dumps(doc))
    to = tmp_path / "willow"
    code, said = willow_pin.bundle(to, pin, w)
    assert code == 2 and "kernel.py" in said
    assert not to.exists() and not list(tmp_path.glob(".bundle.*"))


def test_a_bundle_of_another_commit_isn_t_run(willow, tmp_path, monkeypatch):
    w, pin = willow
    assert willow_pin.repin(w, pin)[0] == 0
    to = tmp_path / "willow"
    assert willow_pin.bundle(to, pin, w)[0] == 0
    _commit(w, {"kernel.py": "print('two')\n"})
    assert willow_pin.repin(w, pin)[0] == 0
    monkeypatch.delenv("WILLOW")
    assert willow_pin.default_root(pin, to) != to


def test_a_reach_the_pin_doesnt_hold_is_found():
    import willow_pin

    texts = {
        "adapters/stdlib/a/a.py": (
            'sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "b"))\n'
            'K = Path(__file__).resolve().parents[3] / "kernel.py"\n'
            'O = Path(__file__).parent.parent / "c" / "c.py"\n'
        ),
    }
    tracked = [
        "kernel.py",
        "adapters/stdlib/a/a.py",
        "adapters/stdlib/b/b.py",
        "adapters/stdlib/c/c.py",
    ]
    got = willow_pin.reaches(
        ["kernel.py", "adapters/stdlib/a/a.py"], tracked, lambda r: texts.get(r, "")
    )
    assert got == [
        "adapters/stdlib/a/a.py reaches adapters/stdlib/b",
        "adapters/stdlib/a/a.py reaches adapters/stdlib/c/c.py",
    ], "kernel.py is held; b and c aren't"
    held = willow_pin.reaches(tracked, tracked, lambda r: texts.get(r, ""))
    assert held == []
