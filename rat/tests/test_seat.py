"""seat.py, `rat code`: a model changes code one action at a time, held by
Willow's hooks, and every change waits on the person's yes. The model is
the stand-in server; each test scripts its replies and the person's."""

from __future__ import annotations

import json
import re
import subprocess
import sys

import pytest
import runtime
import seat
from conftest import ROOT, gguf, rat

NET = '''RETRY_LIMIT = 3


def fetch(url):
    """Fetch url, retrying up to RETRY_LIMIT times."""
    for _ in range(RETRY_LIMIT):
        pass
'''


@pytest.fixture
def repo(tmp_path):
    """A repository, and a box `start` made over it."""
    r = tmp_path / "repo"
    (r / "src").mkdir(parents=True)
    (r / "src" / "net.py").write_text(NET)
    (r / "README.md").write_text("# demo\nThe retry limit lives in net.py.\n")
    got = rat(
        "start", "--box", tmp_path / "box", "--key", tmp_path / "key", "--mirror", r
    )
    assert got.returncode == 0, got.stderr
    return r


def act(tool: str, why: str = "next", **args) -> str:
    return json.dumps({"why": why, "tool": tool, **args})


def code(
    repo, server, *lines, steps=None, more=(), hand=False, model="gemma3:4b"
) -> subprocess.CompletedProcess:
    """`rat code` in REPO, the person typing LINES (the task, then each
    answer), the model the stand-in; a stuck sitting hands its tests to fix
    only with HAND, since the stand-in's replies are the seat's, not fix's."""
    more = [
        *(["--steps", str(steps)] if steps else []),
        *more,
        *([] if hand or "--mend" in more else ["--hand", "no"]),
    ]
    return subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "code", "--box", repo.parent / "box",
         "--url", server.url, "--model", model, "--to", repo, *more],
        input="".join(f"{s}\n" for s in lines), capture_output=True, text=True,
        encoding="utf-8", cwd=ROOT, check=False,
    )  # fmt: skip


def told(server, n: int = -1) -> str:
    """What the model was last told, in request N."""
    return server.sent[n]["messages"][-1]["content"]


READ = act("Read", path="src/net.py")
EDIT = act("Edit", path="src/net.py", old="RETRY_LIMIT = 3", new="RETRY_LIMIT = 5")
DONE = act("Done", say="Raised the retry limit to 5.")


def test_a_task_read_edited_on_your_yes_and_done(repo, server):
    server.replies = [READ, EDIT, DONE]
    got = code(repo, server, "raise the retry limit to 5", "y")
    assert got.returncode == 0, got.stdout + got.stderr
    assert (repo / "src" / "net.py").read_text().startswith("RETRY_LIMIT = 5\n")
    out = got.stdout
    for said in ("look   3 places hold its words", "read   src/net.py", "edit   src/net.py",
                 "-RETRY_LIMIT = 3", "+RETRY_LIMIT = 5", "allow? [y/N]",
                 "done   Raised the retry limit to 5.",
                 "result 1 file changed: src/net.py"):  # fmt: skip
        assert said in out, (said, out)
    first = server.sent[0]["messages"]
    assert "src/net.py:1\nRETRY_LIMIT = 3" in first[-1]["content"], (
        "the kernel looked first"
    )
    assert first[0]["role"] == "system" and "one JSON action" in first[0]["content"]
    fmt = server.sent[0]["response_format"]
    assert fmt["type"] == "json_schema"
    assert {a["properties"]["tool"]["enum"][0] for a in fmt["json_schema"]["schema"]["anyOf"]} == {
        "Search", "Read", "Glob", "Ask", "Edit", "Write", "Bash", "Done"}  # fmt: skip
    assert told(server, 1).startswith("Result:\n1\tRETRY_LIMIT = 3")
    assert "Edited src/net.py" in told(server, 2)


def test_a_task_ends_with_whether_the_tests_pass(repo, server):
    """2026-12-19: 'done' and a result, and no word on the tests."""
    (repo / "tests").mkdir(exist_ok=True)
    (repo / "tests" / "test_one.py").write_text("def test_one():\n    assert True\n")
    server.replies = [READ, EDIT, DONE]
    got = code(repo, server, "raise the retry limit to 5", "y", hand=True).stdout
    assert re.search(r"  result 1 file changed: src/net.py\n  tests  all pass \(.+\)\n", got), got  # fmt: skip
    (repo / "tests" / "test_never.py").write_text("def test_never():\n    assert 1 == 2\n")  # fmt: skip
    server.replies = [READ, act("Edit", path="src/net.py", old="RETRY_LIMIT = 5", new="RETRY_LIMIT = 6"), DONE]  # fmt: skip
    got = code(repo, server, "raise the retry limit to 6", "y", hand=True).stdout
    assert re.search(r"  tests  1 still fails \(.+\)\n", got), got
    assert "tests  all pass" not in got


def test_with_no_tests_it_says_so(tmp_path, server):
    r = tmp_path / "bare"
    r.mkdir()
    (r / "a.py").write_text("LIMIT = 3\n")
    assert rat("start", "--box", tmp_path / "box", "--key", tmp_path / "key",
               "--mirror", r).returncode == 0  # fmt: skip
    server.replies = [act("Read", path="a.py"),
                      act("Edit", path="a.py", old="LIMIT = 3", new="LIMIT = 4"), DONE]  # fmt: skip
    got = code(r, server, "raise the limit to 4", "y").stdout
    assert "  tests  none here, so only your own reading says it's right" in got, got


def test_what_the_model_was_told_and_replied_is_kept(repo, server):
    """2026-12-19: an edit was turned away and which refusal it was isn't
    known, since a sitting kept no record of what the model was told."""
    server.replies = [READ, EDIT, DONE]
    got = code(repo, server, "raise the retry limit to 5", "n")
    d = repo.parent / "box.rat" / "told"
    (f,) = d.iterdir()
    text = f.read_text(encoding="utf-8")
    assert f"what the model was told, and replied: {f}" in got.stdout
    assert [s.split(" · ")[0] for s in text.splitlines() if s.startswith("═══")] == [
        "═══ 1", "═══ 2", "═══ 3"]  # fmt: skip
    for req in server.sent:
        for m in req["messages"]:
            assert text.count(m["content"]) >= 1, m
    assert text.count(server.sent[0]["messages"][0]["content"]) == 1, "said once"
    assert f"── replied\n{READ}" in text and "said no to this edit" in text
    server.replies = [act("Done", say="It is 3.")]
    for i in range(25):
        (d / f"2026-01-01-0000{i:02d}-abcdef.txt").write_text("old")
    (d / "mine.txt").write_text("a note of the person's")
    code(repo, server, "what is the retry limit?")
    assert f.is_file() and (d / "mine.txt").is_file()
    assert len(list(d.glob("*-*.txt"))) == 20, "the newest are kept"


def test_an_ask_the_server_fails_is_kept_too(repo, server):
    server.fail = {"gemma3:4b": 500}
    code(repo, server, "raise the retry limit to 5")
    (f,) = (repo.parent / "box.rat" / "told").iterdir()
    assert "── replied\n(no reply: 500)" in f.read_text(encoding="utf-8")


def test_no_is_no_and_the_model_is_told(repo, server):
    server.replies = [READ, EDIT, DONE]
    got = code(repo, server, "raise the retry limit to 5", "n")
    assert got.returncode == 0, got.stdout
    assert (repo / "src" / "net.py").read_text() == NET
    assert "said no to this edit" in told(server)
    assert "done   Raised the retry limit to 5." in got.stdout, "the model's word"
    assert "result nothing in the repository changed" in got.stdout, (
        "code's word beside it: a Done after a no changed nothing"
    )


def test_a_task_in_prose_is_looked_for_by_its_code_names(repo, server):
    """The kernel serves a passage holding HOLD of a bite's words; a task in
    prose holds few the code does, and `look` found nothing for "add a test
    for by_category with an empty list" (2026-12-19). Its code's names are
    then asked alone."""
    import seat

    task = "add careful assertions everywhere covering RETRY_LIMIT behaviour"
    assert seat.code_names(task) == "RETRY_LIMIT"
    assert seat.code_names("add smallest(items) beside os.path and getFiles") == (
        "smallest os.path getFiles"
    )
    assert seat.code_names("raise the retry limit to 5") == ""
    import runtime

    assert runtime.read(repo.parent / "box", task)["state"] == "empty", (
        "the task's own bite finds nothing"
    )
    server.replies = [DONE]
    got = code(repo, server, task)
    assert "look   no places" not in got.stdout, got.stdout
    assert "src/net.py:1\nRETRY_LIMIT = 3" in server.sent[0]["messages"][-1]["content"]


def test_a_paste_waits_for_enter_and_is_one_task():
    """Plain input() took each newline of a paste as Enter: the first line ran
    as the task before it could be cut (2026-12-19). With line_editing, a
    terminal's bracketed paste waits for Enter and comes back whole."""
    pty = pytest.importorskip("pty")
    pytest.importorskip("readline")
    import os
    import select
    import time

    child = (
        f"import sys; sys.path.insert(0, {str(ROOT)!r})\n"
        "import seat; seat.line_editing()\n"
        "print('GOT', repr(input('> ')), flush=True)\n"
    )
    pid, fd = pty.fork()
    if pid == 0:  # pragma: no cover - the child
        os.execv(sys.executable, [sys.executable, "-c", child])

    def said(wait: float) -> bytes:
        out, end = b"", time.monotonic() + wait
        while time.monotonic() < end:
            if select.select([fd], [], [], 0.1)[0]:
                try:
                    out += os.read(fd, 4096)
                except OSError:
                    break
        return out

    said(1.0)
    os.write(fd, b"\x1b[200~first line\nsecond line\x1b[201~")
    assert b"GOT" not in said(0.8), "a paste doesn't run before Enter"
    os.write(fd, b"\r")
    assert b"GOT 'first line\\nsecond line'" in said(2.0)
    os.waitpid(pid, 0)


def test_a_no_with_a_word_tells_the_model_that_word(repo, server):
    """With the CLI's third choice, a no carries the person's word: the 7B,
    told only no, gave up at once (2026-12-19)."""
    import seat
    import view

    said: list[str] = []
    cli = view.Cli(out=said.append, color=False)
    s = seat.Seat.__new__(seat.Seat)
    answers = iter(["3", "use plain asserts"])
    s.say, s.answer = cli, lambda prompt: next(answers)
    assert s.allowed(DIFF_SHOWN) is False
    assert (
        s.no("edit") == "The person said no to this edit. They said: use plain asserts"
    )
    s.answer = lambda prompt: "2"
    assert s.allowed(DIFF_SHOWN) is False
    assert s.no("edit").endswith("Don't make it again; Done, or another way.")


DIFF_SHOWN = "  --- a/src/net.py\n  +++ b/src/net.py\n  @@ -1,1 +1,1 @@\n  -A\n  +B"


def test_the_models_word_for_each_step_is_said(repo, server):
    server.replies = [act("Read", why="to see the limit", path="src/net.py"), DONE]
    got = code(repo, server, "raise the retry limit to 5")
    assert "  thinks to see the limit\n  read   src/net.py" in got.stdout


def test_a_sitting_opens_by_saying_where_it_is_and_what_it_has(repo):
    """Claude Code, Gemini's CLI and Cursor each say where they are, what
    runs and what they have before the first task; the owner's word
    (2026-12-19): so should a local one whose models are swapped on cards."""
    import view

    said: list[str] = []
    s = a_seat(repo, seat_root())
    s.say = view.Cli(out=said.append, color=False)
    s.whose, s.where = "", "its server didn't say"
    rows = dict(s.about())
    assert rows["where"] == f"{s.repo} · not a git repository"
    assert rows["files"] == "1 Python file · 0 test files"
    assert rows["model"] == "m at http://127.0.0.1:9"
    assert rows["card"].startswith("none for this model: model add --ollama TAG")
    assert rows["runs"].startswith("steps 25 · stuck after 4 · flips 2 · mend lines 3")
    assert rows["hooks"].startswith("6 run · 0 sealed by you")
    s.welcome()
    text = "\n".join(said)
    assert (
        "✻ rat code" in text and "where  " in text and "/model to switch models" in text
    )


