"""runtime.py: every verb is Willow's, run from the pinned files."""

from __future__ import annotations

import json
import os
import subprocess
import sys

from conftest import NOW, ROOT, claims, rat, rows


def suggest(box, *argv):
    return rat("suggest", "--box", box, *argv, *NOW, "what goes in biscochitos")


def test_suggest_suggests_from_the_box_and_waits_on_the_seal(box, server):
    got = suggest(box, "--url", server.url, "--model", "gemma3:4b")
    assert got.returncode == 0, got.stdout + got.stderr
    assert got.stdout.startswith("Lard, not butter [1].\npass  proposal:")
    assert "waiting on your seal" in got.stdout
    assert [r["kind"] for r in rows(box)][-2:] == ["bite", "proposal"]
    assert not any(r["kind"] == "seal" for r in rows(box))  # nothing here seals
    assert "gemma3:4b" in claims(box)[-1]


def test_only_the_served_passage_reaches_the_model(box, server):
    suggest(box, "--url", server.url, "--model", "gemma3:4b")
    sent = json.dumps(server.sent)
    assert "anise seed" in sent and str(box) not in sent


def test_the_ladder_steps_and_the_question_is_bitten_once(box, server):
    server.fail["qwen3:8b"] = 503
    got = suggest(
        box, "--url", server.url, "--model", "qwen3:8b", "--model", "gemma3:4b"
    )
    assert got.returncode == 0, got.stdout + got.stderr
    assert got.stdout.startswith(
        f"stepped: qwen3:8b at {server.url} overloaded; asking gemma3:4b\n"
    )
    assert [r["kind"] for r in rows(box)].count("bite") == 1
    assert "gemma3:4b" in claims(box)[-1]


def test_a_question_the_box_cant_answer_never_reaches_a_model(box, server):
    got = rat("suggest", "--box", box, "--url", server.url, "--model", "gemma3:4b", *NOW,
              "how do I rebuild a carburetor")  # fmt: skip
    assert got.returncode == 42
    assert server.sent == []


def test_a_url_off_this_machine_is_refused_before_anything_is_sent(box):
    got = suggest(box, "--url", "http://example.com/v1", "--model", "gemma3:4b")
    assert got.returncode == 2
    assert "not on this machine" in got.stdout + got.stderr


def test_servers_and_window_ask_the_server(server):
    got = rat("servers", "--url", server.url)
    assert got.returncode == 0 and got.stdout.split() == [
        "given",
        server.url,
        "gemma3:4b,",
        "qwen3:8b",
    ]
    got = rat("window", "--url", server.url, "--model", "gemma3:4b")
    assert got.returncode == 0
    assert got.stdout == "gemma3:4b: 4096 tokens, from llama.cpp's /props, n_ctx\n"


def test_no_server_running_is_42():
    closed = "http://127.0.0.1:9/v1"
    assert rat("servers", "--url", closed).returncode == 42
    assert rat("window", "--url", closed, "--model", "x").returncode == 42


def test_a_bad_command_line_is_refused_naming_rat():
    got = rat("suggest", "--nonsense")
    assert got.returncode == 2 and "runtime.py suggest" in got.stderr
    assert rat("seal").returncode == 2
    assert rat().returncode == 2


def test_nothing_runs_on_a_willow_that_differs(tmp_path, monkeypatch, server):
    import runtime
    import willow_pin

    real = willow_pin.problems

    pin = json.loads(willow_pin.PIN.read_text())
    pin["files"]["kernel.py"] = "0" * 64
    bad = tmp_path / "pin.json"
    bad.write_text(json.dumps(pin))
    monkeypatch.setattr(willow_pin, "problems", lambda root, pin=bad: real(root, pin))
    assert runtime.main(["servers", "--url", server.url]) == runtime.PIN_FAILED
    assert server.sent == []


def test_suggest_on_a_real_model_when_one_runs(box):
    """RAT_MODEL_URL and RAT_MODEL name a real model on this machine; with
    none this says so and skips."""
    import os

    import pytest

    url, model = os.environ.get("RAT_MODEL_URL"), os.environ.get("RAT_MODEL")
    if not url or not model:
        pytest.skip("no real model named (RAT_MODEL_URL, RAT_MODEL)")
    got = suggest(box, "--url", url, "--model", model)
    assert got.returncode in (0, 42), got.stdout + got.stderr
    assert [r["kind"] for r in rows(box)].count("bite") == 1
    if got.returncode == 0:
        assert "waiting on your seal" in got.stdout


def test_what_suggest_prints_goes_through_privacy(box, server):
    server.reply = "Lard, not butter [1]; call 505-555-0142."
    got = suggest(box, "--url", server.url, "--model", "gemma3:4b")
    assert got.returncode == 42  # struck too: the number is no passage's
    assert "505-555-0142" not in got.stdout and "[withheld: phone]" in got.stdout
    assert "withheld by privacy: 1 phone" in got.stderr


def test_suggest_always_holds_the_answer_to_its_passages(box, server):
    import json as _json

    server.reply = _json.dumps({"answer": "Butter and cinnamon.", "cites": [1]})
    got = suggest(box, "--url", server.url, "--model", "gemma3:4b", "--checked")
    assert got.returncode == 42
    assert (
        "struck: cinnamon is in no passage it cites; proposed to no one" in got.stdout
    )
    assert server.sent[0]["response_format"]["type"] == "json_schema"
    assert "proposal" not in [r["kind"] for r in rows(box)]


def test_first_makes_the_box_once_and_a_model_suggests(tmp_path, server):
    pile = tmp_path / "notes"
    pile.mkdir()
    (pile / "recipes.txt").write_text(
        "Biscochitos: lard, not butter, and anise seed.\n"
    )
    home = tmp_path / "home"

    def first(*argv):
        return subprocess.run(
            [sys.executable, str(ROOT / "runtime.py"), "first", *map(str, argv)],
            capture_output=True, text=True, encoding="utf-8", cwd=ROOT, check=False,
            env={**os.environ, "RAT_HOME": str(home)},
        )  # fmt: skip

    got = first(pile, "--url", server.url, "--model", "gemma3:4b")
    assert got.returncode == 0, got.stdout + got.stderr
    (box,) = home.glob("notes-*/box")
    assert (box / "kernel.json").is_file() and "read where it is" in got.stdout
    assert f"server {server.url}" in got.stdout or server.url in got.stdout
    assert "next   python runtime.py first" in got.stdout
    got = first(
        pile, "--url", server.url, "--model", "gemma3:4b", "what goes in biscochitos"
    )
    assert got.returncode == 0, got.stdout + got.stderr
    assert "made before" in got.stdout, "the box made before is used"
    assert "gemma3:4b suggests" in got.stdout and "Lard, not butter [1]." in got.stdout
    assert "waiting on your seal" in got.stdout
    assert not any(r["kind"] == "seal" for r in rows(box))


def test_first_with_no_model_shows_the_passages(tmp_path):
    pile = tmp_path / "notes"
    pile.mkdir()
    (pile / "garden.md").write_text("The first frost comes in late October.\n")
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "first", str(pile),
         "--url", "http://127.0.0.1:9", "when does the first frost come"],
        capture_output=True, text=True, encoding="utf-8", cwd=ROOT, check=False,
        env={**os.environ, "RAT_HOME": str(tmp_path / "home")},
    )  # fmt: skip
    assert got.returncode == 0, got.stdout + got.stderr
    assert "server none running here" in got.stdout
    assert "  garden.md:1  The first frost comes in late October." in got.stdout
    assert "{" not in got.stdout, "lines, not the kernel's JSON"
