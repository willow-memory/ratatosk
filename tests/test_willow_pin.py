"""willow_pin.py, against a Willow git made in a temporary folder."""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest

import willow_pin

FILES = ["kernel.py", "adapters/stdlib/a/a.py"]


def _git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True,
                          check=True).stdout.strip()  # fmt: skip


@pytest.fixture
def made(tmp_path):
    """A Willow git with two commits, and a pin of the first."""
    if shutil.which("git") is None:
        pytest.skip("git is not on PATH")
    w = tmp_path / "Willow"
    (w / "adapters/stdlib/a").mkdir(parents=True)
    _git(w, "init", "-q")
    _git(w, "config", "user.email", "t@example.invalid")
    _git(w, "config", "user.name", "t")
    (w / "kernel.py").write_text("print('one')\n")
    (w / "adapters/stdlib/a/a.py").write_text("A = 1\n")
    _git(w, "add", "-A")
    _git(w, "commit", "-qm", "one")
    first = _git(w, "rev-parse", "HEAD")
    (w / "kernel.py").write_text("print('two')\n")
    _git(w, "commit", "-qam", "two")
    pin = tmp_path / "pin.json"
    files = {f: willow_pin.sha(_git(w, "show", f"{first}:{f}").encode() + b"\n") for f in FILES}
    pin.write_text(json.dumps({"commit": first, "files": files}))
    return w, first, pin


def test_a_true_pin_has_no_problems_and_is_copied_from_git_not_the_files(made, tmp_path):
    w, first, pin = made
    assert willow_pin.problems(w, pin) == []
    root = willow_pin.copy(w, pin, into=tmp_path / "c")
    assert root.name == first
    assert (root / "kernel.py").read_text() == "print('one')\n"  # not the checkout's 'two'
    assert (root / "adapters/stdlib/a/a.py").read_text() == "A = 1\n"


def test_a_copy_changed_by_hand_is_made_again(made, tmp_path):
    w, _, pin = made
    root = willow_pin.copy(w, pin, into=tmp_path / "c")
    (root / "kernel.py").write_text("print('edited')\n")
    assert willow_pin.copy(w, pin, into=tmp_path / "c") == root
    assert (root / "kernel.py").read_text() == "print('one')\n"


def test_a_pin_that_differs_names_the_file_and_nothing_is_copied(made, tmp_path):
    w, _, pin = made
    doc = json.loads(pin.read_text())
    doc["files"]["kernel.py"] = "0" * 64
    pin.write_text(json.dumps(doc))
    found = willow_pin.problems(w, pin)
    assert len(found) == 1 and found[0].startswith("kernel.py: hashes to")
    with pytest.raises(ValueError, match="kernel.py"):
        willow_pin.copy(w, pin, into=tmp_path / "c")
    assert not (tmp_path / "c").exists()


def test_a_git_without_the_commit_is_named(made, tmp_path):
    _, _, pin = made
    other = tmp_path / "other"
    other.mkdir()
    _git(other, "init", "-q")
    assert "no Willow git there holds commit" in willow_pin.problems(other, pin)[0]


def test_repin_moves_on_purpose_and_says_what_moved(made):
    w, first, pin = made
    assert willow_pin.repin(w, first, pin).endswith("nothing moved")
    said = willow_pin.repin(w, "HEAD", pin)
    assert said.endswith("changed kernel.py")
    assert willow_pin.problems(w, pin) == []
    assert json.loads(pin.read_text())["commit"] == _git(w, "rev-parse", "HEAD")


def test_the_pin_rat_carries_holds():
    assert willow_pin.problems() == []
    assert set(willow_pin.load()["files"]) == {
        "kernel.py",
        "adapters/stdlib/openai-compatible/openai_compatible.py",
        "adapters/stdlib/local-model/local_model.py",
        "adapters/stdlib/model-window/model_window.py",
    }