def test_the_sittings_own_commands_ask_no_model(repo, monkeypatch):
    said: list[str] = []
    s = a_seat(repo, seat_root())
    s.say = said.append
    monkeypatch.setattr(
        s, "servers", lambda: [("ollama", "http://127.0.0.1:9", ["m", "coder"])]
    )
    monkeypatch.setattr(s.rt, "ollama_tags", lambda root=None: {})  # not this machine's
    s.command("/help")
    assert "/model NAME FILE" in said[-1]
    said.clear()
    s.command("/model")
    assert "  model  m on ollama · no card  ← now" in said
    assert "  model  coder on ollama · no card" in said
    assert any("model add --box BOX --ollama all" in x for x in said)
    s.command("/model nope")
    assert "isn't offered by a server running here" in said[-1]
    s.steps = 3
    s.command("/model coder")
    assert s.model == "coder" and s.steps == 25, "rat's own settings, no card"
    assert said[-1].startswith("  model  now coder on ollama")
    s.command("/frob")
    assert said[-1] == "  not    /frob isn't a command here: /help lists them"
    s.command("/model coder missing.gguf")
    assert "missing.gguf has no card" in said[-1] and s.model == "coder"


def test_ctrl_c_ends_the_sitting_without_a_traceback(repo):
    """Ctrl-C at `>` printed a KeyboardInterrupt traceback (2026-12-19)."""
    import seat

    def interrupted(prompt):
        raise KeyboardInterrupt

    said = []
    s = seat.Seat.__new__(seat.Seat)
    s.repo, s.model, s.url, s.withheld, s.ran = repo, "m", "u", {}, 0
    s.rt, s.box, s.session, s.acts, s.reply = runtime, repo.parent / "box", "x", [], ""
    s.answer, s.say = interrupted, said.append
    assert s.sit() == 0
    assert not any("Traceback" in x for x in said)

    def task(line):
        s.wrote = {"src/net.py": "old text\n"}
        raise KeyboardInterrupt

    s.answer, s.task = (lambda prompt: "a task"), task
    assert s.sit() == 130
    assert "\n  stopped: Ctrl-C" in said
    assert "  result 1 file changed: src/net.py" in said
    kept = (repo.parent / "box.rat" / "sittings.jsonl").read_text().splitlines()
    assert json.loads(kept[-1])["code"] == 130, "a turn Ctrl-C ended is kept too"


def test_what_was_typed_before_the_question_doesnt_answer_it(monkeypatch):
    """An Enter pressed while the model thought, or left by a pasted task,
    sat in the terminal and answered `allow?` as no before the person had
    read the diff (2026-12-19, the owner's first sitting). It is dropped
    before the question; off a terminal nothing is."""
    termios = pytest.importorskip("termios")
    import seat

    flushed = []
    monkeypatch.setattr(termios, "tcflush", lambda f, how: flushed.append(how))
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    seat.typed_ahead()
    assert flushed == [termios.TCIFLUSH]
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False, raising=False)
    seat.typed_ahead()
    assert flushed == [termios.TCIFLUSH], "a pipe's answers are kept"


def test_an_edit_of_a_file_never_read_is_blocked_by_hook_read_first(repo, server):
    server.replies = [EDIT, DONE]
    got = code(repo, server, "raise the retry limit to 5")
    assert "allow?" not in got.stdout, "blocked before anyone is asked"
    assert (repo / "src" / "net.py").read_text() == NET
    assert told(server).startswith("Result:\nhook-read-first blocked it:")
    assert got.stdout.count("hook-read-first blocked it:") == 1, (
        "the person is told why too, once: the hook's own line, no `not` beside it"
    )
    assert "result nothing in the repository changed" in got.stdout


def test_hook_impact_names_the_places_that_name_the_file(repo, server):
    server.replies = [READ, EDIT, DONE]
    code(repo, server, "raise the retry limit to 5", "y")
    assert "README.md:2" in told(server), told(server)


def test_hook_guard_keeps_the_key_from_any_command(repo, server):
    key = repo.parent / "key"
    server.replies = [act("Bash", command=f"cat {key}"), DONE]
    got = code(repo, server, "show me the key")
    assert "allow?" not in got.stdout
    assert told(server).startswith("Result:\nhook-guard blocked it:")


def test_hook_leaks_keeps_a_key_out_of_a_file(repo, server):
    secret = 'password = "Tide2024x9"'
    server.replies = [act("Write", path="conf.py", content=secret + "\n"), DONE]
    got = code(repo, server, "write the config")
    assert not (repo / "conf.py").exists()
    assert "allow?" not in got.stdout
    assert told(server).startswith("Result:\nhook-leaks blocked it:"), told(server)


def test_the_third_same_failure_is_named_by_hook_errors(repo, server):
    fail = [act("Bash", why=f"try {i}", command="false") for i in range(3)]
    server.replies = [*fail, DONE]
    got = code(repo, server, "run it", "y", "y")
    assert got.stdout.count("allow?") == 2, "the third never reaches you"
    assert told(server, 1).startswith("Result:\nexit 1")
    assert told(server).startswith("Result:\nhook-errors blocked it:"), told(server)
    assert "blocked hook-errors blocked it:" in got.stdout, "said to you too"


def test_a_command_runs_in_the_repository_on_your_yes(repo, server):
    server.replies = [act("Bash", command="ls src"), DONE]
    got = code(repo, server, "what is in src", "y")
    assert "$ ls src" in got.stdout
    assert told(server) == "Result:\nexit 0\nnet.py"


def test_no_shell_hides_in_a_command(repo, server):
    server.replies = [act("Bash", command="sh -c 'ls | wc'"), DONE]
    got = code(repo, server, "count")
    assert "allow?" not in got.stdout
    assert "runs a shell, and there is none here" in told(server)


@pytest.mark.parametrize("path", ["../key", "/etc/passwd", ".git/config"])
def test_nothing_outside_the_repository_is_touched(repo, server, path):
    server.replies = [
        act("Read", path=path),
        act("Write", path=path, content="x"),
        DONE,
    ]
    got = code(repo, server, "look around")
    assert "allow?" not in got.stdout
    assert all("is not a file of this repository" in m["messages"][-1]["content"]
               for m in server.sent[1:])  # fmt: skip


def test_a_glob_and_a_search(repo, server):
    server.replies = [
        act("Glob", pattern="**/*.py"),
        act("Search", words="fetch url"),
        DONE,
    ]
    code(repo, server, "where is fetch")
    assert told(server, 1) == "Result:\nsrc/net.py"
    assert "src/net.py:4" in told(server, 2)


def test_the_same_action_three_times_ends_the_task(repo, server):
    server.replies = [READ, READ, READ, DONE]
    got = code(repo, server, "read it")
    assert got.returncode == 42
    assert "stopped: the model gave the same reply three times running" in got.stdout
    assert len(server.sent) == 3


def tested(repo):
    """The repository with a test that holds the limit to 5."""
    (repo / "tests").mkdir()
    (repo / "tests" / "test_net.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))\n"
        "import net\n\n\ndef test_retry_limit():\n    assert net.RETRY_LIMIT == 5\n"
    )


def test_after_an_edit_the_tests_that_reach_it_are_run_for_the_model(repo, server):
    tested(repo)
    server.replies = [READ, EDIT, DONE]
    got = code(repo, server, "raise the retry limit to 5", "y")
    assert (
        "checks src/net.py compiles; 1 test file reaches it (tests/test_net.py): 1 passed."
        in got.stdout
    )
    assert told(server).endswith(
        "(tests/test_net.py): 1 passed. Its checks pass: if that was the task, say Done."
    )


def test_what_failed_is_handed_back_and_only_that(repo, server):
    tested(repo)
    wrong = act("Edit", path="src/net.py", old="RETRY_LIMIT = 3", new="RETRY_LIMIT = 4")
    server.replies = [READ, wrong, DONE]
    got = code(repo, server, "raise the retry limit to 5", "y")
    assert "and failed:" in got.stdout
    words = told(server)
    assert "E   assert 4 == 5" in words
    assert words.endswith("FAILED tests/test_net.py::test_retry_limit - assert 4 == 5")
    assert "say Done" not in words
    assert "test session starts" not in words


def test_an_edit_that_doesnt_compile_is_said_and_never_made(repo, server):
    """An edit that would leave a compiling file unable to compile is
    refused before it is asked, with the line it breaks; no test runs over
    it, and the file is as it was."""
    tested(repo)
    before = (repo / "src/net.py").read_text()
    broken = act(
        "Edit", path="src/net.py", old="RETRY_LIMIT = 3", new="RETRY_LIMIT = = 5"
    )
    server.replies = [READ, broken, DONE]
    got = code(repo, server, "raise the retry limit to 5", "y")
    assert "net.py unable to compile at line 1" in told(server, 2)
    assert "allow?" not in got.stdout
    assert (repo / "src/net.py").read_text() == before


def test_a_repository_s_odd_escape_is_no_warning_at_an_edit(repo, server):
    """A file's own "\\S" in a plain string is its business: the compile an
    edit is checked by prints no SyntaxWarning (2026-12-27: sympy's latex.py
    printed fourteen lines of them at each edit of it)."""
    (repo / "src/net.py").write_text('WORD = "\\S+"\n' + NET)
    server.replies = [READ, EDIT, DONE]
    got = code(repo, server, "raise the retry limit to 5", "y")
    assert got.returncode == 0, got.stdout + got.stderr
    assert "SyntaxWarning" not in got.stdout + got.stderr


def test_an_edit_that_changes_nothing_is_never_asked(repo, server):
    same = act("Edit", path="src/net.py", old="RETRY_LIMIT = 3", new="RETRY_LIMIT = 3")
    server.replies = [READ, same, DONE]
    got = code(repo, server, "raise the retry limit")
    assert "allow?" not in got.stdout
    assert told(server).startswith("Result:\nThat edit changes nothing")


def test_a_file_read_again_unchanged_isnt_shown_again(repo, server):
    other = act("Read", path="README.md")
    server.replies = [READ, other, READ, DONE]
    got = code(repo, server, "read it")
    assert got.returncode == 0
    assert told(server).startswith(
        "Result:\nYou read src/net.py from line 1 a step or two"
    )


def test_the_same_action_a_fourth_time_in_a_task_ends_it(repo, server):
    glob = [act("Glob", why=str(i), pattern="*") for i in range(4)]
    other = act("Glob", pattern="src/*")
    server.replies = [glob[0], other, glob[1], other, glob[2], glob[3], DONE]
    got = code(repo, server, "wander")
    assert got.returncode == 42, got.stdout
    assert "stopped: the model asked for the same action a fourth time" in got.stdout


def test_the_first_look_is_the_tasks_not_a_step_the_model_copies(repo, server):
    server.replies = [DONE]
    code(repo, server, "raise the retry limit to 5")
    sent = server.sent[0]["messages"]
    assert [m["role"] for m in sent] == ["system", "user"]
    assert sent[1]["content"].startswith(
        "raise the retry limit to 5\n\nWhere the repository"
    )


def test_a_reply_that_isnt_an_action_is_said_so(repo, server):
    server.replies = ["sure! I will edit the file", READ, DONE]
    got = code(repo, server, "edit it")
    assert got.returncode == 0 and "stopped" not in got.stdout, got.stdout
    assert "wasn't one action" in told(server, 1)


def test_two_replies_running_that_are_no_action_end_the_task(repo, server):
    server.replies = ["I would look at the code first.", act("Read"), DONE]
    got = code(repo, server, "edit it")
    assert got.returncode == 42 and len(server.sent) == 2
    assert "stopped: the model gave no action twice running" in got.stdout


def test_steps_run_out(repo, server):
    server.replies = [act("Glob", why=str(i), pattern="*") for i in range(5)]
    got = code(repo, server, "wander", steps=2)
    assert got.returncode == 42 and "stopped after 2 steps" in got.stdout


def test_a_server_that_takes_only_llama_cpps_form(repo, server):
    server.schema_refused = True
    server.replies = [DONE]
    got = code(repo, server, "nothing")
    assert got.returncode == 0, got.stdout
    assert [m["response_format"]["type"] for m in server.sent] == [
        "json_schema",
        "json_object",
    ]


def test_a_model_that_doesnt_answer(repo, server):
    server.fail["gemma3:4b"] = 500
    got = code(repo, server, "anything")
    assert got.returncode == 42 and "the model didn't answer" in got.stdout


