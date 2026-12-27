"""A model's card on the record, and whether it answers the same way:
model add (model-card), same-way, and drift (model-drift)."""

from __future__ import annotations

import hashlib
import json

import pytest
from conftest import gguf, rat, rows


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
    box = tmp_path / "box"
    (tmp_path / "box.rat" / "questions.txt").write_text(
        "what goes in biscochitos\nhow do I fix a carburetor\n"
    )
    return box, gguf(tmp_path / "tiny.gguf")


def card(box, weights):
    return box.parent / "box.rat" / "models" / f"{weights.name}.md"


def test_model_add_puts_the_cards_hash_on_the_record(made, server):
    box, w = made
    got = rat("model", "add", "--box", box, "--weights", w, "--runs", server.url)
    assert got.returncode == 0, got.stdout + got.stderr
    text = card(box, w).read_text()
    assert f"runs: {server.url}\n-->" in text
    (row,) = [r for r in rows(box) if r["kind"] == "model-card"]
    assert row["card"] == hashlib.sha256(card(box, w).read_bytes()).hexdigest()
    assert row["name"] == "tiny" and row["runs"] == server.url


def test_a_card_that_cant_go_on_the_record_is_not_kept(made, tmp_path):
    box, _ = made
    nameless = gguf(tmp_path / "nameless.gguf", name=None)
    got = rat("model", "add", "--box", box, "--weights", nameless)
    assert got.returncode == 2
    assert not card(box, nameless).exists()
    assert "model-card" not in [r["kind"] for r in rows(box)]


def test_a_server_off_this_machine_is_refused(made):
    box, w = made
    got = rat(
        "model", "add", "--box", box, "--weights", w, "--runs", "http://example.com/v1"
    )
    assert got.returncode == 2 and "not on this machine" in got.stderr
    assert not card(box, w).exists()


def test_same_way_asks_the_questions_kept_beside_the_box(made, server):
    box, _ = made
    got = rat("same-way", "--box", box, "--url", server.url, "--model", "gemma3:4b",
              "--times", "2")  # fmt: skip
    assert got.returncode == 0, got.stdout + got.stderr
    assert got.stdout.splitlines()[0].startswith(
        "same     2 of 2  what goes in biscochitos"
    )
    assert "not asked  how do I fix a carburetor" in got.stdout
    assert len(server.sent) == 2
    assert "bite" not in [r["kind"] for r in rows(box)]  # nothing goes on the record


def test_same_way_with_no_questions_says_where_to_write_them(made, server):
    box, _ = made
    (box.parent / "box.rat" / "questions.txt").unlink()
    got = rat("same-way", "--box", box, "--url", server.url, "--model", "gemma3:4b")
    assert got.returncode == 2 and "write yours there, one a line" in got.stderr
    assert server.sent == []


def drift(box, verb, server, *more):
    return rat(
        "drift", verb, "--box", box, "--url", server.url, "--model", "gemma3:4b", *more
    )


def test_drift_freezes_once_and_flags_an_answer_that_changed(made, server):
    box, _ = made
    got = drift(box, "freeze", server)
    assert got.returncode == 0, got.stdout + got.stderr
    frozen = box.parent / "box.rat" / "drift" / "gemma3_4b.json"
    assert got.stdout == f"froze 1 answer from gemma3:4b at {frozen}\n"
    assert oct(frozen.parent.stat().st_mode & 0o777) == "0o700"
    again = drift(box, "freeze", server)
    assert again.returncode == 2 and "frozen once" in again.stderr
    assert drift(box, "again", server).returncode == 0
    server.reply = "Butter, and cinnamon [1]."
    got = drift(box, "again", server)
    assert got.returncode == 42 and got.stdout.startswith(
        "drifted    what goes in biscochitos"
    )


def test_drift_holds_the_model_to_its_card(made, server):
    box, w = made
    rat("model", "add", "--box", box, "--weights", w, "--runs", server.url)
    got = drift(box, "freeze", server, "--weights", w)
    assert got.returncode == 0, got.stderr
    frozen = json.loads(
        (box.parent / "box.rat" / "drift" / "gemma3_4b.json").read_text()
    )
    assert frozen["card"] == hashlib.sha256(card(box, w).read_bytes()).hexdigest()
    server.reply = "Butter, and cinnamon [1]."
    got = drift(box, "again", server)  # no card now: a change, never flagged as drift
    assert "nothing is flagged: frozen with card" in got.stdout
    assert got.stdout.rstrip().endswith("asked with no card")


def test_drift_refuses_what_it_cant_do(made, server, tmp_path):
    box, _ = made
    got = drift(box, "again", server)
    assert got.returncode == 2 and "drift freeze first" in got.stderr
    got = drift(box, "freeze", server, "--weights", tmp_path / "never.gguf")
    assert got.returncode == 2 and "isn't a model added" in got.stderr
    assert rat("drift", "thaw", "--box", box).returncode == 2
    assert server.sent == []
