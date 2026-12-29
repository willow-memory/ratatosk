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
    assert (
        "cites  [1] recipes.txt:1  Biscochitos: lard, not butter, and anise seed."
        in got.stdout
    ), "what the answer cites, under it, to judge it by"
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


def gguf(path, context=32768, layers=28, heads=28, kv=4, width=3584, pad=0):
    """A GGUF file holding only the header serve reads, PAD bytes after it."""
    import struct

    def text(t):
        b = t.encode()
        return struct.pack("<Q", len(b)) + b

    pairs = [("general.architecture", 8, text("qwen2")),
             ("qwen2.context_length", 4, struct.pack("<I", context)),
             ("qwen2.block_count", 4, struct.pack("<I", layers)),
             ("qwen2.attention.head_count", 4, struct.pack("<I", heads)),
             ("qwen2.attention.head_count_kv", 4, struct.pack("<I", kv)),
             ("qwen2.embedding_length", 4, struct.pack("<I", width)),
             ("tokenizer.ggml.tokens", 9, struct.pack("<IQ", 8, 2) + text("a") + text("b")),
             ("tokenizer.ggml.scores", 9, struct.pack("<IQ", 6, 2) + struct.pack("<ff", 0, 0))]  # fmt: skip
    body = b"GGUF" + struct.pack("<IQQ", 3, 0, len(pairs))
    for k, t, v in pairs:
        body += text(k) + struct.pack("<I", t) + v
    path.write_bytes(body + b"\0" * pad)
    return path


def test_the_gguf_header_is_read_and_the_server_sized(tmp_path):
    import runtime

    w = gguf(tmp_path / "m.gguf", pad=1000)
    meta = runtime.gguf_meta(w)
    assert (
        meta["qwen2.context_length"] == 32768 and meta["tokenizer.ggml.tokens"] is None
    )
    cache = 2 * 28 * 8192 * 4 * 128 * 2  # keys and values, 16-bit, every layer
    assert (
        runtime.serving_bytes(w, meta, 8192)
        == w.stat().st_size + cache + runtime.SERVING
    )
    (tmp_path / "cut.gguf").write_bytes(w.read_bytes()[:60])
    assert runtime.gguf_meta(tmp_path / "cut.gguf") is None
    assert runtime.gguf_meta(tmp_path / "m.gguf.txt") is None


def fake_python(tmp_path, has_server=True):
    """A stand-in Python: `-c` says whether llama-cpp-python's server is
    there; `-m` writes the arguments it was given and exits."""
    script = tmp_path / "py"
    said = tmp_path / "argv.txt"
    script.write_text(
        "#!/bin/sh\n"
        f'if [ "$1" = "-c" ]; then exit {0 if has_server else 1}; fi\n'
        f'printf "%s\\n" "$@" > {said}\n'
    )
    script.chmod(0o755)
    return script, said


def test_serve_runs_llama_cpp_python_on_this_machine_weights_not_mapped(tmp_path):
    if os.name != "posix":
        return
    weights = gguf(tmp_path / "coder7b.gguf")
    py, said = fake_python(tmp_path)
    got = rat("serve", weights, "--port", "8084", "--python", py)
    assert got.returncode == 0, got.stderr
    assert "serve  coder7b at http://127.0.0.1:8084/v1, window 8192" in got.stdout
    argv = said.read_text().splitlines()
    assert argv[:2] == ["-m", "llama_cpp.server"]
    pairs = dict(zip(argv[2::2], argv[3::2]))
    assert pairs == {"--model": str(weights), "--model_alias": "coder7b",
                     "--host": "127.0.0.1", "--port": "8084", "--n_ctx": "8192",
                     "--use_mmap": "false", "--logits_all": "false"}  # fmt: skip