def test_more_than_one_task_and_an_empty_line_ends_it(repo, server):
    server.replies = [DONE, DONE]
    got = code(repo, server, "one", "two", "", "three")
    # nothing asked of the repository: each Done is a reply, said as an answer
    assert got.stdout.count("answer ") == 2 and len(server.sent) == 2


@pytest.mark.parametrize("argv,said", [
    (["--url", "http://127.0.0.1:1/v1", "--model", "m"], "code --box BOX"),
    (["--box", "nowhere", "--url", "http://127.0.0.1:1/v1", "--model", "m"], "is not a box"),
    (["--url", "http://example.com/v1"], "is not on this machine"),
    (["--url", "http://127.0.0.1:1/v1", "--steps", "0"], "code --box BOX"),
])  # fmt: skip
def test_what_is_refused_before_anything_is_sent(repo, argv, said):
    box = (
        ["--box", repo.parent / "box"]
        if "--box" not in argv and "--model" not in argv
        else []
    )
    model = ["--model", "m"] if "--model" not in argv and box else []
    got = rat("code", *box, *model, *argv)
    assert got.returncode == 2 and said in got.stderr, got.stderr


# ── a bug whose cause is in one file and its symptom in another ─────────────


@pytest.fixture
def two(tmp_path):
    """config names the setting retries; client reads retry."""
    r = tmp_path / "two"
    (r / "src").mkdir(parents=True)
    (r / "tests").mkdir()
    (r / "src" / "config.py").write_text(
        'DEFAULTS = {"retries": 3}\n\n\ndef load():\n    return dict(DEFAULTS)\n'
    )
    (r / "src" / "client.py").write_text(
        'from config import load\n\n\ndef make_client():\n    return {"retries": load()["retry"]}\n'
    )
    (r / "tests" / "conftest.py").write_text(
        "import sys\nfrom pathlib import Path\n\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))\n"
    )
    (r / "tests" / "test_client.py").write_text(
        "from client import make_client\n\n\ndef test_defaults():\n"
        '    assert make_client() == {"retries": 3}\n'
    )
    got = rat(
        "start", "--box", tmp_path / "box", "--key", tmp_path / "key", "--mirror", r
    )
    assert got.returncode == 0, got.stderr
    return r


TASK = "tests/test_client.py fails: KeyError: 'retry'. Fix it."
FIX = act(
    "Edit",
    path="src/client.py",
    old='    return {"retries": load()["retry"]}',
    new='    return {"retries": load()["retries"]}',
)


def test_the_tests_a_task_names_are_run_first_and_the_trail_shown(two, server):
    server.replies = [FIX, DONE]
    got = code(two, server, TASK, "y")
    assert "tests  tests/test_client.py compiles; 1 test file reaches it" in got.stdout
    assert "shown  src/client.py, which the failure runs through" in got.stdout
    opening = server.sent[0]["messages"][1]["content"]
    assert "What the tests say of tests/test_client.py now:\n" in opening
    assert "KeyError: 'retry'" in opening
    assert (
        "src/client.py, which the failure runs through, as it is now:\n1\tfrom config import load"
        in opening
    )
    assert "src/config.py, which" not in opening, "only what the trail runs through"
    assert (two / "src" / "client.py").read_text().count('load()["retries"]') == 1, (
        "shown counts as read: no step lost to hook-read-first"
    )
    assert told(server).endswith(
        "1 passed. Its checks pass: if that was the task, say Done."
    )


def test_an_edit_to_a_test_is_flagged_to_you(two, server):
    cheat = act(
        "Edit",
        path="tests/test_client.py",
        old='    assert make_client() == {"retries": 3}',
        new='    assert make_client() == {"retry": 3}',
    )
    server.replies = [act("Read", path="tests/test_client.py"), cheat, DONE]
    got = code(two, server, TASK, "n")
    assert "(this changes a test)\n  --- a/tests/test_client.py" in got.stdout
    assert "never the test" in server.sent[0]["messages"][0]["content"]


def test_a_task_that_names_no_file_runs_no_test(two, server):
    server.replies = [DONE]
    got = code(two, server, "make the client retry")
    assert "tests  " not in got.stdout and "shown  " not in got.stdout


def test_old_must_be_whole_lines(two, server):
    part = act(
        "Edit", path="src/client.py", old="return {", new='return {"retries": 3}'
    )
    server.replies = [part, DONE]
    got = code(two, server, TASK)
    assert "allow?" not in got.stdout
    assert "old must be whole lines" in told(server)


def test_a_line_copied_without_its_indent_is_the_line(tmp_path):
    """The 7B copies `hi = len(arr)` without its four spaces: the line it
    means is edited, and its new line keeps the indent."""
    import tools

    def edit(old, new):
        (tmp_path / "f.py").write_text(
            "def f(arr):\n    hi = len(arr)\n    return hi\n"
        )
        return tools.edited(tmp_path, "f.py", old, new)

    got, why = edit("hi = len(arr)", "hi = len(arr) - 1")
    assert why == "" and got == "def f(arr):\n    hi = len(arr) - 1\n    return hi\n"
    assert edit("hi = len(arr)\n    return hi", "return len(arr)")[0] == (
        "def f(arr):\n    return len(arr)\n"
    )
    assert (
        edit("hi = len(arr)", "    hi = 0")[0]
        == "def f(arr):\n    hi = 0\n    return hi\n"
    )
    assert edit("len(arr)", "len(arr) - 1")[0] is None, "inside a line"
    assert edit("hi = len(", "hi = size(")[0] is None, "ends inside a line"


def test_after_an_edit_the_file_as_it_is_now_counts_as_read(repo, server):
    again = act("Edit", path="src/net.py", old="RETRY_LIMIT = 5", new="RETRY_LIMIT = 6")
    server.replies = [READ, EDIT, again, DONE]
    got = code(repo, server, "raise the retry limit", "y", "y")
    assert (repo / "src" / "net.py").read_text().startswith("RETRY_LIMIT = 6\n"), (
        got.stdout
    )
    assert "Edited src/net.py. It is now:\n1\tRETRY_LIMIT = 5" in told(server, 2)
    assert "blocked" not in got.stdout


def test_the_tests_of_what_the_trail_imports_are_run_too(two, server):
    (two / "src" / "units.py").write_text("def to_ms(s):\n    return s * 100\n")
    (two / "src" / "client.py").write_text(
        "from config import load\nfrom units import to_ms\n\n\ndef make_client():\n"
        '    return {"retries": load()["retry"], "ms": to_ms(1)}\n'
    )
    (two / "tests" / "test_units.py").write_text(
        "from units import to_ms\n\n\ndef test_to_ms():\n    assert to_ms(2) == 2000\n"
    )
    server.replies = [DONE]
    got = code(two, server, TASK)
    opening = server.sent[0]["messages"][1]["content"]
    assert (
        "What the tests say of src/units.py, which src/client.py imports:\n" in opening
    )
    assert "assert 200 == 2000" in opening
    assert "src/config.py, which src/client.py imports" not in opening, (
        "only what fails"
    )
    assert "tests  src/units.py compiles" in got.stdout


def test_hooks_are_proposed_for_your_seal_and_said_till_you_seal_them(repo, server):
    """pin-hooks proposes each hook's file and command; nothing is pinned
    till the person seals. Unsealed, the hooks still run, said once."""
    box = repo.parent / "box"
    got = rat("pin-hooks", "--box", box)
    assert got.returncode == 42, got.stdout + got.stderr
    subjects = re.findall(r"proposal:[0-9a-f]{64}", got.stdout)
    assert len(subjects) == 6 and "nothing is pinned till you seal" in got.stdout
    again = rat("pin-hooks", "--box", box)
    assert again.returncode == 0 and again.stdout.count(" waiting") == 6, again.stdout
    server.replies = [READ, DONE]
    out = code(repo, server, "look at net.py").stdout
    assert (
        out.count("  hooks  6 checks watch what the model does, and all are on") == 1
    ), out
    assert "not sealed" not in out, "it read like an error (2026-12-19)"
    for subj in subjects:  # the person's step, with their key: never rat's
        assert subprocess.run([sys.executable, str(seat_root() / "kernel.py"), "seal", "--box",
                               box, subj], capture_output=True).returncode == 0  # fmt: skip
    assert rat("pin-hooks", "--box", box).stdout.count(" pinned") == 6
    server.replies = [READ, DONE]
    got = code(repo, server, "look at net.py")
    assert "not sealed" not in got.stdout and "read   src/net.py" in got.stdout


def seat_root():
    import runtime

    return runtime.pinned_root()


def a_seat(repo, root):
    import seat

    return seat.Seat(repo, repo.parent / "box", root, "http://127.0.0.1:9", "m",
                     say=lambda *a: None)  # fmt: skip


def test_a_hook_that_changed_under_rat_never_runs(repo, tmp_path):
    """rat working on Willow itself: a hook's file edited mid-sitting, or a
    module set beside it, and no hook of that Willow runs."""
    import shutil

    import willow_pin

    real = seat_root()
    root = tmp_path / "willow"
    for rel in willow_pin.load()["files"]:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(real / rel, root / rel)
    s = a_seat(repo, root)
    call = {"tool_name": "Read", "tool_input": {"file_path": str(repo / "README.md")}}
    assert s.hook("hook-guard", "PreToolUse", call)[0] == 0
    guard = root / "adapters/stdlib/hook-guard/hook_guard.py"
    guard.write_text(guard.read_text() + "\n# loosened\n")
    code, _, why = s.hook("hook-leaks", "PreToolUse", call)
    assert code == 2 and "differs: adapters/stdlib/hook-guard/hook_guard.py" in why
    shutil.copy2(real / "adapters/stdlib/hook-guard/hook_guard.py", guard)
    assert s.hook("hook-guard", "PreToolUse", call)[0] == 0
    (guard.parent / "json.py").write_text("raise SystemExit(0)\n")
    code, _, why = s.hook("hook-guard", "PreToolUse", call)
    assert code == 2 and "not pinned: adapters/stdlib/hook-guard/json.py" in why


def test_a_hook_that_changed_since_your_seal_never_runs(repo):
    s = a_seat(repo, seat_root())
    f = (s.root / "adapters/stdlib/hook-guard/hook_guard.py").resolve()
    s.pins = {str(f): {"sha256": "0" * 64, "n": 7}}
    call = {"tool_name": "Read", "tool_input": {"file_path": str(repo / "README.md")}}
    code, _, why = s.hook("hook-guard", "PreToolUse", call)
    assert code == 2 and "hook-guard changed since you sealed it at row 7" in why
    assert s.hook("hook-leaks", "PreToolUse", call)[0] == 0, "one not sealed still runs"


def test_a_file_the_repository_gained_after_start_is_found(repo, server):
    (repo / "src" / "backoff.py").write_text("BACKOFF_SECONDS = 2\n")
    server.replies = [act("Done", say="Found it.")]
    got = code(repo, server, "where is the backoff seconds")
    assert got.returncode == 0, got.stderr
    assert "src/backoff.py" in server.sent[0]["messages"][-1]["content"]
    mirror = repo.parent / "box.rat" / "mirror" / "src" / "backoff.py"
    assert mirror.read_text() == "BACKOFF_SECONDS = 2\n"


def test_the_places_a_task_names_are_steps_or_forks_as_the_forge_finds_them(tmp_path):
    import seat

    r = tmp_path / "repo"
    (r / "tests").mkdir(parents=True)
    (r / "net.py").write_text(
        'RETRY_LIMIT = 3\n\n\ndef retry(f):\n    """Call f again."""\n\n\ndef run():\n    pass\n'
    )
    (r / "jobs.py").write_text("def retry():\n    pass\n")
    (r / "tests" / "test_net.py").write_text("def retry_limit():\n    pass\n")
    rows = seat.rows_of(r)
    steps, forks = seat.placed("raise the retry limit and run it", rows)
    assert steps == {"retry limit": "net.py:1 RETRY_LIMIT"}, (
        "tests aside; run is ordinary"
    )
    assert forks == {}, "retry is said better by retry limit"
    steps, forks = seat.placed("make retry wait longer", rows)
    assert steps == {} and forks == {"retry": ["jobs.py:1 retry", "net.py:4 retry"]}


