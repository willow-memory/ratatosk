"""runtime.py model and suggest's tiers: a model in this program only on a
weights file whose card was kept, then a model server on this machine."""

from __future__ import annotations

import os

import pytest
from conftest import NOW, claims, gguf, rat, rows


@pytest.fixture
def made(tmp_path):
    notes = tmp_path / "notes"
    notes.mkdir()
    (notes / "kitchen.txt").write_text(
        "Biscochitos: lard, not butter, and anise seed.\n"
    )
    got = rat(
        "start", "--box", tmp_path / "box", "--key", tmp_path / "key", "--pile", notes
    )
    assert got.returncode == 0, got.stderr
    return tmp_path / "box", gguf(tmp_path / "tiny.gguf")


def add(box, weights):
    return rat("model", "add", "--box", box, "--weights", weights)


def card(box, weights):
    return box.parent / "box.rat" / "models" / f"{weights.name}.md"


def test_a_weights_file_is_added_once_by_its_card(made):
    box, w = made
    got = add(box, w)
    assert got.returncode == 0, got.stderr
    text = card(box, w).read_text()
    assert "file: tiny.gguf" in text and "architecture: llama" in text
    assert rat("models", "--box", box).stdout.startswith("tiny.gguf  sha256=")
    again = add(box, w)
    assert again.returncode == 2 and "is added once" in again.stderr


def test_what_isnt_a_weights_file_gets_no_card(made, tmp_path):
    box, _ = made
    noise = tmp_path / "noise.bin"
    noise.write_bytes(os.urandom(512))
    got = add(box, noise)
    assert got.returncode == 42 and "not a weights file" in got.stdout
    assert not card(box, noise).exists()


def test_models_says_when_there_are_none(made):
    box, _ = made
    got = rat("models", "--box", box)
    assert got.returncode == 42 and got.stdout.startswith("no model added")


@pytest.mark.parametrize(
    "argv", [["add"], ["add", "--box", "b"], ["drop", "--box", "b"]]
)
def test_a_bad_model_command_is_refused(argv):
    got = rat("model", *argv)
    assert got.returncode == 2
    assert "model add --box BOX (--weights FILE [--runs URL] | --ollama TAG|all)" in got.stderr  # fmt: skip


def suggest(box, *argv):
    return rat("suggest", "--box", box, *argv, *NOW, "what goes in biscochitos")


def test_weights_never_added_are_never_loaded(made, server):
    box, w = made
    got = suggest(box, "--weights", w, "--url", server.url, "--model", "gemma3:4b")
    assert got.returncode == 2 and "isn't a model added to this box" in got.stderr
    assert server.sent == [] and "bite" not in [r["kind"] for r in rows(box)]


def test_weights_that_changed_since_are_never_loaded(made, server):
    box, w = made
    add(box, w)
    w.write_bytes(w.read_bytes() + b"\0")
    got = suggest(box, "--weights", w, "--url", server.url, "--model", "gemma3:4b")
    assert got.returncode == 2 and "isn't the file its card describes" in got.stderr
    assert "differs" in got.stdout
    assert server.sent == [] and "bite" not in [r["kind"] for r in rows(box)]


def test_with_no_llama_cpp_the_tier_says_so(made, server, monkeypatch):
    box, w = made
    add(box, w)
    monkeypatch.setenv("RAT_PYTHON", os.environ.get("RAT_NO_LLAMA_PYTHON", "python3"))
    got = suggest(box, "--weights", w, "--url", server.url, "--model", "gemma3:4b")
    if "## in this program" in got.stdout and got.returncode == 42:
        pytest.skip(
            "this Python has llama-cpp-python: RAT_NO_LLAMA_PYTHON names one without"
        )
    assert got.stdout.startswith("## in this program\n")
    assert got.returncode == 2 and "llama-cpp-python" in got.stderr


@pytest.fixture
def llama():
    py = os.environ.get("RAT_PYTHON")
    if not py:
        pytest.skip("RAT_PYTHON names no Python with llama-cpp-python")
    return py


def test_a_model_that_wont_load_passes_to_the_server(made, server, llama):
    box, w = made  # a header and no tensors: llama.cpp won't load it
    add(box, w)
    got = suggest(box, "--weights", w, "--url", server.url, "--model", "gemma3:4b")
    assert got.returncode == 0, got.stdout + got.stderr
    first, second = got.stdout.split("## a model server on this machine\n")
    assert first.startswith("## in this program\n")
    assert second.startswith("Lard, not butter [1].\npass  proposal:")
    assert [s["model"] for s in server.sent] == ["gemma3:4b"]


def test_real_weights_in_this_program(made, llama):
    """RAT_WEIGHTS names a real GGUF; it answers, checked: what it proposes
    was held to the passages it cites, and what it doesn't is struck or
    cites nothing."""
    box, _ = made
    real = os.environ.get("RAT_WEIGHTS")
    if not real:
        pytest.skip("RAT_WEIGHTS names no GGUF")
    from pathlib import Path

    assert add(box, Path(real)).returncode == 0
    got = suggest(
        box, "--weights", real, "--url", "http://127.0.0.1:9/v1", "--model", "m"
    )
    assert got.stdout.startswith("## in this program\n"), got.stdout + got.stderr
    assert got.returncode in (0, 42)
    mine = got.stdout.split("## a model server on this machine\n")[0]
    if got.returncode == 0:
        assert claims(box)[-1].endswith(", held to them by sentence-check")
    else:
        assert "struck: " in mine or "cited no passage" in mine, mine
