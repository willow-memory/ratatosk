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
    repo, server, *lines, steps=None, more=(), hand=False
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
         "--url", server.url, "--model", "gemma3:4b", "--to", repo, *more],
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
        "Search", "Read", "Glob", "Edit", "Write", "Bash", "Done"}  # fmt: skip
    assert told(server, 1).startswith("Result:\n1\tRETRY_LIMIT = 3")
    assert "Edited src/net.py" in told(server, 2)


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
    assert "  not    hook-read-first blocked it:" in got.stdout, (
        "the person is told why too, not the model alone"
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


def test_an_edit_that_doesnt_compile_is_said_and_no_test_runs(repo, server):
    tested(repo)
    broken = act(
        "Edit", path="src/net.py", old="RETRY_LIMIT = 3", new="RETRY_LIMIT = = 5"
    )
    server.replies = [READ, broken, DONE]
    code(repo, server, "raise the retry limit to 5", "y")
    assert (
        "src/net.py doesn't compile, so no test was run:\nsrc/net.py:1: invalid syntax"
        in told(server)
    )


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
    server.replies = ["sure! I will edit the file", act("Read"), DONE]
    got = code(repo, server, "edit it")
    assert got.returncode == 0
    assert "wasn't one action" in told(server, 1)
    assert "wasn't one action" in told(server, 2)


def test_the_same_non_action_three_times_ends_the_task(repo, server):
    server.replies = ["hmm"] * 5
    got = code(repo, server, "edit it")
    assert got.returncode == 42 and len(server.sent) == 3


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
    assert got.stdout.count("done   ") == 2 and len(server.sent) == 2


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
    assert out.count("not sealed by you: hook-guard, hook-leaks") == 1, out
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
        "next   not Read again: one of Search, Glob, Edit, Write, Bash, Done"
        in got.stdout
    )
    assert [allowed_tools(s) for s in server.sent][2:] == [
        ["Search", "Read", "Glob", "Edit", "Write", "Bash", "Done"],
        ["Search", "Glob", "Edit", "Write", "Bash", "Done"],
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
    failing test, asks the model of double's lines alone, and what passes
    waits on your y."""
    calc(repo)
    server.replies = [act("Read", path="src/calc.py"), DONE]
    server.reply = FIXED  # each of fix's runs
    got = code(repo, server, "make double double its argument", "y", hand=True)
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
    assert "make double double" not in asked[0][0]["content"]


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


def test_a_card_that_sets_a_bad_value_runs_nothing(repo, tmp_path, server):
    box, w, card = carded_repo(repo, tmp_path, server, "steps: lots")
    rat("model", "again", "--box", box, "--weights", w)
    got = code(repo, server, "wander", more=["--weights", w])
    assert got.returncode == 2 and "its steps, lots, isn't a whole number" in got.stderr
    assert server.sent == []
    got = code(repo, server, "wander", more=["--weights", tmp_path / "other.gguf"])
    assert got.returncode == 2 and "other.gguf has no card" in got.stderr


def test_with_no_card_tests_may_take_half_this_machines_memory(repo, server):
    server.replies = [DONE]
    got = code(repo, server, "wander")
    half = runtime.memory() // 2 / 1024**3
    assert (
        f"  card   steps 25, stuck after 4, flips 2, mend lines 3, fix runs 3, test memory {half:.1f} GiB\n"
        in got.stdout
    )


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