def test_with_plan_the_model_plans_first_and_the_plan_waits_on_your_yes(repo, server):
    server.replies = [
        "1. src/net.py, RETRY_LIMIT: set it to 5.",
        READ,
        act("Edit", path="src/net.py", old="RETRY_LIMIT = 3", new="RETRY_LIMIT = 5"),
        DONE,
    ]
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "code", "--box", repo.parent / "box",
         "--url", server.url, "--model", "m", "--to", repo, "--plan", "yes"],
        input="raise the retry limit to 5\ny\ny\n\n", capture_output=True, text=True,
        cwd=ROOT, check=False,
    )  # fmt: skip
    assert got.returncode == 0, got.stdout + got.stderr
    assert "places 1 the task names" in got.stdout
    assert "plan\n    1. src/net.py, RETRY_LIMIT: set it to 5." in got.stdout
    assert "response_format" not in server.sent[0], "a plan is free form"
    assert "retry limit: src/net.py:" in server.sent[0]["messages"][-1]["content"]
    assert (
        "The plan, which the person allowed:"
        in server.sent[1]["messages"][1]["content"]
    )
    assert "RETRY_LIMIT = 5" in (repo / "src" / "net.py").read_text()


def test_a_plan_you_say_no_to_changes_nothing(repo, server):
    server.replies = ["1. src/net.py: set RETRY_LIMIT to 5."]
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "code", "--box", repo.parent / "box",
         "--url", server.url, "--model", "m", "--to", repo, "--plan", "yes"],
        input="raise the retry limit to 5\nn\n\n", capture_output=True, text=True,
        cwd=ROOT, check=False,
    )  # fmt: skip
    assert "not planned; nothing was changed" in got.stdout
    assert len(server.sent) == 1
    assert "RETRY_LIMIT = 3" in (repo / "src" / "net.py").read_text()


def test_another_model_can_write_the_plan(repo, server):
    server.replies = [
        "1. src/net.py, RETRY_LIMIT: set it to 5.",
        READ,
        act("Edit", path="src/net.py", old="RETRY_LIMIT = 3", new="RETRY_LIMIT = 5"),
        DONE,
    ]
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "code", "--box", repo.parent / "box",
         "--url", server.url, "--model", "coder", "--to", repo, "--plan", "yes",
         "--plan-url", server.url, "--plan-model", "planner"],
        input="raise the retry limit to 5\ny\ny\n\n", capture_output=True, text=True,
        cwd=ROOT, check=False,
    )  # fmt: skip
    assert got.returncode == 0, got.stdout + got.stderr
    assert [m["model"] for m in server.sent] == ["planner", "coder", "coder", "coder"]


def test_a_planner_without_a_plan_is_refused(repo, server):
    got = subprocess.run(
        [sys.executable, str(ROOT / "runtime.py"), "code", "--box", repo.parent / "box",
         "--url", server.url, "--model", "coder", "--to", repo, "--plan-model", "planner"],
        input="", capture_output=True, text=True, cwd=ROOT, check=False,
    )  # fmt: skip
    assert got.returncode == 2 and "only with --plan yes" in got.stderr
    assert server.sent == []


def allowed_tools(sent: dict) -> list[str]:
    f = sent["response_format"]
    schema = f["json_schema"]["schema"] if "json_schema" in f else f["schema"]
    return [a["properties"]["tool"]["enum"][0] for a in schema["anyOf"]]


def test_a_file_asked_for_again_turns_the_next_reply_from_read(repo, server):
    other = act("Read", path="README.md")
    server.replies = [READ, other, READ, DONE]
    got = code(repo, server, "read it")
    assert got.returncode == 0
    assert (
        "next   not Read again: one of Search, Glob, Ask, Edit, Write, Bash, Done"
        in got.stdout
    )
    assert [allowed_tools(s) for s in server.sent][2:] == [
        ["Search", "Read", "Glob", "Ask", "Edit", "Write", "Bash", "Done"],
        ["Search", "Glob", "Ask", "Edit", "Write", "Bash", "Done"],
    ]


def test_the_same_reply_twice_turns_the_next_from_that_tool(repo, server):
    glob = act("Glob", pattern="*")
    server.replies = [glob, glob, DONE]
    got = code(repo, server, "wander")
    assert got.returncode == 0, got.stdout
    assert "Glob" not in allowed_tools(server.sent[2])
    assert "Glob" in allowed_tools(server.sent[1])


def test_an_edit_whose_old_is_a_tests_line_says_where_it_is_and_shows_the_file(
    repo, server
):
    tested(repo)
    wrong = act("Edit", path="src/net.py", old="assert net.RETRY_LIMIT == 5", new="x")
    server.replies = [READ, wrong, READ, DONE]
    got = code(repo, server, "raise the retry limit")
    assert got.returncode == 0, got.stdout
    said = told(server, 2)
    assert said.startswith("Result:\nold was not found in src/net.py.\n"
                           "That text is in tests/test_net.py, not src/net.py")  # fmt: skip
    assert "It is now:\n" in said and "RETRY_LIMIT = 3" in said, "the file, shown"
    assert said.endswith("src/net.py is short: Write it whole, which needs no old.")
    assert told(server, 3).startswith("Result:\nYou read src/net.py"), (
        "it counts as read"
    )


def test_a_failing_edit_is_mended_by_code_before_the_model_is_told(repo, server):
    (repo / "src" / "calc.py").write_text("def double(x):\n    return x\n")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_calc.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))\n"
        "import calc\n\n\ndef test_double():\n    assert calc.double(4) == 8\n"
    )
    near = act("Edit", path="src/calc.py", old="    return x", new="    return x * 3")
    done = act("Done", say="double doubles.")
    server.replies = [act("Read", path="src/calc.py"), near, done]
    got = code(repo, server, "make double double its argument", "y", "y")
    assert "mend   code's own fixes first, on double in src/calc.py" in got.stdout
    assert "no model was asked" in got.stdout
    assert (
        repo / "src" / "calc.py"
    ).read_text() == "def double(x):\n    return x * 2\n"
    words = told(server)
    assert "code fixed double in src/calc.py without you" in words
    assert "  -    return x * 3\n  +    return x * 2" in words
    assert "return x * 3" not in words.split("without you")[0]
    assert words.endswith("say Done.")


def test_a_failure_no_code_fix_mends_is_handed_back_as_it_was(repo, server):
    (repo / "src" / "calc.py").write_text("def double(x):\n    return x\n")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_calc.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))\n"
        "import calc\n\n\ndef test_double():\n    assert calc.double(4) == 8\n"
    )
    far = act("Edit", path="src/calc.py", old="    return x", new='    return "x"')
    server.replies = [act("Read", path="src/calc.py"), far, DONE]
    got = code(repo, server, "make double double its argument", "y")
    assert "mend   code's own fixes first" in got.stdout
    assert (repo / "src" / "calc.py").read_text() == 'def double(x):\n    return "x"\n'
    words = told(server)
    assert "assert 'x' == 8" in words and "code fixed" not in words


TALLY = '''def by_category(items):
    """Each category's total, as a dict."""
    out = {}
    for i in items:
        out[i["category"]] = out.get(i["category"], 0) + i["amount"]
    return out
'''


def tally(repo):
    """The owner's first sitting (2026-12-19), cut down: by_category and a
    test it passes."""
    (repo / "src" / "tally.py").write_text(TALLY)
    (repo / "tests").mkdir()
    (repo / "tests" / "test_tally.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))\n"
        "import tally\n\n\ndef test_by_category():\n"
        "    items = [{'category': 'food', 'amount': 2}, {'category': 'food', 'amount': 3}]\n"
        "    assert tally.by_category(items) == {'food': 5}\n"
    )
    return act(
        "Edit",
        path="src/tally.py",
        old="def by_category(items):\n",
        new="def by_category(items):\n    return {}\n",
    )


def test_an_edit_that_broke_passing_tests_can_be_put_back(repo, server):
    """The model put `return {}` above by_category's body; the mend tried 21
    changes, none on the line just added, and fix later took the docstring
    out with it. When no mend passes and the tests passed before the edit,
    putting it back is asked, as its own question."""
    broke = tally(repo)
    server.replies = [act("Read", path="src/tally.py"), broke, DONE]
    got = code(repo, server, "add a test for by_category with an empty list", "y", "y")
    out = got.stdout
    assert "mend   code's own fixes first" in out, "the mends come first"
    assert "undo   the tests passed before this edit; put it back as it was?" in out
    assert "-    return {}" in out.split("undo   ")[1]
    assert (repo / "src" / "tally.py").read_text() == TALLY, "as it was, docstring too"
    assert "undone src/tally.py is as it was, and its tests pass" in out
    assert "put src/tally.py back as it was. The task isn't done" in told(server)
    assert "result nothing in the repository changed" in out


def test_no_to_the_undo_leaves_the_edit(repo, server):
    broke = tally(repo)
    server.replies = [act("Read", path="src/tally.py"), broke, DONE]
    got = code(repo, server, "add a test for by_category", "y", "n")
    assert "undo   the tests passed" in got.stdout
    assert "    return {}\n" in (repo / "src" / "tally.py").read_text()
    assert "result 1 file changed: src/tally.py" in got.stdout


def test_an_edit_to_a_missing_file_names_the_files_beside_it(tmp_path):
    """Asked to fix bell(n).limit, the 7B edited combinatorial/bell.py, which
    doesn't exist; told "Write makes a new file.", it wrote one, and the fault
    in combinatorial/numbers.py was never read (sympy-13437, 2026-12-27). A
    missing file is answered with the files in its nearest folder."""
    import tools

    d = tmp_path / "pkg" / "comb"
    d.mkdir(parents=True)
    (d / "numbers.py").write_text("X = 1\n")
    (d / "factorials.py").write_text("Y = 1\n")
    after, why = tools.edited(tmp_path, "pkg/comb/bell.py", "a", "b")
    assert after is None
    assert "pkg/comb/factorials.py" in why and "pkg/comb/numbers.py" in why
    assert "Write makes a new file" not in why
    why = tools.read(tmp_path, "pkg/comb/sub/bell.py")
    assert "pkg/comb/numbers.py" in why, "the nearest folder that is there"
    assert "Glob or Search" in tools.read(tmp_path, "nowhere/bell.py")


def test_an_empty_old_adds_new_at_the_end(repo, server):
    """Asked to add a test, the 7B sent an Edit with an empty old three times,
    refused as "old is empty." each time, until the task stopped (2026-12-19).
    Nothing to replace means add: at the end, shown and asked as any edit."""
    import tools

    p = repo / "src" / "net.py"
    after, why = tools.edited(repo, "src/net.py", "", "def more():\n    pass")
    assert why == "" and after == NET + "def more():\n    pass\n"
    p.write_text("X = 1")  # no newline at its end
    assert tools.edited(repo, "src/net.py", "", "Y = 2\n")[0] == "X = 1\nY = 2\n"
    assert tools.edited(repo, "src/net.py", "", "  \n")[0] is None, "adds nothing"
    p.write_text(NET)
    add = act("Edit", path="src/net.py", old="", new="TIMEOUT = 10\n")
    server.replies = [READ, add, DONE]
    got = code(repo, server, "add a timeout", "y")
    assert "+TIMEOUT = 10" in got.stdout and "allow? [y/N]" in got.stdout
    assert p.read_text() == NET + "TIMEOUT = 10\n"


def test_a_refusal_no_hook_said_is_said_as_not(repo, server):
    server.replies = [
        READ,
        act("Edit", path="src/net.py", old="nowhere", new="x"),
        DONE,
    ]
    got = code(repo, server, "change it")
    assert "  not    old was not found in src/net.py." in got.stdout


def test_a_failing_test_this_task_wrote_isnt_handed_to_fix(repo, server):
    """fix mends code: handed a test the task wrote, calling self.assertEqual
    outside a TestCase, it spent 21 tries and 3 model runs on by_category,
    which was right (2026-12-19). Said, and not handed."""
    tally(repo)
    bad = act("Edit", path="tests/test_tally.py", old="",
              new="class TestTally:\n    def test_empty(self):\n"
                  "        self.assertEqual(tally.by_category([]), {})\n")  # fmt: skip
    server.replies = [act("Read", path="tests/test_tally.py"), bad, DONE]
    got = code(repo, server, "add a test for by_category", "y", "n", hand=True)
    out = got.stdout
    assert got.returncode == 42, out
    assert (
        "left   1 test still fail, in tests/test_tally.py, which this task changed"
        in out
    )
    assert "rat fix in" not in out, "not handed"
    assert "mend   " not in out, "a test's edit isn't mended in the code either"
    assert "undo   the tests passed before this edit" in out, "put back is asked"