def test_serve_refuses_what_it_cant_start(tmp_path, monkeypatch, capsys):
    if os.name != "posix":
        return
    import runtime

    weights = gguf(tmp_path / "coder7b.gguf", context=4096)
    py, said = fake_python(tmp_path)
    assert (
        "is not a .gguf file"
        in rat("serve", tmp_path / "notes.txt", "--python", py).stderr
    )
    assert (
        "whole numbers" in rat("serve", weights, "--ctx", "big", "--python", py).stderr
    )
    bare, _ = fake_python(tmp_path / "..", has_server=False)
    assert (
        "hasn't llama-cpp-python's server"
        in rat("serve", weights, "--python", bare).stderr
    )
    assert (
        "past the 4096 coder7b.gguf was trained for"
        in rat("serve", weights, "--python", py).stderr
    )
    (tmp_path / "junk.gguf").write_bytes(b"not a model")
    assert (
        "doesn't read as GGUF"
        in rat("serve", tmp_path / "junk.gguf", "--python", py).stderr
    )
    monkeypatch.setattr(runtime, "memory_free", lambda: 500)
    assert (
        runtime.serve([str(weights), "--ctx", "4096", "--python", str(py)])
        == runtime.REFUSED
    )
    err = capsys.readouterr().err
    assert (
        "at window 4096 needs about 2.2 GB" in err
        and "0.0 GB free; nothing was started" in err
    )
    assert not said.exists()


def test_serve_starts_again_a_server_the_machine_killed(tmp_path):
    if os.name != "posix":
        return
    weights = gguf(tmp_path / "coder7b.gguf")
    runs = tmp_path / "runs"
    py = tmp_path / "py"
    py.write_text(  # killed twice, as the machine would, then ends itself
        "#!/bin/sh\n"
        'if [ "$1" = "-c" ]; then exit 0; fi\n'
        f"echo x >> {runs}\n"
        f"if [ $(wc -l < {runs}) -le 2 ]; then kill -9 $$; fi\n"
    )
    py.chmod(0o755)
    got = rat("serve", weights, "--python", py)
    assert got.returncode == 0, got.stdout + got.stderr
    assert got.stdout.count("the server was killed (signal 9") == 2
    assert "starting it again, 2 of 3" in got.stdout
    assert len(runs.read_text().splitlines()) == 3
    runs.unlink()
    py.write_text('#!/bin/sh\nif [ "$1" = "-c" ]; then exit 0; fi\nkill -9 $$\n')
    got = rat("serve", weights, "--python", py)
    assert "killed 4 times; not started again" in got.stdout and got.returncode == 137


def test_serve_says_a_build_for_another_cpu_and_starts_nothing_again(tmp_path):
    """An illegal instruction (signal 4) is a build for another CPU, not a
    lack of memory, and starting it again ends the same way (2026-12-27: a
    container moved to another machine, and serve said "out of memory, most
    likely" four times)."""
    if os.name != "posix":
        return
    weights = gguf(tmp_path / "coder7b.gguf")
    runs = tmp_path / "runs"
    py = tmp_path / "py"
    py.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "-c" ]; then exit 0; fi\n'
        f"echo x >> {runs}\n"
        "kill -4 $$\n"
    )
    py.chmod(0o755)
    got = rat("serve", weights, "--python", py)
    assert len(runs.read_text().splitlines()) == 1, got.stdout
    assert "out of memory" not in got.stdout
    assert "an instruction this CPU hasn't" in got.stdout, got.stdout
    assert "--no-binary llama-cpp-python" in got.stdout
    assert got.returncode == 132


def test_the_passages_an_answer_cites_are_numbered_as_it_was_sent_them(
    monkeypatch, capsys
):
    """openai-compatible numbers the passages with echoes left out, so [1]
    is the first one not an echo; a cite on any line of the reply counts."""
    from pathlib import Path

    import runtime

    monkeypatch.setattr(runtime, "read", lambda box, q: {"served": [
        {"where": "a.md:1", "text": "echo", "echo": True},
        {"where": "b.md:2", "text": "the one sent first"},
        {"where": "c.md:3", "text": "the one sent second"}]})  # fmt: skip
    runtime.cited(Path("box"), "q", "stepped: tiny\nX is so [1], and Y [2].\n")
    out = capsys.readouterr().out
    assert "cites  [1] b.md:2  the one sent first" in out
    assert "cites  [2] c.md:3  the one sent second" in out
    assert "a.md:1" not in out
