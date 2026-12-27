"""suggest weighs the chat against each model's window before it is sent
(Willow's local-model, by model-window): never a cut chat."""

from __future__ import annotations

from conftest import NOW, Server, claims, rat, rows


def suggest(box, *argv):
    return rat("suggest", "--box", box, *argv, *NOW, "what goes in biscochitos")


def test_a_chat_that_fits_is_sent_and_nothing_is_said(box, server):
    got = suggest(box, "--url", server.url, "--model", "gemma3:4b")
    assert got.returncode == 0 and got.stderr == ""


def test_a_window_too_small_sends_nothing_and_says_why(box, server):
    server.n_ctx = 300
    got = suggest(box, "--url", server.url, "--model", "gemma3:4b")
    assert got.returncode == 42
    assert got.stdout.startswith(f"not asked: gemma3:4b at {server.url} is too small")
    assert got.stdout.rstrip().endswith("never a cut chat")
    assert server.sent == []
    assert [r["kind"] for r in rows(box)].count("bite") == 1


def test_the_ladder_steps_to_a_server_whose_window_holds_it(box):
    small, big = Server(offered=("tiny",)), Server(offered=("roomy",))
    small.n_ctx = 300
    try:
        got = suggest(box, "--url", small.url, "--url", big.url, "--model", "tiny",
                      "--model", "roomy")  # fmt: skip
        assert got.returncode == 0, got.stdout + got.stderr
        assert got.stdout.startswith(
            f"stepped: tiny at {small.url} too small for this chat"
        )
        assert small.sent == [] and [s["model"] for s in big.sent] == ["roomy"]
        assert "roomy" in claims(box)[-1]
    finally:
        small.http.shutdown()
        big.http.shutdown()


def test_ctx_says_the_window(box, server):
    got = suggest(box, "--url", server.url, "--model", "gemma3:4b", "--ctx", "300")
    assert got.returncode == 42 and "its window holds 300" in got.stdout
    assert server.sent == []