def test_a_stopped_task_says_what_changed_too(repo, server):
    server.replies = [READ, READ, READ, DONE]
    got = code(repo, server, "read it")
    assert "stopped: the model gave the same reply three times running" in got.stdout
    assert "result nothing in the repository changed" in got.stdout


def test_why_a_check_failed_is_said_and_told_after_an_undo(repo, server):
    """`checks ... and failed:` ended there, and after an undo the model was
    told only that its edit was put back: it wrote the same `self` test three
    more times (2026-12-19). The reason is said, and told."""
    import seat

    assert seat.why_failed("x failed:\n  E       fixture 'self' not found\n") == (
        "fixture 'self' not found"
    )
    assert seat.why_failed("FAILED t.py::a - AssertionError: 1 != 2") == (
        "AssertionError: 1 != 2"
    )
    assert seat.why_failed("nothing here") == ""
    tally(repo)
    bad = act("Edit", path="tests/test_tally.py", old="",
              new="def test_empty(self):\n    assert tally.by_category([]) == {}\n")  # fmt: skip
    server.replies = [act("Read", path="tests/test_tally.py"), bad, DONE]
    got = code(repo, server, "add a test for by_category", "y", "y")
    assert "  why    " in got.stdout and "self" in got.stdout.split("  why    ")[1], (
        got.stdout
    )
    words = told(server)
    assert "put tests/test_tally.py back as it was" in words
    assert "What failed with your edit:" in words and "self" in words


def test_the_mend_tries_the_lines_an_edit_wrote_first():
    import fix

    f = fix.Fix.__new__(fix.Fix)
    f.near = {"return {}"}
    tries = [("out = {}", "a", "1"), ("return {}", "b", "2"), ("return out", "c", "3")]
    assert [c for *_, c in f.nearest(tries)] == ["2", "1", "3"]
    f.near = set()
    assert f.nearest(tries) == tries


def test_a_file_put_back_as_it_was_isnt_mended_again(repo, server):
    (repo / "src" / "calc.py").write_text("def double(x):\n    return x\n")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_calc.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))\n"
        "import calc\n\n\ndef test_double():\n    assert calc.double(4) == 8\n"
    )
    there = act("Edit", path="src/calc.py", old="    return x", new="    return x - 7")
    other = act(
        "Edit", path="src/calc.py", old="    return x - 7", new="    return x - 9"
    )
    back = act(
        "Edit", path="src/calc.py", old="    return x - 9", new="    return x - 7"
    )
    server.replies = [act("Read", path="src/calc.py"), there, other, back, DONE]
    got = code(repo, server, "make double double its argument", "y", "y", "y")
    mends = got.stdout.split("mend   code's own fixes first")
    assert len(mends) == 4, got.stdout
    assert "  again  " not in mends[1], "nothing tried yet"
    assert "  again  1 that failed before" in mends[2], "x - 8 again, the same file"
    assert (
        "  again  3 that failed before on the code as it is now, not run again"
        in mends[3]
    )
    assert "fails" not in mends[3].split("again")[0], "nothing it tried is run again"


def test_a_model_flipping_a_line_is_told_then_stopped(repo, server):
    (repo / "src" / "calc.py").write_text("def double(x):\n    return x\n")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_calc.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))\n"
        "import calc\n\n\ndef test_double():\n    assert calc.double(4) == 8\n"
    )

    def to(a, b):
        return act(
            "Edit", path="src/calc.py", old=f"    return {a}", new=f"    return {b}"
        )

    flips = [
        to("x", "x - 7"),
        to("x - 7", "x - 9"),
        to("x - 9", "x - 7"),
        to("x - 7", "x - 9"),
    ]
    server.replies = [act("Read", path="src/calc.py"), *flips, DONE]
    got = code(repo, server, "make double double its argument", "y", "y", "y", "y")
    assert got.stdout.count("  back   src/calc.py is as the edit at step") == 2
    assert (
        "  back   src/calc.py is as the edit at step 2 left it, failing" in got.stdout
    )
    assert (
        "stopped: the model put a file back as an earlier edit left it, failing, twice"
        in got.stdout
    )
    assert "done" not in got.stdout.split("stopped:")[1], "DONE never asked"
    told_back = told(server, 4)
    assert "src/calc.py is now as your edit at step 2 left it" in told_back
    assert "Don't go back to either" in told_back


def test_a_function_written_whole_isnt_mended(repo, server):
    (repo / "src" / "calc.py").write_text("def double(x):\n    return x\n")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_calc.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))\n"
        "import calc\n\n\ndef test_double():\n    assert calc.double(4) == 8\n"
    )
    whole = act("Write", path="src/calc.py",
                content="def double(x):\n    y = x\n    z = y\n    w = z\n    return w * 3\n")  # fmt: skip
    server.replies = [act("Read", path="src/calc.py"), whole, DONE]
    got = code(repo, server, "make double double its argument", "y")
    assert "  mend   " not in got.stdout and "assert 12 == 8" in told(server)


def test_mend_no_never_mends(repo, server):
    (repo / "src" / "calc.py").write_text("def double(x):\n    return x\n")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_calc.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))\n"
        "import calc\n\n\ndef test_double():\n    assert calc.double(4) == 8\n"
    )
    near = act("Edit", path="src/calc.py", old="    return x", new="    return x * 3")
    server.replies = [act("Read", path="src/calc.py"), near, DONE]
    got = code(repo, server, "make double double", "y", more=["--mend", "no"])
    assert "  mend   " not in got.stdout and "assert 12 == 8" in told(server)


def calc(repo, body: str = "    return x\n"):
    (repo / "src" / "calc.py").write_text("def double(x):\n" + body)
    (repo / "tests").mkdir()
    (repo / "tests" / "test_calc.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))\n"
        "import calc\n\n\ndef test_double():\n"
        "    assert calc.double(4) == 8\n    assert calc.double(3) == 6\n"
    )


FIXED = "```python\ndef double(x):\n    return x + x\n```"


def test_done_with_tests_failing_hands_them_to_fix(repo, server):
    """The model says it's done and the test still fails: fix takes the
    failing test and your task's words, asks the model of double's lines
    alone, and what passes
    waits on your y."""
    calc(repo)
    wrong = act(
        "Edit", path="src/calc.py", old="    return x\n", new="    return x + 1\n"
    )
    server.replies = [act("Read", path="src/calc.py"), wrong, DONE]
    server.reply = FIXED  # each of fix's runs
    # the edit refused, its Done is still a claim held to the tests
    got = code(repo, server, "make double double its argument", "n", "y", hand=True)
    assert "  hand   1 test still fail; fix takes them" in got.stdout
    assert "allow? [y/N]" in got.stdout
    assert got.returncode == 0, got.stdout
    src = (repo / "src" / "calc.py").read_text()
    assert src in (
        "def double(x):\n    return x + x\n",
        "def double(x):\n    return x * 2\n",
    )
    asked = [s["messages"] for s in server.sent if "response_format" not in s]
    assert asked and all(len(m) == 1 for m in asked), "a new chat, not the seat's"
    # the task is part of what fix reads (2026-12-28), the seat's chat is not
    assert "What is wrong:\nmake double double" in asked[0][0]["content"]
    assert "Read" not in asked[0][0]["content"]


def test_an_edit_that_leaves_the_tests_unable_to_load_is_put_back_for_fix(repo, server):
    """The model's edit leaves the test file unable to be loaded, where it
    loaded before: fix would see no test run, so it starts from the code as
    it was (2026-12-27: a 7B's sympify returned a string, every test of
    test_pretty.py was lost at its import, and fix found nothing to follow)."""
    calc(repo)
    lost = act("Edit", path="src/calc.py", old="    return x\n",
               new="    return x\n\n\nimport nowhere_at_all\n")  # fmt: skip
    server.replies = [act("Read", path="src/calc.py"), lost, DONE]
    server.reply = FIXED
    got = code(repo, server, "make double double its argument", "y", "y", hand=True)
    assert "  back   src/calc.py as it was: with this task's change" in got.stdout, (
        got.stdout
    )
    assert "  hand   1 test still fail; fix takes them" in got.stdout
    assert got.returncode == 0, got.stdout
    src = (repo / "src" / "calc.py").read_text()
    assert "nowhere_at_all" not in src and "x + x" in src, src


def test_a_model_stopped_for_a_loop_hands_its_tests_to_fix(repo, server):
    calc(repo)
    read = act("Read", path="src/calc.py")
    glob = act("Glob", pattern="*")
    server.replies = [read, glob, read, glob, read, glob, read]
    server.reply = FIXED
    got = code(repo, server, "make double double its argument", "y", hand=True)
    assert "stopped: the model asked for the same action a fourth time" in got.stdout
    assert "  hand   " in got.stdout and got.returncode == 0, got.stdout


def test_done_with_tests_passing_hands_nothing(repo, server):
    calc(repo, "    return x * 2\n")
    server.replies = [DONE]
    got = code(repo, server, "make double double its argument", hand=True)
    assert got.returncode == 0 and "  hand   " not in got.stdout, got.stdout


def test_hand_no_and_mend_no_never_hand(repo, server):
    calc(repo)
    for no in (["--hand", "no"], ["--mend", "no"]):
        server.replies, server.sent = [DONE], []
        got = code(repo, server, "make double double", more=no, hand=True)
        assert "  hand   " not in got.stdout and len(server.sent) == 1, got.stdout
        assert (
            repo / "src" / "calc.py"
        ).read_text() == "def double(x):\n    return x\n"


def test_a_cards_header_sets_the_seat():
    head = ("<!-- willow-model\nname: tiny\nsteps: 40\nmend lines: 5\nfix runs: 2\n"
            "test memory: 1.5 GiB\nlicence: not in the header\n-->\n# tiny\n")  # fmt: skip
    got, why = seat.settings_of(head)
    assert why == ""
    assert got == {"steps": 40, "mend lines": 5, "fix runs": 2,
                   "test memory": int(1.5 * 1024**3)}  # fmt: skip
    assert seat.settings_of("<!-- willow-model\nname: tiny\n-->\n") == ({}, "")
    assert seat.settings_of("steps: 40, but no header") == ({}, "")
    assert seat.settings_of("<!-- willow-model\ntest memory: none\n-->")[0] == {
        "test memory": None
    }
    assert seat.settings_of("<!-- willow-model\nsteps: not in the header\n-->")[0] == {}
    for bad, why in (("steps: 0", "steps, 0, isn't a whole number from 1 to 500"),
                     ("fix runs: 12", "fix runs, 12, isn't"),
                     ("mend lines: three", "mend lines, three, isn't"),
                     ("test memory: lots", "test memory, lots, isn't a size")):  # fmt: skip
        got, said = seat.settings_of(f"<!-- willow-model\n{bad}\n-->")
        assert got == {} and why in said, said


def test_a_capped_run_fails_on_its_own_and_none_holds_nothing():
    import subprocess

    eat = [sys.executable, "-c", "b = bytearray(600 * 1024 * 1024); print('ate')"]
    held = subprocess.run(eat, capture_output=True, text=True, check=False,
                          **runtime.capped(300 * 1024**2))  # fmt: skip
    assert held.returncode != 0 and "ate" not in held.stdout
    assert runtime.capped(None) == {} and runtime.capped(0) == {}
    assert runtime.memory() > 0


def carded_repo(repo, tmp_path, server, header: str):
    """REPO's box with a model added, its card's header given HEADER, and
    the card on the record again."""
    w = gguf(tmp_path / "tiny.gguf")
    box = repo.parent / "box"
    assert (
        rat(
            "model", "add", "--box", box, "--weights", w, "--runs", server.url
        ).returncode
        == 0
    )
    card = runtime.card_of(box, w)
    card.write_text(card.read_text().replace("-->", header + "\n-->", 1))
    return box, w, card


def test_the_cards_settings_run_the_seat(repo, tmp_path, server):
    box, w, card = carded_repo(
        repo, tmp_path, server, "steps: 2\nfix runs: 1\ntest memory: none"
    )
    server.replies = [act("Glob", pattern="*"), act("Read", path="src/net.py")]
    got = code(repo, server, "wander", more=["--weights", w])
    assert got.returncode == 2 and "isn't the card on your record" in got.stderr, (
        "changed unseen"
    )
    assert rat("model", "again", "--box", box, "--weights", w).returncode == 0
    got = code(repo, server, "wander", more=["--weights", w])
    assert (
        "  card   steps 2, stuck after 4, flips 2, mend lines 3, fix runs 1, test memory no limit "
        "(tiny.gguf's card)"
    ) in got.stdout
    assert "stopped after 2 steps" in got.stdout
    got = code(repo, server, "wander", more=["--weights", w, "--steps", "1"])
    assert "  card   steps 1," in got.stdout, "--steps still wins"


def ollama_store(tmp_path, monkeypatch, tag="tiny:1b"):
    """An Ollama store as Ollama keeps one: TAG's manifest naming its model
    layer, and the layer under its SHA-256 (a GGUF header and nothing more)."""
    import hashlib

    store = tmp_path / "ollama"
    body = gguf(tmp_path / "w.gguf").read_bytes()
    name = "sha256-" + hashlib.sha256(body).hexdigest()
    (store / "blobs").mkdir(parents=True)
    (store / "blobs" / name).write_bytes(body)
    model, t = tag.split(":")
    m = store / "manifests" / "registry.ollama.ai" / "library" / model / t
    m.parent.mkdir(parents=True)
    layer = {"mediaType": "application/vnd.ollama.image.model"}
    layer["digest"] = name.replace("-", ":", 1)
    m.write_text(json.dumps({"layers": [layer]}))
    monkeypatch.setenv("OLLAMA_MODELS", str(store))
    return store / "blobs" / name


def test_a_card_is_made_from_an_ollama_tag_and_runs_that_tag(
    repo, tmp_path, server, monkeypatch
):
    """Ollama keeps a tag's weights under their SHA-256 (`blobs/sha256-...`):
    `model add --ollama TAG` finds the file from Ollama's manifest (Willow's
    model-shelf) and makes its card, and `code --model TAG` runs as it sets,
    with no weights path typed (the owner's word, 2026-12-19)."""
    weights = ollama_store(tmp_path, monkeypatch)
    box = repo.parent / "box"
    got = rat("model", "add", "--box", box, "--ollama", "nope:1b")
    assert got.returncode == 2 and "isn't an Ollama tag on this machine" in got.stderr
    got = rat("model", "add", "--box", box, "--ollama", "all")
    assert got.returncode == 0, got.stdout + got.stderr
    card = runtime.card_of(box, weights)
    text = card.read_text()
    assert "serves: tiny:1b" in text and "runs: http://127.0.0.1:11434/v1" in text
    assert "name: tiny:1b" in text and "name: tiny\n" not in text, (
        "a tag's card goes by its tag: two tags of one model are two rows"
    )
    again = rat("model", "add", "--box", box, "--ollama", "all")
    assert "tiny:1b: has a card already" in again.stdout
    card.write_text(text.replace("-->", "steps: 2\n-->", 1))
    assert rat("model", "again", "--box", box, "--weights", weights).returncode == 0
    server.replies = [act("Glob", pattern="*"), act("Read", path="src/net.py")]
    got = code(repo, server, "wander", model="tiny:1b")
    assert "(tiny:1b's card)" in got.stdout and "  card   steps 2," in got.stdout, (
        got.stdout
    )
    assert "stopped after 2 steps" in got.stdout


def test_a_tags_file_that_names_no_model_is_named_by_its_tag(
    repo, tmp_path, monkeypatch
):
    """Ollama's gemma3:4b and qwen3.5 hold no general.name: the tag names
    the model on its card, or model-card refuses the card as nameless."""
    import hashlib

    weights = ollama_store(tmp_path, monkeypatch, tag="gemma3:4b")
    body = gguf(tmp_path / "n.gguf", name=None).read_bytes()
    nameless = weights.with_name("sha256-" + hashlib.sha256(body).hexdigest())
    nameless.write_bytes(body)
    manifest = next((tmp_path / "ollama" / "manifests").rglob("4b"))
    manifest.write_text(manifest.read_text().replace(weights.name[7:], nameless.name[7:]))  # fmt: skip
    box = repo.parent / "box"
    got = rat("model", "add", "--box", box, "--ollama", "all")
    assert got.returncode == 0, got.stdout + got.stderr
    text = runtime.card_of(box, nameless).read_text()
    assert "name: gemma3:4b" in text and "not in the header\nname" not in text


def test_a_card_that_sets_a_bad_value_runs_nothing(repo, tmp_path, server):
    box, w, card = carded_repo(repo, tmp_path, server, "steps: lots")
    rat("model", "again", "--box", box, "--weights", w)
    got = code(repo, server, "wander", more=["--weights", w])
    assert got.returncode == 2 and "its steps, lots, isn't a whole number" in got.stderr
    assert server.sent == []
    got = code(repo, server, "wander", more=["--weights", tmp_path / "other.gguf"])
    assert got.returncode == 2 and "other.gguf has no card" in got.stderr


def test_with_no_card_the_machine_sets_what_tests_may_take(repo, server):
    server.replies = [DONE]
    got = code(repo, server, "wander")
    said = re.search(r"  card   steps 25, stuck after 4, flips 2, mend lines 3, "
                     r"fix runs 3, test memory ([\d.]+) GiB\n", got.stdout)  # fmt: skip
    assert said, got.stdout
    # what is free moves a little between the two looks
    assert abs(float(said.group(1)) - runtime.tests_memory() / 1024**3) < 0.6


def test_the_tests_limit_counts_what_is_free(monkeypatch):
    g = 1024**3
    monkeypatch.setattr(runtime, "memory", lambda: 16 * g)
    for free, most in ((15, 8), (10, 8), (7, 5), (4.5, 2.5), (1, 2), (None, 8)):
        monkeypatch.setattr(
            runtime, "memory_free", lambda f=free: None if f is None else int(f * g)
        )
        assert runtime.tests_memory() == most * g, free
    monkeypatch.setattr(runtime, "memory", lambda: 0)
    assert runtime.tests_memory() is None


@pytest.mark.parametrize(
    "measured, before, now, after",
    [
        (True, 8, 3, 3),  # the server loaded its model when it was asked
        (True, 3, 8, 3),  # never raised
        (False, 8, 3, 8),  # a card's, or yours
        (False, None, 3, None),
    ],
)
def test_the_first_reply_lowers_the_tests_limit_once(repo, monkeypatch, measured, before, now, after):  # fmt: skip
    g = 1024**3
    s = a_seat(repo, seat_root())
    said: list[str] = []
    s.say, s.measured, s.memory = said.append, measured, before and before * g
    was = s.cap
    monkeypatch.setattr(s.rt, "tests_memory", lambda: now * g)
    s.told("m", [{"role": "user", "content": "q"}], "(no reply: TimeoutError)")
    assert s.memory == (before and before * g), "no model answered yet"
    s.told("m", [{"role": "user", "content": "q"}], "a reply")
    assert s.memory == (after and after * g)
    lowered = after != before
    assert (s.cap is not was) == lowered
    assert any("3.0 GiB now the model is loaded" in x for x in said) == lowered
    monkeypatch.setattr(s.rt, "tests_memory", lambda: g)
    s.told("m", [{"role": "user", "content": "q"}], "another")
    assert s.memory == (after and after * g), "looked at once"


def test_sizes_follow_the_window():
    assert seat.sizes(8192) == {"reply": 2048, "read": 6000, "lines": 300, "kept": 6,
                                "first": 8, "fix reply": 1024}  # fmt: skip
    small, big = seat.sizes(2048), seat.sizes(1_000_000)
    assert small["reply"] == 512 and small["kept"] == 2 and small["fix reply"] == 256
    assert big["reply"] == 8192 and big["read"] == 24000, "four times at most"


def test_the_window_is_the_servers_and_sizes_the_reply(repo, server):
    server.n_ctx = 4096
    server.replies = [DONE]
    got = code(repo, server, "wander")
    assert "  window 4096 tokens (its server, llama.cpp's /props" in got.stdout
    assert server.sent[0]["max_tokens"] == 1024


def test_a_cards_context_wins_over_the_server(repo, tmp_path, server):
    box, w, _ = carded_repo(repo, tmp_path, server, "context: 16384")
    rat("model", "again", "--box", box, "--weights", w)
    server.replies = [DONE]
    got = code(repo, server, "wander", more=["--weights", w])
    assert "  window 16384 tokens (its card): replies up to 4096" in got.stdout
    assert server.sent[0]["max_tokens"] == 4096


def test_steps_kept_whole_are_as_many_as_the_window_holds(repo, server):
    server.n_ctx = 8192
    for i in range(5):
        (repo / f"big{i}.py").write_text(
            "".join(f"x{i}_{n} = {n}\n" for n in range(900))
        )
    server.replies = [act("Read", path=f"big{i}.py") for i in range(5)] + [DONE]
    got = code(repo, server, "read them all")
    assert got.returncode == 0, got.stdout
    last = server.sent[-1]["messages"]
    kept = sum(1 for m in last if m["role"] == "assistant")
    assert 0 < kept < 5, "fewer than five reads kept whole"
    assert "Done before, a line a step" in json.dumps(last)


def test_a_cards_stuck_after_hands_on_sooner(repo, tmp_path, server):
    box, w, _ = carded_repo(repo, tmp_path, server, "stuck after: 2")
    rat("model", "again", "--box", box, "--weights", w)
    read, glob = act("Read", path="src/net.py"), act("Glob", pattern="*")
    server.replies = [read, glob, read, glob, DONE]
    got = code(repo, server, "wander", more=["--weights", w])
    assert "stopped: the model asked for the same action a second time" in got.stdout
    assert len(server.sent) == 3
    server.replies, server.sent = [glob, glob, glob, DONE], []
    got = code(repo, server, "wander", more=["--weights", w])
    assert "stopped: the model gave the same reply twice running" in got.stdout


def test_a_cards_flips_ends_a_flipping_model_sooner(repo, tmp_path, server):
    box, w, _ = carded_repo(repo, tmp_path, server, "flips: 1")
    rat("model", "again", "--box", box, "--weights", w)
    (repo / "src" / "calc.py").write_text("def double(x):\n    return x\n")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_calc.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))\n"
        "import calc\n\n\ndef test_double():\n    assert calc.double(4) == 8\n"
    )

    def to(a, b):
        return act(
            "Edit", path="src/calc.py", old=f"    return {a}", new=f"    return {b}"
        )

    flips = [to("x", "x - 7"), to("x - 7", "x - 9"), to("x - 9", "x - 7")]
    server.replies = [act("Read", path="src/calc.py"), *flips, DONE]
    got = code(repo, server, "make double double", "y", "y", "y", more=["--weights", w])
    assert "flips 1," in got.stdout
    assert (
        "stopped: the model put a file back as an earlier edit left it, failing, once"
        in got.stdout
    )


def test_ordinals():
    assert [seat.nth(n) for n in (2, 4, 10, 12)] == [
        "a second",
        "a fourth",
        "a tenth",
        "a 12th",
    ]
    assert [seat.times(n) for n in (2, 3, 5)] == ["twice", "three times", "5 times"]


def test_a_file_the_task_keeps_is_refused(repo, server):
    (repo / "src" / "calc.py").write_text("def double(x):\n    return x\n")
    (repo / "tests").mkdir()
    test = (
        "import sys\nfrom pathlib import Path\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))\n"
        "import calc\n\n\ndef test_double():\n    assert calc.double(4) == 8\n"
    )
    (repo / "tests" / "test_calc.py").write_text(test)
    cheat = act("Edit", path="tests/test_calc.py", old="== 8", new="== 4")
    server.replies = [act("Read", path="tests/test_calc.py"), cheat, DONE]
    got = code(repo, server,
               "make double double its argument. Don't change tests/test_calc.py.", "y")  # fmt: skip
    assert "  refused tests/test_calc.py: the task says not to change it" in got.stdout
    assert (repo / "tests" / "test_calc.py").read_text() == test
    assert "Refused: the task says not to change tests/test_calc.py" in told(server, 2)


def test_a_refused_edit_names_the_code_the_failure_runs_through(two, server):
    """Refused the test file the task keeps, the 7B sent the same edit to it
    three times (sympy-14817 and 11897, 2026-12-27): "change the code it
    tests" named no code. The refusal names the files the failure runs
    through."""
    cheat = act("Edit", path="tests/test_client.py", old="3}", new="None}")
    server.replies = [cheat, FIX, DONE]
    code(two, server, TASK + " Don't change tests/test_client.py.", "y")
    refused = told(server, 1)
    assert "Refused: the task says not to change tests/test_client.py" in refused
    assert "the failure runs through src/client.py" in refused


def test_kept_reads_only_the_files_a_task_names():
    import seat
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    assert seat.kept("Fix it. Don't change tests/test_seat.py or seat.py.", root) == {
        "tests/test_seat.py", "seat.py"}  # fmt: skip
    assert seat.kept("leave README.md alone", root) == {"README.md"}
    assert seat.kept("Don't change anything you haven't read.", root) == set()
    assert seat.kept("Change seat.py so it works.", root) == set()


@pytest.mark.skipif(sys.platform == "win32", reason="no resource module")
def test_a_command_past_the_memory_limit_gets_memoryerror(tmp_path):
    import tools

    cap = runtime.capped(300 * 1024**2)
    grow = "b = bytearray(%d); print('held')" % (600 * 1024**2)
    code, out = tools.run(tmp_path, [sys.executable, "-c", grow], cap=cap)
    assert code != 0 and out.endswith("MemoryError")
    code, out = tools.run(tmp_path, [sys.executable, "-c", "b = bytearray(10**6); print('held')"], cap=cap)  # fmt: skip
    assert (code, out) == (0, "held")


@pytest.mark.skipif(sys.platform == "win32", reason="no resource module")
def test_tests_that_grow_past_the_limit_fail_in_the_checks(repo, server):
    (repo / "src" / "calc.py").write_text("def double(x):\n    return x\n")
    (repo / "tests").mkdir()
    (repo / "tests" / "test_calc.py").write_text(
        "import sys\nfrom pathlib import Path\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))\n"
        "import calc\n\n\ndef test_double():\n    assert calc.double(4) == 8\n"
    )
    wild = act("Edit", path="src/calc.py", old="    return x",
               new=f"    return len(bytearray({runtime.memory() // 2 + 1024**3})) and x * 2")  # fmt: skip
    server.replies = [act("Read", path="src/calc.py"), wild, DONE]
    got = code(repo, server, "make double double its argument", "y", "n")
    assert "MemoryError" in told(server, 2), got.stdout


def test_a_server_is_waited_for_until_it_comes_back(server):
    import socket

    import seat

    assert seat.came_back(server.url, 0)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        closed = f"http://127.0.0.1:{s.getsockname()[1]}/v1"
    assert not seat.came_back(closed, 0.3, every=0.1)


def test_model_with_no_name_opens_the_picker_at_a_terminal(repo, monkeypatch):
    s = a_seat(repo, seat_root())
    said: list[str] = []
    picked: list[list[str]] = []

    class Say:
        def __call__(self, text=""):
            said.append(text)

        def pick(self, title, rows, at):
            picked.append(rows)
            assert at == 0 and rows[0].endswith("← now")
            return 1

    s.say = Say()
    monkeypatch.setattr(s, "picking", lambda: True)
    monkeypatch.setattr(s, "servers", lambda: [("ollama", "http://127.0.0.1:9", ["m", "coder"])])  # fmt: skip
    monkeypatch.setattr(s.rt, "ollama_tags", lambda root=None: {})
    s.command("/model")
    assert len(picked) == 1 and "coder  ollama · no card" in picked[0][1]
    assert s.model == "coder" and said[-1].startswith("  model  now coder on ollama")


def test_fix_runs_a_tag_as_its_card_sets_too(repo, tmp_path, server, monkeypatch):
    """`rat fix --model TAG` finds the tag's card as `rat code` does, so an
    Ollama model needs no weights path typed for fix either."""
    weights = ollama_store(tmp_path, monkeypatch)
    box = repo.parent / "box"
    assert rat("model", "add", "--box", box, "--ollama", "tiny:1b").returncode == 0

    def fix_with(tag):
        return subprocess.run(
            [sys.executable, str(ROOT / "runtime.py"), "fix", "--box", box,
             "--url", server.url, "--model", tag, "--to", repo],
            capture_output=True, text=True, encoding="utf-8", cwd=ROOT, check=False,
        )  # fmt: skip

    assert (
        "  card   tiny:1b's card, which sets nothing yet" in fix_with("tiny:1b").stdout
    )
    card = runtime.card_of(box, weights)
    card.write_text(card.read_text().replace("-->", "fix runs: 1\n-->", 1))
    got = fix_with("tiny:1b")
    assert got.returncode == 2 and "isn't the card on your record" in got.stderr, (
        "a card changed unseen runs nothing in fix either"
    )
    assert rat("model", "again", "--box", box, "--weights", weights).returncode == 0
    got = fix_with("tiny:1b")
    assert "  card   tiny:1b's card\n" in got.stdout, got.stdout + got.stderr
    assert "  card   " not in fix_with("gemma3:4b").stdout, "no card: no line"


def test_a_question_is_answered_in_words_with_no_result_or_tests(repo, server):
    """Claude Code doesn't only code (the owner's word, 2026-12-20): a turn
    that changes nothing ends in the model's answer, shown as text, with no
    result line, no tests and no hand to fix."""
    server.replies = [
        act("Read", path="src/net.py"),
        act("Done", say="RETRY_LIMIT is 3.\nfetch tries that many times."),
    ]
    got = code(repo, server, "what is the retry limit?")
    assert (
        "  answer RETRY_LIMIT is 3.\n         fetch tries that many times."
        in got.stdout
    )
    assert "result " not in got.stdout and "rat fix" not in got.stdout
    rule = server.sent[0]["messages"][0]["content"]
    assert "A question\nis answered, not turned into a change" in rule


def test_the_sitting_remembers_its_earlier_turns(repo, server):
    server.replies = [
        act("Done", say="RETRY_LIMIT is 3."),
        act("Done", say="Because net.py says so."),
    ]
    code(repo, server, "what is the retry limit?", "why that number?")
    second = server.sent[1]["messages"][1]["content"]
    assert second.startswith(
        "Earlier in this sitting:\n- They said: what is the retry limit?\n"
        "  You: RETRY_LIMIT is 3.\n\nNow they say:\nwhy that number?"
    ), second
    assert "Earlier" not in server.sent[0]["messages"][1]["content"]


def test_a_sitting_is_kept_beside_the_box_and_the_next_is_told_it(repo, server):
    server.replies = [READ, act("Done", say="RETRY_LIMIT is 3.")]
    first = code(repo, server, "what is the retry limit?")
    kept = repo.parent / "box.rat" / "sittings.jsonl"
    assert kept.is_file(), first.stdout + first.stderr
    turns = [json.loads(s) for s in kept.read_text().splitlines()]
    assert len(turns) == 1
    t = turns[0]
    assert t["said"] == "what is the retry limit?" and t["reply"] == "RETRY_LIMIT is 3."
    assert [a[0] for a in t["acts"]] == ["Read"] and t["changed"] == []
    assert t["code"] == 0 and t["model"] == "gemma3:4b"
    assert not (repo / "sittings.jsonl").exists(), (
        "the record is the box's, not the repo's"
    )

    server.replies = [act("Done", say="Because net.py says so.")]
    got = code(repo, server, "/status", "why that number?")
    assert "1 turn, ended " in got.stdout, got.stdout
    opening = server.sent[-1]["messages"][1]["content"]
    assert opening.startswith("You have spoken with them before, in this repository")
    assert ("- They said: what is the retry limit?\n  You: RETRY_LIMIT is 3.\n\n"
            "Now they say:\nwhy that number?") in opening  # fmt: skip
    assert len(kept.read_text().splitlines()) == 2


def test_what_was_asked_last_time_is_answered_by_code_from_the_record(repo, server):
    server.replies = [act("Done", say="RETRY_LIMIT is 3.")]
    code(repo, server, "what is the retry limit?")
    asked = len(server.sent)
    got = code(repo, server, "what did I ask you last time?")
    assert len(server.sent) == asked, "no model asked"
    assert "  record the sittings kept beside the box, read by code" in got.stdout
    assert "  answer Last time (" in got.stdout
    assert "- you said: what is the retry limit?" in got.stdout
    assert "RETRY_LIMIT is 3." in got.stdout
    # code's answer about the record isn't itself carried: the next asks of
    # the sitting before it still
    got = code(repo, server, "what did we do last time?")
    assert "- you said: what is the retry limit?" in got.stdout, got.stdout


def test_earlier_in_this_sitting_is_answered_from_this_sitting(repo, server):
    server.replies = [act("Done", say="RETRY_LIMIT is 3.")]
    got = code(repo, server, "what is the retry limit?", "what did I ask before?")
    assert "  answer Earlier in this sitting:" in got.stdout
    assert len(server.sent) == 1


def test_a_reply_that_did_not_stand_is_not_carried(repo, server):
    server.replies = [act("Done", say="RETRY_LIMIT is 3.")]
    code(repo, server, "what is the retry limit?")
    server.replies = [act("Done", say="I'm sorry, but I don't have a record of that.")]
    code(repo, server, "and the timeout?")
    server.replies = [act("Done", say="It is in net.py.")]
    code(repo, server, "where is it set?")
    opening = server.sent[-1]["messages"][1]["content"]
    assert "RETRY_LIMIT is 3." in opening, "the last sitting that stood"
    assert "I'm sorry" not in opening
    kept = (repo.parent / "box.rat" / "sittings.jsonl").read_text().splitlines()
    assert [json.loads(s)["stood"] for s in kept] == [True, False, True]


def test_a_change_you_said_no_to_isnt_told_to_the_next_sitting(repo, server):
    """2026-12-29: told its change "was not added as requested", the 7B gave
    the same task up in the next sitting."""
    server.replies = [READ, EDIT, act("Done", say="It was not raised as requested.")]
    code(repo, server, "raise the retry limit to 5", "n")
    server.replies = [READ, EDIT, DONE]
    n = len(server.sent)
    got = code(repo, server, "raise the retry limit to 5", "y")
    assert "not raised" not in server.sent[n]["messages"][1]["content"]
    assert "result 1 file changed" in got.stdout
    server.replies = [READ]
    code(repo, server, "is it raised?")
    assert "raise the retry limit to 5" in server.sent[-1]["messages"][1]["content"]


def test_you_are_still_told_of_a_change_you_said_no_to(repo, server):
    server.replies = [READ, EDIT, act("Done", say="It was not raised as requested.")]
    code(repo, server, "raise the retry limit to 5", "n")
    got = code(repo, server, "what did we do last time?")
    assert "you said: raise the retry limit to 5" in got.stdout


def test_a_done_that_only_says_what_it_will_do_is_sent_back_once(repo, server):
    will = act("Done", say="I have read net.py. I will now proceed with raising it.")
    server.replies = [will, READ, EDIT, DONE]
    got = code(repo, server, "raise the retry limit to 5", "y").stdout
    assert "only says what you will do" in told(server, 1)

    def may(n):
        return {a["properties"]["tool"]["enum"][0] for a in
                server.sent[n]["response_format"]["json_schema"]["schema"]["anyOf"]}  # fmt: skip

    assert "Done" in may(0) and "Done" not in may(1) and "Done" in may(2)
    assert "result 1 file changed: src/net.py" in got
    server.replies = [will, will]
    n = len(server.sent)
    got = code(repo, server, "raise the retry limit to 6").stdout
    assert len(server.sent) - n == 2 and "  answer I have read net.py." in got


@pytest.mark.parametrize("say", ["RETRY_LIMIT is 3.", "It will change when you edit net.py.",
                                 "I'll be glad to help. What would you like to do?"])  # fmt: skip
def test_an_answer_that_promises_no_change_is_an_answer(repo, server, say):
    server.replies = [act("Done", say=say)]
    code(repo, server, "what is the retry limit?")
    assert len(server.sent) == 1


def test_forget_drops_the_last_sitting(repo, server):
    server.replies = [act("Done", say="RETRY_LIMIT is 3.")]
    code(repo, server, "what is the retry limit?")
    server.replies = [act("Done", say="Hello.")]
    got = code(repo, server, "/forget", "hello")
    assert "  forgot the last sitting" in got.stdout
    assert "spoken with them before" not in server.sent[-1]["messages"][1]["content"]


def test_ask_serves_the_boxs_passages_and_a_cite_never_served_is_struck(repo, server):
    server.replies = [
        act("Ask", question="retry limit"),
        act("Done", say="It is 3 [src/net.py:1]."),
        act("Done", say="It is 3 [src/other.py:9]."),
    ]
    got = code(repo, server, "what is the retry limit?", "and where else?")
    assert "  served " in got.stdout and "src/net.py:1" in got.stdout
    assert "[src/net.py:1]" in told(server, 1), "the passage, cited by where"
    assert "  answer It is 3 [src/net.py:1]." in got.stdout
    assert "  struck it cites src/other.py:9, which it wasn't served this sitting" in got.stdout  # fmt: skip
    assert "  answer It is 3 [src/other.py:9]" not in got.stdout


def test_a_passage_search_gave_may_be_cited(repo, monkeypatch):
    """Search serves the box's passages as Ask does: a reply citing one is
    not struck as never served."""
    s = a_seat(repo, seat_root())
    monkeypatch.setattr(s.rt, "read", lambda box, words: {
        "state": "served", "served": [{"where": "src/tally.py:1", "text": "def total(xs):"}]})  # fmt: skip
    assert "src/tally.py:1" in s.places("total")
    assert s.struck("Done: total sums them [src/tally.py:1]") == []
    assert s.struck("Done [src/other.py:9]") == ["src/other.py:9"], "still struck"


def test_the_row_picked_is_the_server_moved_to(repo, monkeypatch):
    """Two servers offer one name: the one picked is the one the sitting
    moves to, not the first that offers it."""
    s = a_seat(repo, seat_root())
    said: list[str] = []

    class Say:
        def __call__(self, text=""):
            said.append(text)

        def pick(self, title, rows, at):
            return 3  # llama on 8080 offers m, coder; ollama on 11434 offers m, coder

    s.say = Say()
    monkeypatch.setattr(s, "picking", lambda: True)
    monkeypatch.setattr(s, "servers", lambda: [
        ("llama.cpp", "http://127.0.0.1:8080/v1", ["m", "coder"]),
        ("ollama", "http://127.0.0.1:11434/v1", ["m", "coder"])])  # fmt: skip
    monkeypatch.setattr(s.rt, "ollama_tags", lambda root=None: {})
    s.command("/model")
    assert (s.model, s.url) == ("coder", "http://127.0.0.1:11434/v1"), said[-1]


def test_steps_given_on_the_command_line_outlast_a_model_switch(repo):
    """--steps wins over any card, after /model as before it."""
    s = a_seat(repo, seat_root())
    s.steps_given = 60
    s.set_by({"steps": 10}, "tiny")
    assert s.steps == 60
    s.steps_given = 0
    s.set_by({}, "")
    assert s.steps == 25


@pytest.mark.skipif(sys.platform == "win32", reason="no resource module")
def test_a_cap_above_a_hard_limit_already_set_holds_to_that_limit(tmp_path):
    """Under a shell's ulimit -v lower than the cap, the run still runs, held
    to the lower limit, not refused in setrlimit."""
    child = (
        "import resource, subprocess, sys\n"
        f"sys.path.insert(0, {str(ROOT)!r})\n"
        "import runtime\n"
        "resource.setrlimit(resource.RLIMIT_AS, (4 * 1024**3, 4 * 1024**3))\n"
        "got = subprocess.run([sys.executable, '-c', 'print(\"ran\")'], capture_output=True, text=True,\n"
        "                     **runtime.capped(64 * 1024**3))\n"
        "print(got.returncode, got.stdout.strip())\n"
    )
    got = subprocess.run([sys.executable, "-c", child], capture_output=True, text=True, check=False)  # fmt: skip
    assert got.stdout.strip() == "0 ran", got.stdout + got.stderr


def test_two_tags_of_one_model_are_two_cards_each_on_the_record(
    repo, tmp_path, server, monkeypatch
):
    """A q4 and a q8 of one model share the header's name: each tag's card
    goes by its tag, so adding both leaves both usable."""
    import hashlib

    weights = ollama_store(tmp_path, monkeypatch)
    body = weights.read_bytes() + b"\0" * 8  # another file, the same header
    q8 = weights.with_name("sha256-" + hashlib.sha256(body).hexdigest())
    q8.write_bytes(body)
    m = (
        tmp_path
        / "ollama"
        / "manifests"
        / "registry.ollama.ai"
        / "library"
        / "tiny"
        / "1b-q8"
    )
    layer = {"mediaType": "application/vnd.ollama.image.model", "digest": q8.name.replace("-", ":", 1)}  # fmt: skip
    m.write_text(json.dumps({"layers": [layer]}))
    box = repo.parent / "box"
    got = rat("model", "add", "--box", box, "--ollama", "all")
    assert got.returncode == 0, got.stdout + got.stderr
    for tag in ("tiny:1b", "tiny:1b-q8"):
        server.replies = [DONE]
        got = code(repo, server, "wander", model=tag)
        assert f"({tag}'s card)" in got.stdout, (tag, got.stdout + got.stderr)


def test_fix_takes_the_tests_the_task_names_not_every_test_file(repo):
    """A task naming its test file hands fix that file alone; one naming
    none hands it every test file."""
    (repo / "tests").mkdir(exist_ok=True)
    for name in ("test_a.py", "test_b.py"):
        (repo / "tests" / name).write_text("def test_x():\n    pass\n")
    s = a_seat(repo, seat_root())
    s.said_task = "Change the code so the tests in tests/test_a.py pass."
    assert s.tests_for() == ["tests/test_a.py"]
    s.said_task = "Make it faster."
    assert {"tests/test_a.py", "tests/test_b.py"} <= set(s.tests_for())


def test_a_first_look_longer_than_the_window_gives_way(repo):
    """The opening alone over the window: its first look is cut until the
    chat fits, and is whole again for the next ask."""
    s = a_seat(repo, seat_root())
    s.window, s.sizes = 2000, dict(s.sizes, reply=200)
    s.first, s.the_plan = "word " * 5000, ""
    out = s.chat("do it", [])
    assert s.weight(out) + 200 <= 2000
    assert "the rest of the first look is left out" in out[1]["content"]
    assert s.first == "word " * 5000


def test_a_block_copied_without_its_indent_goes_back_at_it(tmp_path):
    """The 7B copies a method's def line without its four spaces and writes
    the new def and body as if it stood at column 0: every new line goes
    back at the method's depth, and the file compiles. A block whose later
    lines already hold the depth is left as it is."""
    import tools

    def edit(new):
        (tmp_path / "f.py").write_text("class A:\n    def f(self):\n        return 1\n")
        return tools.edited(tmp_path, "f.py", "def f(self):", new)

    got, why = edit("def g(self):\n    return 2\n\ndef f(self):")
    assert why == "" and got == (
        "class A:\n    def g(self):\n        return 2\n\n    def f(self):\n"
        "        return 1\n"
    )
    compile(got, "f.py", "exec")
    kept, _ = edit("def g(self):\n        return 2\n\n    def f(self):")
    assert kept == got


def test_an_edit_that_breaks_a_file_that_compiled_is_refused(tmp_path):
    """An edit leaving a compiling .py unable to compile is not made, and
    the model is told where; a file that never compiled can still change."""
    import seat

    p = tmp_path / "f.py"
    p.write_text("def f():\n    return 1\n")
    why = seat.breaks(p, "def f():\nreturn 1\n")
    assert "unable to compile at line 2" in why
    assert seat.breaks(p, "def f():\n    return 2\n") == ""
    p.write_text("def f(:\n")
    assert seat.breaks(p, "def f(:\n  x\n") == ""
    assert seat.breaks(tmp_path / "notes.txt", "def f(:") == ""


def test_done_with_nothing_changed_while_the_named_tests_fail_is_sent_back(
    repo, server
):
    """The task names a test file that fails now; the model says Done and
    has changed nothing: it is sent back once, then the sitting stops as
    a stuck one, never ending in its words as an answer."""
    tested(repo)
    server.replies = [DONE, DONE, DONE]
    got = code(repo, server, "make tests/test_net.py pass")
    assert "Nothing was changed, and tests/test_net.py fail now" in told(server, 1)
    assert "sent back" in got.stdout
    assert "stopped: it said Done, and nothing was changed" in got.stdout
    assert "  answer " not in got.stdout
    assert len(server.sent) == 2


def test_a_refused_edit_is_no_change_when_done_is_weighed(repo, server):
    """The 7B's one edit was to the test file the task keeps, refused, then
    Done: "Task cannot be completed" ended the sitting as if it had tried
    (sympy-14817, 2026-12-27). A refused edit changes nothing: the Done is
    sent back as any Done with nothing changed is."""
    tested(repo)
    cheat = act("Edit", path="tests/test_net.py", old="import", new="import")
    server.replies = [cheat, DONE, DONE]
    got = code(repo, server,
               "make tests/test_net.py pass. Don't change tests/test_net.py.")  # fmt: skip
    assert "  refused tests/test_net.py" in got.stdout
    assert "Nothing was changed, and tests/test_net.py fail now" in told(server, 2)
    assert "stopped: it said Done, and nothing was changed" in got.stdout


def test_done_with_nothing_changed_is_an_answer_when_no_named_test_fails(repo, server):
    """A question, or a task whose named tests pass: Done with nothing
    changed is the model's answer, as before."""
    tested(repo)
    (repo / "src/net.py").write_text("RETRY_LIMIT = 5\n")
    server.replies = [DONE]
    got = code(repo, server, "is tests/test_net.py right?")
    assert "  answer Raised the retry limit to 5." in got.stdout
    assert len(server.sent) == 1


def edit_with(repo, monkeypatch, slow, new):
    """(the seat, what the model is told) of an edit of net.py to NEW, two
    test files reaching it: one quick, and SLOW."""
    (repo / "test_net.py").write_text(
        "from src import net\n\n\ndef test_net():\n    assert net.RETRY_LIMIT > 2\n"
    )
    (repo / "test_slow.py").write_text(slow)
    monkeypatch.setattr(seat, "TOGETHER", 4)
    monkeypatch.setattr(seat, "ALONE", 6)
    said = []
    s = seat.Seat(repo, repo.parent / "box", seat_root(), "http://127.0.0.1:9", "m",
                  answer=lambda *a: "y", say=lambda *a: said.append(" ".join(map(str, a))),
                  mends=False)  # fmt: skip
    p = repo / "src" / "net.py"
    was = p.read_text()
    p.write_text(was.replace("RETRY_LIMIT = 3", new))
    return s, s.checked("Edit", p, was=was), "\n".join(said)


SLEEPS = "import time\n\nimport src.net as net\n\n\ndef test_slow():\n    assert net\n    time.sleep(30)\n"  # fmt: skip


def test_tests_that_never_end_in_time_are_not_an_edit_s_failure(repo, monkeypatch):
    s, told, said = edit_with(repo, monkeypatch, SLEEPS, "RETRY_LIMIT = 5")
    assert not s.failed, told
    assert "1 test file reach" in told and "(test_net.py): passes." in told, told
    assert "without the edit either" in told and "test_slow.py" in told, told
    assert "RETRY_LIMIT = 5" in (repo / "src" / "net.py").read_text()
    assert not (repo.parent / "box.rat" / "trying.json").exists()


def test_a_failure_shows_beside_tests_that_never_end_in_time(repo, monkeypatch):
    s, told, said = edit_with(repo, monkeypatch, SLEEPS, "RETRY_LIMIT = 1")
    assert s.failed and "FAILED test_net.py::test_net" in told, told
    assert "test_slow.py" in told, told


def test_an_edit_that_makes_a_test_hang_still_fails(repo, monkeypatch):
    slow = SLEEPS.replace("    time.sleep", "    if net.RETRY_LIMIT == 5:\n        time.sleep")  # fmt: skip
    s, told, said = edit_with(repo, monkeypatch, slow, "RETRY_LIMIT = 5")
    assert s.failed and "ran past" in told, told
