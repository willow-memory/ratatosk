"""seat.py: `rat code`, a model on this machine changing code in your
repository one action at a time, every change waiting on your yes.
Python 3.9+.

    python runtime.py code --box BOX --url URL --model NAME [--to REPO] [--steps N]
                           [--python PY] [--plan yes [--plan-url URL] [--plan-model NAME]]
                           [--mend no] [--hand no] [--weights FILE]

The box is one `start --mirror REPO` made: it reads a mirror of the
repository kept beside it, brought current at each task (each file rat
writes at once, and after a command, the whole of it), so the
repository, which rat writes, is never its pile. The repository is REPO
(`--to`), or the folder you are in. It reads tasks, one a line; an
empty line, or the end of input, ends it.

What the pile does, so the model doesn't have to:

- **The kernel looks first.** Before the model's first step, the task's
  words are bitten from the box (Willow's indexed-bite), and the places that
  hold them are its first thing read. `Search` is the same bite, any time.
- **A reply is one action, by grammar.** The model's reply is asked for in
  one JSON shape of seven (Search, Read, Glob, Edit, Write, Bash, Done), so
  the server's grammar holds a small model to a well-formed call.
- **Willow's hooks, around every call**, as Claude Code calls them (JSON on
  standard input; exit 2 blocks, with its reason, which the model is told):
  hook-guard (never the key, never a write into the box), hook-leaks (no
  key or password written or run), hook-read-first (no edit to a file not
  read as it now is), hook-errors (the third same failure is named, not
  retried), hook-impact (before an edit, every place that names the file);
  and after each edit, hook-checks: the file compiled and the tests that
  reach it run (under PY, rat's own Python by default), what failed handed
  back.
  A hook that fails any other way blocks the call, and so does one whose
  file isn't as pinned: rat's Willow pin, checked again before each hook,
  and the hook's own pin, by the person's seal (hook-pin; pin-hooks
  proposes them, unsealed ones run and are said once).
- **What the task keeps is refused.** A file the task says not to change
  ("Don't change test/test_x.py", "leave X alone") can't be edited or
  written in it: the model is told, and so are you.
- **Code mends before the model is told.** When an edit leaves tests
  failing, `fix`'s steps that need no model run first on the function the
  failure lands in: the book, code's own fix, the shapes, every one-token
  and one-statement change, each tested. One that passes waits on your `y`,
  and the model is told what code changed; only when none passes is the
  failure handed back. Only after an edit of three lines or fewer: a
  near miss is what one token mends, and a function written whole isn't
  (`--mend no`, never).
- **A stuck model hands the tests to `fix`.** When the model is stopped
  for a loop, runs out of steps, or says it's done with tests still
  failing, the failing tests go to `fix` as `rat fix` takes them: the
  function they land in, the model asked a short question of its lines
  (RUNS runs), every fix tested, trimmed, and shown for your `y`. The
  model's chat isn't sent: it is what went wrong (`--hand no`, or
  `--mend no`, never).
- **What the model is shown** goes through Willow's privacy first: personal
  numbers and keys in a file or a command's output are withheld.
- **A file read again unchanged** isn't shown again: the model is told it
  has those lines, and to edit or be done.
- **A loop is turned before it is ended.** A file asked for again
  unchanged, or the same reply twice running, and the next reply's grammar
  leaves that tool out, said. The same reply three times running, or the
  same action a fourth time in a task, or a reply that isn't an action
  twice running, ends the task, said (the card's
  `stuck after` moves the fourth: a model that rarely loops can be given
  longer, one that loops early handed on sooner). So does a file put back
  a second time as an earlier edit left it, failing (a model flipping a
  line between two tries); the first time is said.

**The model's card sets what is the model's.** With `--weights FILE`, the
card `model add` keeps for that file (held to its row on your record by
model-card, so it can't change unseen) may set, in its header, what a
bigger or smaller model wants: `steps` (25), `stuck after` (4: the same
action asked this many times ends the task, and the same reply this many
times running, three at most), `flips` (2: a file put back this many
times as an earlier edit left it, failing, ends the task), `mend lines`
(3: the edit the
mend takes on), `fix runs` (3: the model's runs when a stuck sitting hands
its tests to fix) and `test memory` (half this machine's, or what is free
beside the model less 2 GiB when that is less: what a run of the tests may
take, so a test a bad edit made eat memory fails, not the model server
beside it; `none` for no limit). `--steps` still wins.

With `--plan yes`, before any change the task's places are found by code,
as the Forge finds them (each function, class and constant its words name,
and the words that could name several), and a model writes the plan,
free-form, which waits on your `y` like a change; what you allowed is sent
with the task. It is the editing model unless `--plan-url` and
`--plan-model` name another: a coder writes code, not plans.

Edit, Write and Bash show you the change or the command and wait for your
`y`; anything else is no, and the model is told. Search, Read and Glob only
read, inside the repository. Every path is the repository's.
"""

from __future__ import annotations

import ast
import difflib
import hashlib
import json
import os
import re
import sys
import textwrap
import time
import urllib.error
import urllib.request
import uuid
import warnings
from pathlib import Path

import tools

# A repository's own "\S" in a plain string is its business: parsing it is
# no cause to print a warning, here or in fix (2026-12-25: 1,914 of a
# sitting's 2,081 lines; 2026-12-27: fourteen at each edit of sympy's latex.py)
warnings.filterwarnings("ignore", category=SyntaxWarning)

TOOLS = ("Search", "Read", "Glob", "Ask", "Edit", "Write", "Bash", "Done")
#: what each action takes, beside its "why"
ARGS = {
    "Search": {"words": {"type": "string"}},
    "Ask": {"question": {"type": "string"}},
    "Read": {"path": {"type": "string"}, "from": {"type": "integer"}},
    "Glob": {"pattern": {"type": "string"}},
    "Edit": {"path": {"type": "string"}, "old": {"type": "string"}, "new": {"type": "string"}},
    "Write": {"path": {"type": "string"}, "content": {"type": "string"}},
    "Bash": {"command": {"type": "string"}},
    "Done": {"say": {"type": "string"}},
}  # fmt: skip
OPTIONAL = {"Read": {"from"}}
#: each hook run before a call, and its arguments beyond `run`
HOOKS = ("hook-guard", "hook-leaks", "hook-read-first", "hook-errors", "hook-impact")
ALL_HOOKS = (*HOOKS, "hook-checks")
HOOK_PIN = "adapters/stdlib/hook-pin/hook_pin.py"
#: how many earlier turns of the sitting each new one is told
THREAD = 6
#: each sitting's turns, a line a turn, only ever added to: kept beside the
#: box (BOX.rat), never in the repository; the next sitting is told the last
#: one, and the paths the model took are there to count
SITTINGS = "sittings.jsonl"
#: beside the box, a file a sitting: what the model was sent and what it
#: replied, word for word, the newest TOLD_KEPT of them
TOLD, TOLD_KEPT = "told", 20
#: how many of the last sitting's turns a new sitting is told
LAST = 3
#: the sitting's own commands, typed at `>`, no model asked
HELP = """  /model            the models running here, and the cards beside the box
  /model NAME       move to NAME, run as rat's own settings
  /model NAME FILE  move to NAME, run as FILE's card sets
  /status           where this is, what it runs, what it has
  /forget           this sitting goes on without the last one
  /exit             leave (so does an empty line, or Ctrl-C)"""
#: an edit of at most this many lines is mended by code when it fails
SMALL = 3
#: the times a model may put a file back as an edit left it failing; this many ends the task
FLIPS = 2
#: the model's runs at each task when a stuck sitting hands its tests to fix
RUNS = 3
#: what a model's card may set for the seat: (least, most) of each number
SETTINGS = {"steps": (1, 500), "stuck after": (2, 20), "mend lines": (0, 100),
            "fix runs": (1, 9), "flips": (1, 20),
            "context": (512, 10_000_000)}  # fmt: skip
NOT_THERE = "not in the header"  # weights-card's word for a value it lacks
SIZE = re.compile(r"(\d+(?:\.\d+)?)\s*(KiB|MiB|GiB|KB|MB|GB)", re.I)
UNIT = {"k": 1024, "m": 1024**2, "g": 1024**3}


def hook_file(name: str) -> str:
    return f"adapters/stdlib/{name}/{name.replace('-', '_')}.py"


def hook_command(root: Path, name: str) -> str:
    """What a hook's pin holds as its command: Python on its file. rat
    gives it the box, the repository and the call."""
    return f"python {root / hook_file(name)}"


#: the steps kept whole in what the model is sent; older ones, a line each
KEPT = 6
#: the most passages the first look hands the model
FIRST = 8
#: a file a failure's trail runs through, as pytest's short traceback names it
TRAIL = re.compile(r"^([\w./-]+\.py):\d+: in ", re.M)
#: a word of the task that may name a file
NAMED = re.compile(r"[\w./-]+\.\w+")
#: the most files the first look tests, and shows from a trail
SHOWN = 3
HOOK_CHECKS = "adapters/stdlib/hook-checks/hook_checks.py"
#: what hook-checks says of tests that didn't end in time
HUNG = "ran past"
#: the seconds an edit's tests are given, run together: hook-checks' own
TOGETHER = 120
#: when an edit's tests don't end in time, the seconds each test file is given
#: alone; without the edit, half, so one near the edge isn't the edit's doing
ALONE = 30
#: the longest reply asked for
MOST = 2048
#: the window, in tokens, the sizes here were set for; a model's own window
#: scales them (at a quarter of it to four times it)
BASE = 8192
WINDOW = "adapters/stdlib/model-window/model_window.py"


def sizes(window: int) -> dict:
    """What the model is sent and asked for, at WINDOW tokens: its reply,
    a read or a command's output (characters and lines), the steps kept
    whole, the first look's passages, and a fix's reply."""
    s = min(4.0, max(0.25, window / BASE))
    return {"reply": int(MOST * s), "read": int(tools.MOST * s),
            "lines": max(40, int(tools.LINES * s)), "kept": max(2, round(KEPT * s)),
            "first": max(2, round(FIRST * s)), "fix reply": max(256, int(1024 * s))}  # fmt: skip


#: how long a seat waits for a server that stopped answering (serve restarts
#: one the machine killed; the 7B takes about a minute to load)
BACK = 300


#: a word written as code: snake_case, a call, a dotted name, camelCase
CODE_WORD = re.compile(r"[A-Za-z_]\w*(?:\.\w+)*\(?")


def code_names(text: str) -> str:
    """The words of TEXT written as code, in order, once each, without a
    call's bracket: "add smallest(items) beside by_category" gives
    "smallest by_category"; "" when it has none."""
    out = []
    for w in CODE_WORD.findall(text):
        name = w.rstrip("(")
        if (
            "_" in name.strip("_")
            or w.endswith("(")
            or "." in name
            or re.search(r"[a-z][A-Z]", name)
        ) and name not in out:
            out.append(name)
    return " ".join(out)


def line_editing() -> None:
    """At a terminal, the task's line is edited as a shell's is: Delete and
    the arrows work, and a paste (GNU readline 8.1 on: bracketed paste) waits
    for Enter, its lines held whole, where plain input() took each newline of
    a paste as Enter and ran its first line before it could be cut
    (2026-12-19). No readline (Windows), nothing changes."""
    try:
        import readline
    except ImportError:
        return
    readline.parse_and_bind("set enable-bracketed-paste on")


def typed_ahead() -> None:
    """Drop what was typed at the terminal before a question was shown: an
    Enter pressed while the model thought, or one left by a pasted task, would
    otherwise answer it, and an empty answer is no. Off a terminal, or where
    there is no termios (Windows), nothing is dropped."""
    try:
        import termios
    except ImportError:
        return
    try:
        if sys.stdin.isatty():
            termios.tcflush(sys.stdin, termios.TCIFLUSH)
    except (termios.error, OSError, ValueError):
        pass


RULE = """You work with the person in a repository, one action at a time. Reply with one JSON action.
They may ask a question, talk something through, or give you a task to do. A question
is answered, not turned into a change: change code only when they ask for a change.

Search {words}: the places in the repository that hold these words, by file and line.
Read {path, from}: a file with its line numbers; from is the first line (1 if left out).
Glob {pattern}: the files whose names match, like src/**/*.py.
Ask {question}: the passages the person's box holds for a question, each cited [where].
Done {say}: your reply to the person. To a question, the answer, as long as it needs,
from what you read or were served; cite a passage as [where], only one you were served.
After a task, what you did in a sentence or two; or why it can't be done.

A question looks like: what does total do? why does this fail? where is the limit set?
Read what answers it, once, then reply: {"why": "answer", "tool": "Done", "say": "total adds
each item's amount and returns the sum [src/tally.py:1]."} Don't run tests or edit for a question.
Edit {path, old, new}: replace old with new. old must occur once, copied exactly from Read; an empty old adds new at the end.
Write {path, content}: a new file, whole.
Bash {command}: run one program with its arguments, in the repository. No shell: no pipes, no &&.

Read a file before you Edit it, and again after an edit before the next one.
After each edit the file is compiled and the tests that reach it are run for you;
what failed comes back. Don't run them yourself. When they pass and the task is done, Done.
A failing test says what is right: change the code it tests, never the test,
unless the task asks for that.
Edit, Write and Bash wait for the person's yes; when they say no, don't ask again.
"why" says in a few words why this is the next step. Paths are relative to the repository."""


PLAN = """Before any change is made, write the plan for the task: a short numbered list,
each step the file and the function or name it changes, and what changes there, in a
sentence. Use the places found. Where a word reaches several places, say which one
you mean and why. Don't write code. Write the plan and nothing else."""

#: words that reach a place in the code only when the task says them with
#: more (the Forge's NOT_BY_NAME, for code): ordinary words of a task
ORDINARY = frozenset(
    """a all an and any as at be by call change check code do done each
file find fix for from get if in is it keep line list main make model name new not of on
one or read run say says set test tests the to use when with write""".split()
)


def rows_of(repo: Path) -> list[tuple[tuple[str, ...], str, str]]:
    """The repository's places as the Forge's rows: (spellings, where,
    reason) for each function, class and module-level CONSTANT of its own
    code, its tests aside; a snake_case name is said with spaces too."""
    out = []
    for p in sorted(repo.rglob("*.py")):
        rel = p.relative_to(repo)
        if SKIP & set(rel.parts) or is_test(rel):
            continue
        try:
            tree = ast.parse(p.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError, ValueError):
            continue
        for n in ast.walk(tree):
            names = []
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names = [n.name]
                why = (ast.get_docstring(n) or "").split("\n")[0][:80]
            elif isinstance(n, ast.Assign) and n in tree.body:
                names = [
                    t.id
                    for t in n.targets
                    if isinstance(t, ast.Name) and t.id.isupper()
                ]
                why = "a constant"
            for name in names:
                bare = name.strip("_").lower()
                said = tuple(dict.fromkeys([bare, bare.replace("_", " ")]))
                out.append((said, f"{rel.as_posix()}:{n.lineno} {name}", why))
    return out


def placed(task: str, rows) -> tuple[dict, dict]:
    """(steps, forks) as the Forge plans: a word of the task that reaches one
    place is a step, one that reaches several a fork; an ORDINARY word alone
    reaches none."""
    by: dict = {}
    for said, where, _ in rows:
        for w in said:
            if w in ORDINARY or len(w) < 3:
                continue
            if re.search(rf"(?<![\w-]){re.escape(w)}(?![\w-])", task, re.I):
                by.setdefault(w, [])
                if where not in by[w]:
                    by[w].append(where)
                break
    # a longer spelling that hits says it better than its parts
    for w in list(by):
        if any(w != o and w in o for o in by):
            del by[w]
    return ({w: v[0] for w, v in by.items() if len(v) == 1},
            {w: v for w, v in by.items() if len(v) > 1})  # fmt: skip


def shape(only: tuple = TOOLS) -> dict:
    """The one action a reply is, as JSON schema: anyOf the seven, or of
    those in `only`."""
    out = []
    for t in only:
        props = {
            "why": {"type": "string"},
            "tool": {"type": "string", "enum": [t]},
            **ARGS[t],
        }
        need = [k for k in props if k not in OPTIONAL.get(t, ())]
        out.append({"type": "object", "properties": props, "required": need,
                    "additionalProperties": False})  # fmt: skip
    return {"anyOf": out}


def formats(only: tuple = TOOLS) -> list[dict]:
    """response_format in the order tried (openai-compatible's): OpenAI's
    json_schema, then llama.cpp's own form."""
    return [
        {"type": "json_schema", "json_schema": {"name": "action", "strict": True, "schema": shape(only)}},
        {"type": "json_object", "schema": shape(only)},
    ]  # fmt: skip


#: seconds a reply may take
ANSWER = 900


def post(url: str, model: str, chat: list[dict], fmt: dict, most: int = MOST) -> str:
    body = {"model": model, "messages": chat, "temperature": 0, "seed": 0,
            "max_tokens": most, **({"response_format": fmt} if fmt else {})}  # fmt: skip
    return replied(url, body, ANSWER)


def replied(url: str, body: dict, limit: float) -> str:
    """What the model says to BODY, read as it is written, for LIMIT seconds
    in all; then TimeoutError, and the line is closed. A server asked for the
    whole reply at once doesn't notice that nobody waits any more: it writes
    on, and the next question waits behind it (2026-12-30: 34 minutes)."""
    import http.client
    import socket
    import time

    end = time.monotonic() + limit

    def opened(stream: bool):
        return urllib.request.urlopen(
            urllib.request.Request(
                url.rstrip("/") + "/chat/completions",
                data=json.dumps({**body, "stream": stream}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            ),
            timeout=max(1.0, end - time.monotonic()),
        )

    def whole(r) -> str:
        doc = json.loads(r.read().decode("utf-8"))
        return doc["choices"][0]["message"]["content"] or ""

    try:
        with opened(True) as r:
            if "event-stream" not in (r.headers.get("Content-Type") or ""):
                return whole(r)  # a server that doesn't stream
            said, begun = [], False
            sock = getattr(getattr(r.fp, "raw", None), "_sock", None)
            while True:
                left = end - time.monotonic()
                if left <= 0:
                    raise TimeoutError(f"no whole reply in {limit:.0f} seconds")
                if sock is not None:
                    sock.settimeout(left)
                line = r.readline()
                if not line:
                    break
                if not line.startswith(b"data:"):
                    continue  # a blank line, or a ping while the prompt is read
                data = line[5:].strip()
                if data == b"[DONE]":
                    return "".join(said)
                doc = json.loads(data.decode("utf-8"))
                if doc.get("error"):
                    raise OSError(f"the server broke off: {doc['error']}")
                begun = True
                for c in doc.get("choices") or []:
                    said.append((c.get("delta") or {}).get("content") or "")
                    if c.get("finish_reason"):
                        return "".join(said)
        if begun:
            raise ConnectionError("the server stopped in the middle of a reply")
        # it ended with nothing said: llama-cpp-python's way to refuse a prompt
        # too long for its window. Asked whole, it says why.
        with opened(False) as r:
            return whole(r)
    except socket.timeout as e:  # TimeoutError itself only from Python 3.10
        raise TimeoutError(str(e)) from e
    except http.client.HTTPException as e:  # the line cut inside a piece
        raise ConnectionError(f"the server stopped: {e!r}") from e


def came_back(url: str, wait: float, every: float = 2.0) -> bool:
    """Whether the server at URL lists its models again within WAIT seconds."""
    import time

    end = time.monotonic() + wait
    while True:
        try:
            with urllib.request.urlopen(url.rstrip("/") + "/models", timeout=5):
                return True
        except (OSError, ValueError):
            pass
        if time.monotonic() >= end:
            return False
        time.sleep(every)


def action_of(reply: str) -> dict | None:
    """The action a reply is, or None when it is none of the seven whole."""
    try:
        act = json.loads(reply)
    except ValueError:
        return None
    if not isinstance(act, dict) or act.get("tool") not in TOOLS:
        return None
    t = act["tool"]
    for k, kind in ARGS[t].items():
        want = int if kind["type"] == "integer" else str
        if k not in act:
            if k not in OPTIONAL.get(t, ()):
                return None
        elif not isinstance(act[k], want) or isinstance(act[k], bool):
            return None
    return act


def line_of(act: dict) -> str:
    """The action in a few words: what the person sees, and older steps are."""
    t = act["tool"]
    what = {"Search": "words", "Ask": "question", "Read": "path", "Glob": "pattern", "Edit": "path",
            "Write": "path", "Bash": "command", "Done": "say"}[t]  # fmt: skip
    return f"{t.lower():<7}{' '.join(str(act[what]).split())[:100]}"


class Seat:
    """One sitting: the repository, its box, the pinned Willow, the model,
    and where the person's answers come from (`answer`, input by default)."""

    told_at: Path | None = None  # the file of what the model was told, once asked

    def __init__(self, repo, box, root, url, model, steps=25, answer=input, say=print,
                 python="", plan=False, mends=True, hands=True, small=SMALL, runs=RUNS,
                 memory=None, window=None, stuck=4, flips=FLIPS):  # fmt: skip
        import runtime

        self.rt, self.repo, self.box, self.root = runtime, Path(repo).resolve(), Path(box).resolve(), root  # fmt: skip
        self.url, self.model, self.steps = url, model, steps
        self.answer, self.say = answer, say
        self.wrote: dict = {}
        self.ran = 0
        self.asked, self.note = False, ""
        self.served: set[str] = set()  # each passage served this sitting, by where
        self.steps_given = 0  # --steps, when given: it wins over any card
        self.thread: list[
            tuple[str, str]
        ] = []  # each earlier turn: the line, what came of it
        self.reply = ""  # this turn's reply in words
        self.session = uuid.uuid4().hex
        self.told_n, self.told_last = 0, []  # its asks, and the last one's messages
        self.python = python  # the Python the repository's tests run under
        # a plan written and allowed before any change: (url, model) of the
        # model that writes it, which may be another than the one that edits
        self.plan = (url, model) if plan is True else plan or None
        self.the_plan = ""
        self.privacy = runtime.load(root, runtime.PRIVACY, "willow_privacy")
        self.withheld: dict = {}
        self.fmt = 0  # which of formats() this server takes
        self.first, self.step, self.seen_reads = "", 0, {}
        self.failed = False  # whether the last checks after an edit failed
        self.slow: set[str] = (
            set()
        )  # test files that don't end in time, edit or no edit
        self.went: dict = {}  # each file as an edit left it failing, the step it did, a task
        self.flips = 0  # the edits that put a file back as one before left it failing
        self.keep: set = set()  # the files a task says not to change, refused
        self.kept_off = False  # the last action was such a refused edit
        self.tried_before: dict = {}  # fix's tries that failed, by what the repository was
        self.mend = False  # whether code mended what the last edit left failing
        self.mends = mends  # whether code tries to mend a small edit's failure
        self.hands = hands and mends  # whether a stuck model hands its tests to fix
        self.small, self.runs = small, runs  # the mend's edit, and fix's runs, at most
        self.memory = (
            memory  # what a run of the tests may take, in bytes; None: no limit
        )
        self.cap = tested(
            runtime.capped(memory)
        )  # subprocess.run's arguments for a test run
        self.measured = False  # whether the machine set that limit, not a card or you
        self.stuck = stuck  # the same action asked this many times ends the task
        self.flip_limit = flips  # a file put back failing this many times ends the task
        self.window = window or BASE  # the model's window, in tokens
        self.sizes = sizes(self.window)
        self.weight = runtime.load(root, WINDOW, "willow_model_window").weight
        self.reread = False  # the last Read was of lines the model already has
        self.stats: dict = {}  # each pinned file's (size, mtime, inode) and if it held
        self.pins: dict | None = None  # the hooks' pins you sealed, read once
        self.acts: list = []  # this turn's actions: [tool, the line said, what came back]
        # the last sitting in this box, as kept: its turns and when it ended
        self.last_turns, self.last_at = self.last_sitting()

    # ── where it is, what it is, what it has ─────────────────────────────

    def servers(self) -> list[tuple[str, str, list[str]]]:
        """(server, url, the models it offers) of each server running here."""
        got = self.rt.willow(self.rt.LOCAL_MODEL, "servers")
        out = []
        for m in map(self.rt.RUNNING.match, got.stdout.splitlines()):
            if m and m.group(3) not in ("not running", "offers no model"):
                out.append((m.group(1), m.group(2), m.group(3).split(", ")))
        return out

    def git_state(self) -> str:
        """The repository's branch and whether it is clean, read from git."""
        import subprocess

        def git(*a: str) -> str:
            got = subprocess.run(["git", "-C", str(self.repo), *a], capture_output=True,
                                 text=True, check=False)  # fmt: skip
            return got.stdout.strip() if got.returncode == 0 else ""

        branch = git("rev-parse", "--abbrev-ref", "HEAD")
        if not branch:
            return "not a git repository"
        changed = len(git("status", "--porcelain").splitlines())
        return f"{branch} · " + (f"{changed} changed" if changed else "clean")

    def about(self) -> list[tuple[str, str]]:
        """The rows a sitting opens with, all read by code: the repository
        and its git, the model and its server, the card and what it sets,
        the tools, and the hooks you sealed. A coding CLI says where it is
        and what it has before the first task; so does this."""
        py = [p for p in self.repo.rglob("*.py")
              if not SKIP & set(p.relative_to(self.repo).parts)]  # fmt: skip
        tests = test_files(self.repo)
        return [
            ("where", f"{self.repo} · {self.git_state()}"),
            ("files", f"{len(py)} Python file{'' if len(py) == 1 else 's'} · "
                      f"{len(tests)} test file{'' if len(tests) == 1 else 's'}"),
            ("model", f"{self.model} at {self.url}"),
            ("card", self.card_row()),
            ("runs", self.runs_row()),
            ("window", f"{self.window:,} tokens ({getattr(self, 'where', 'as set')})"),
            ("has", "Read Search Glob Ask Edit Write Bash · mend · fix · undo · memory of the sitting"),
            ("hooks", self.hooks_row()),
            ("last", self.last_row()),
        ]  # fmt: skip

    def last_row(self) -> str:
        if not self.last_turns:
            return "no sitting kept in this box yet"
        n = len(self.last_turns)
        changed = sorted({f for t in self.last_turns for f in t.get("changed", [])})
        tail = f" · changed {', '.join(changed)}" if changed else ""
        return (f"{n} turn{'' if n == 1 else 's'}, ended {self.last_at}{tail}"
                f" · told the model (/forget drops it)")  # fmt: skip

    # ── the sittings, kept beside the box ────────────────────────────────

    def sittings_path(self) -> Path:
        return self.rt.beside_path(self.box) / SITTINGS

    def last_sitting(self) -> tuple[list[dict], str]:
        """The last sitting's turns, read from the record, and when it ended;
        a line that isn't whole JSON (a sitting cut off mid-write) is passed."""
        try:
            text = self.sittings_path().read_text(encoding="utf-8")
        except OSError:
            return [], ""
        # only the turns that stood are carried: a struck reply, a stop, or a
        # reply that only says it doesn't know, told to the next sitting as
        # what was said, is copied by the model as if it were so (2026-12-20)
        turns: list[dict] = []
        for raw in text.splitlines():
            try:
                t = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(t, dict) or "sitting" not in t or not stood(t):
                continue
            if turns and turns[-1]["sitting"] != t["sitting"]:
                turns = []
            turns.append(t)
        return turns, (turns[-1].get("at", "") if turns else "")

    def from_record(self, line: str) -> str | None:
        """A question about an earlier sitting, or earlier in this one, is
        answered by code from the record, no model asked; None for any other
        line. The record has the answer; a model told it may still say it
        has none (2026-12-20: the 7B, three times)."""
        if not ABOUT_BEFORE.search(line):
            return None
        if self.thread and not LAST_TIME.search(line):
            turns = [(said, came) for said, came in self.thread]
            head = "Earlier in this sitting:"
        elif self.last_turns:
            turns = [(t.get("said", ""), came_of_kept(t)) for t in self.last_turns]
            who = self.last_turns[-1].get("model", "")
            head = f"Last time ({self.last_at}, {who}):"
        else:
            return "No earlier sitting is kept in this box; this one has just begun."
        return "\n".join([head] + [f"- you said: {said}\n  {tools.clip(came, 200)}"
                                   for said, came in turns])  # fmt: skip

    def kept_turn(self, line: str, code: int, by: str = "model") -> None:
        """This turn, added to the record beside the box: what was said, each
        action the model took and what came back, the reply, what changed,
        and whether code or the model answered it."""
        changed = sorted(rel for rel, was in self.wrote.items() if self.now_text(rel) != was)  # fmt: skip
        turn = {"sitting": self.session, "at": time.strftime("%Y-%m-%d %H:%M"),
                "model": self.model, "said": line, "acts": self.acts,
                "reply": self.reply[:2000], "changed": changed, "code": code, "by": by}  # fmt: skip
        turn["stood"] = stood(turn)
        try:
            with self.rt.box_lock(self.box):
                p = self.rt.beside(self.box) / SITTINGS
                with p.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(turn, ensure_ascii=False) + "\n")
        except OSError as e:  # the turn stands; only its record is lost
            self.say(f"  not    kept: {SITTINGS} ({e.__class__.__name__})")

    def told(self, model: str, chat: list[dict], reply: str) -> None:
        """One ask of a model, added to this sitting's file of them: what it
        was sent (after privacy, as it was sent), then its reply. The
        messages the last ask began with too are counted, not repeated."""
        if not reply.startswith("(no reply"):
            self.lowered()
        same = 0
        for a, b in zip(self.told_last, chat):
            if a != b:
                break
            same += 1
        self.told_n += 1
        out = [f"═══ {self.told_n} · {time.strftime('%H:%M:%S')} · {model} ═══"]
        if same:
            out.append(f"── the first {same} of its {len(chat)} messages: as in {self.told_n - 1}")  # fmt: skip
        out += [f"── told ({m['role']})\n{m['content']}" for m in chat[same:]]
        out.append(f"── replied\n{reply}")
        try:
            if self.told_at is None:
                d = self.rt.beside(self.box) / TOLD
                d.mkdir(exist_ok=True)
                self.told_at = d / f"{time.strftime('%Y-%m-%d-%H%M%S')}-{self.session[:6]}.txt"  # fmt: skip
                for old in sorted(d.glob("????-??-??-??????-??????.txt"))[: -TOLD_KEPT + 1]:  # fmt: skip
                    old.unlink(missing_ok=True)
            with self.told_at.open("a", encoding="utf-8", errors="replace") as f:
                f.write("\n".join(out) + "\n\n")
            self.told_last = [dict(m) for m in chat]
        except OSError as e:  # the ask stands; only its record is lost
            self.say(f"  not    kept: what the model was told ({e.__class__.__name__})")

    def lowered(self) -> None:
        """Once, at the model's first reply: the tests' limit measured again,
        and only ever lowered. A server that loads its model when it is asked
        (Ollama) held nothing yet when the sitting began."""
        if not self.measured:
            return
        self.measured = False
        now = self.rt.tests_memory()
        if now is None or self.memory is None or now >= self.memory:
            return
        less = self.memory - now > 2**29  # half a GiB: worth a line
        self.memory, self.cap = now, tested(self.rt.capped(now))
        if less:
            self.say(f"  memory a test run may take {self.memory_said()} now the model is loaded")  # fmt: skip

    def told_where(self) -> None:
        """Where the record of this sitting's asks is, when there were any."""
        if self.told_at is not None and self.told_at.is_file():
            self.say(f"what the model was told, and replied: {self.told_at}")

    def card_row(self) -> str:
        whose = getattr(self, "whose", "").strip(" ()").replace("'s card", "")
        if whose:
            return whose
        return (
            "none for this model: model add --ollama TAG (or --weights FILE) makes one"
        )

    def memory_said(self) -> str:
        gib = round((self.memory or 0) / 2**30, 1)
        return f"{gib} GiB" if gib else "no limit"

    def hooks_row(self) -> str:
        """How many of the hooks you sealed: the hooks line said here, once."""
        said, self.say = self.say, (lambda *_: None)
        try:
            pins = self.sealed_pins()
        except (OSError, ValueError, KeyError, AttributeError):
            pins = {}
        finally:
            self.say = said
        n = sum(
            1 for h in ALL_HOOKS if str((self.root / hook_file(h)).resolve()) in pins
        )
        tail = "" if n == len(ALL_HOOKS) else " (pin-hooks proposes them for your seal)"
        return f"{len(ALL_HOOKS)} run · {n} sealed by you{tail}"

    def runs_row(self) -> str:
        return (f"steps {self.steps} · stuck after {self.stuck} · flips {self.flip_limit} · "
                f"mend lines {self.small} · fix runs {self.runs} · tests {self.memory_said()}")  # fmt: skip

    def command(self, line: str) -> None:
        """A line starting with /: the sitting's own commands, no model asked."""
        words = line.split()
        name, args = words[0].lower(), words[1:]
        if name in ("/help", "/?"):
            self.say(HELP)
        elif name == "/status":
            self.welcome()
        elif name == "/model":
            self.switch(args)
        elif name == "/forget":
            self.say("  forgot the last sitting: this one goes on without it"
                     if self.last_turns else "  no last sitting to forget")  # fmt: skip
            self.last_turns = []
        else:
            self.say(f"  not    {name} isn't a command here: /help lists them")

    def picking(self) -> bool:
        """A list is chosen from with the arrow keys only by a person at a
        terminal, in the CLI view; piped, or plain, it is printed."""
        return (
            hasattr(self.say, "pick")
            and self.answer is input
            and sys.stdin.isatty()
            and sys.stdout.isatty()
        )

    def switch(self, args: list[str], at: str = "") -> None:
        """/model: list what runs here and the cards beside the box, or move
        the sitting to another model, as its card sets or as rat's own."""
        running = self.servers()
        if not args:
            try:
                tags = self.rt.ollama_tags(self.root)
            except (OSError, ValueError, KeyError, AttributeError):
                tags = {}
            carded_tags = {t for t, w in tags.items() if self.rt.card_of(self.box, w).is_file()}  # fmt: skip
            choices = [
                (m, server, url) for server, url, offers in running for m in offers
            ]
            if choices and self.picking():  # at a terminal: ↑ ↓ and Enter
                width = max(len(m) for m, _, _ in choices)
                rows = [f"{m:<{width}}  {server} · {'card' if m in carded_tags else 'no card'}"
                        + ("  ← now" if (m, url) == (self.model, self.url) else "")
                        for m, server, url in choices]  # fmt: skip
                now = next((i for i, (m, _, u) in enumerate(choices) if (m, u) == (self.model, self.url)), 0)  # fmt: skip
                got = self.say.pick("Switch model", rows, now)
                if got is None:
                    self.say(f"  model  kept {self.model}")
                elif choices[got][0] == self.model and choices[got][2] == self.url:
                    self.say(f"  model  kept {self.model}: it is the one running")
                else:
                    self.switch([choices[got][0]], at=choices[got][2])
                return
            for server, url, offers in running:
                for m in offers:
                    has = "card" if m in carded_tags else "no card"
                    here = "  ← now" if (m, url) == (self.model, self.url) else ""
                    self.say(f"  model  {m} on {server} · {has}{here}")
            if not running:
                self.say("  model  no server is running here")
            ollama_files = {f"{w.name}.md" for w in tags.values()}
            for c in sorted(self.rt.models_of(self.box).glob("*.md")):
                if c.name not in ollama_files:  # a weights file's own card
                    self.say(f"  card   {c.name[:-3]} (/model NAME {c.name[:-3]})")
            if not carded_tags:
                self.say("  card   none for these yet: model add --box BOX --ollama all makes them")  # fmt: skip
            return
        want = args[0]
        on = [(s, u) for s, u, offers in running if want in offers]
        if not on:
            self.say(f"  not    {want} isn't offered by a server running here: /model lists them")  # fmt: skip
            return
        if len(args) > 1:
            card, why = carded(self.box, args[1], self.root)
            named = Path(args[1]).name
        else:  # an Ollama tag's own card, when it has one
            card, why, named = card_for(self.box, want, self.root)
        if why:
            self.say(f"  not    {why}")
            return
        server, url = next(
            ((s, u) for s, u in on if u == at), on[0]
        )  # the row picked, if one was
        self.model, self.url, self.fmt = want, url, 0
        self.set_by(card, named)
        self.say(f"  model  now {want} on {server} at {url}, "
                 + (f"run as {named}'s card sets" if card else f"{named}'s card sets nothing yet, so rat's own settings run" if named else "run as rat's own settings"))  # fmt: skip

    def set_by(self, card: dict, name: str) -> None:
        """The seat's settings as CARD sets them, rat's own where it doesn't."""
        self.steps = self.steps_given or card.get("steps", 25)  # --steps still wins
        self.stuck = card.get("stuck after", 4)
        self.flip_limit = card.get("flips", FLIPS)
        self.small = card.get("mend lines", SMALL)
        self.runs = card.get("fix runs", RUNS)
        self.memory = card.get("test memory", self.rt.tests_memory())
        self.measured = "test memory" not in card
        self.cap = tested(self.rt.capped(self.memory))
        window, self.where = window_of(self.root, self.url, self.model, card)
        if window is None:
            self.where = f"{self.where}; {BASE} taken"
        self.window = window or BASE
        self.sizes = sizes(self.window)
        self.whose = f" ({name}'s card)" if name else ""

    def welcome(self) -> None:
        rows = self.about()
        draw = getattr(self.say, "welcome", None)
        if draw is not None:
            draw(rows)
        else:
            for label, text in rows:
                self.say(f"  {label:<7}{text}")

    # ── what the model is shown ──────────────────────────────────────────

    def shown(self, text: str) -> str:
        return self.privacy.scrub(text, self.withheld)

    def places(self, words: str) -> str:
        doc = self.rt.read(self.box, words)
        if doc["state"] == "refused":
            return tools.problem(
                "The search was refused: " + (doc["why"] or doc["said"]).strip()
            )
        served = [s for s in doc.get("served", []) if not s.get("echo")]
        names = code_names(words)
        if not served and names and names != words:
            # the kernel serves a passage holding HOLD of the words: a task in
            # prose ("add a test for by_category with an empty list") holds
            # few the code does, so its code's own names are asked alone
            return self.places(names)
        if not served:
            return (
                "Nothing in the repository holds those words. Try other words, or Glob."
            )
        shown = served[: self.sizes["first"]]
        self.served.update(
            s["where"] for s in shown if s.get("where")
        )  # cited, it holds
        return "\n\n".join(f"{s['where']}\n{tools.clip(s['text'], 600)}" for s in shown)

    def look(self, task: str) -> str:
        """What the model reads before its first step, all found by code:
        where the kernel finds the task's words; what the tests say now of
        each file the task names; and each file of code their failure runs
        through, as it is now, which counts as read."""
        first = self.shown(self.places(task))
        n = 0 if first.startswith("Nothing") else len(first.split("\n\n"))
        self.say(
            f"  {'look':<7}{n or 'no'} place{'' if n == 1 else 's'} hold its words"
        )
        parts = [f"Where the repository holds its words:\n\n{first}"]
        self.failing_named: list[str] = []
        named = []
        for w in NAMED.findall(task):
            p = tools.inside(self.repo, w.strip(".,:;'\""))
            if p is not None and p.is_file() and p not in named:
                named.append(p)
        trail: list[str] = []
        py = ["--python", self.python] if self.python else []
        for p in named[:SHOWN]:
            rel = p.relative_to(self.repo).as_posix()
            got = self.rt.willow(
                HOOK_CHECKS,
                "check",
                "--repo",
                self.repo,
                *py,
                rel,
                root=self.root,
                **self.cap,
            )
            words = got.stdout.strip()
            if got.returncode != 0:
                words = unmarked(words)[1]
            if HUNG in words and not is_test(p.relative_to(self.repo)):
                # before any edit: no failure, and nothing said of the code
                words = re.sub(r", and failed:\nthe tests ran past (\d+) seconds.*",
                               r"; they didn't end in \1 seconds, so they say nothing.", words)  # fmt: skip
            said = self.shown(words)
            if not said:
                continue
            self.say(f"  tests  {said.splitlines()[0][:140]}")
            parts.append(f"What the tests say of {rel} now:\n{said}")
            trail += TRAIL.findall(said)
            if is_test(p.relative_to(self.repo)) and "failed" in said.splitlines()[0]:
                self.failing_named.append(rel)
        shown = []
        for rel in dict.fromkeys(trail):
            p = tools.inside(self.repo, rel)
            if (
                p is None
                or not p.is_file()
                or is_test(p.relative_to(self.repo))
                or p in named
                or len(shown) == SHOWN
            ):
                continue
            blocked, _ = self.before("Read", {"file_path": str(p)})
            if blocked:
                continue
            self.seen_reads[(str(p), 1)] = (p.read_bytes(), 0)
            shown.append(rel)
            self.say(f"  {'shown':<7}{rel}, which the failure runs through")
            parts.append(f"{rel}, which the failure runs through, as it is now:\n"
                         + self.shown(tools.read(self.repo, rel)))  # fmt: skip
        self.through = shown  # named again when a kept file's edit is refused
        # what the trail's files import: a wrong value from below leaves no
        # trail, but its own tests may already say so
        done = set(named) | {tools.inside(self.repo, r) for r in shown}
        for rel in shown:
            for m in imported(self.repo, self.repo / rel):
                if m in done or len(done) > 3 * SHOWN:
                    continue
                done.add(m)
                mrel = m.relative_to(self.repo).as_posix()
                got = self.rt.willow(
                    HOOK_CHECKS,
                    "check",
                    "--repo",
                    self.repo,
                    *py,
                    mrel,
                    root=self.root,
                    **self.cap,
                )
                ok, words = (
                    (True, "") if got.returncode != 42 else unmarked(got.stdout.strip())
                )
                said = self.shown(words)
                if not ok and said and HUNG not in words:
                    self.say(f"  tests  {said.splitlines()[0][:140]}")
                    parts.append(
                        f"What the tests say of {mrel}, which {rel} imports:\n{said}"
                    )
        return "\n\n".join(parts)

    # ── the hooks ────────────────────────────────────────────────────────

    def drifted(self) -> list[str]:
        """Each way the pinned Willow differs from its pin now: checked
        before every hook, since a file can change while rat sits (rat
        working on Willow itself). A file is hashed again only when its size
        or time changed; a new .py beside a hook would be imported."""
        import willow_pin

        want = willow_pin.load()["files"]
        out = []
        for rel, h in sorted(want.items()):
            p = self.root / rel
            try:
                st = p.stat()
            except OSError:
                out.append(f"missing: {rel}")
                continue
            key = (st.st_size, st.st_mtime_ns, st.st_ino)
            if self.stats.get(rel, (None,))[0] != key:
                self.stats[rel] = (key, willow_pin.sha(p) == h)
            if not self.stats[rel][1]:
                out.append(f"differs: {rel}")
        out += [f"not pinned: {rel}" for rel in willow_pin.files(self.root)
                if rel not in want and rel.endswith(".py")]  # fmt: skip
        return out

    def sealed_pins(self) -> dict:
        """The hooks' pins you sealed (hook-pin's), read once a sitting; and
        said once, the hooks you haven't sealed."""
        if self.pins is not None:
            return self.pins
        import runtime

        hp = self.rt.load(self.root, HOOK_PIN, "willow_hook_pin")
        rows, breaks = hp.kernel.read(self.box / "record.jsonl")
        self.pins, waiting = hp.pins(self.box, rows) if not breaks else ({}, set())
        loose = [h for h in ALL_HOOKS
                 if str((self.root / hook_file(h)).resolve()) not in self.pins]  # fmt: skip
        if loose:
            n, sealed = len(ALL_HOOKS), len(ALL_HOOKS) - len(loose)
            self.say(f"  hooks  {n} checks watch what the model does, and all are on"
                     + (f" ({sealed} sealed by you)" if sealed else "")
                     + f". To seal them yourself, if you like: `{runtime.ME} "
                     f"pin-hooks --box {self.box}`")  # fmt: skip
        return self.pins

    def unpinned(self, name: str) -> str | None:
        """Why hook NAME doesn't run as it is: rat's Willow changed under it,
        or it changed since you sealed it."""
        off = self.drifted()
        if off:
            return (f"rat's Willow isn't the one pinned ({'; '.join(off[:3])}), so none "
                    "of its hooks runs")  # fmt: skip
        f = (self.root / hook_file(name)).resolve()
        pin = self.sealed_pins().get(str(f))
        if pin and pin["sha256"] != self.rt.load(
            self.root, HOOK_PIN, "willow_hook_pin"
        ).sha(f):
            return (f"{name} changed since you sealed it at row {pin['n']}; "
                    "pin-hooks proposes it again for your seal")  # fmt: skip
        return None

    def hook(self, name: str, event: str, call: dict) -> tuple[int, str, str]:
        why = self.unpinned(name)
        if why:
            return 2, "", why
        checks = [
            "--repo",
            self.repo,
            *(["--python", self.python] if self.python else []),
            "--timeout",
            str(TOGETHER),
        ]
        args = {"hook-guard": ["--box", self.box, "--also", self.rt.beside_path(self.box)],
                "hook-leaks": [], "hook-checks": checks}.get(name, ["--box", self.box])  # fmt: skip
        script = f"adapters/stdlib/{name}/{name.replace('-', '_')}.py"
        doc = {
            "session_id": self.session,
            "hook_event_name": event,
            "cwd": str(self.repo),
            **call,
        }
        cap = self.cap if name == "hook-checks" else {}  # the one hook that runs tests
        got = self.rt.willow(
            script, "run", *args, root=self.root, input=json.dumps(doc), **cap
        )
        return got.returncode, got.stdout, got.stderr

    def before(self, name: str, given: dict) -> tuple[str | None, list[str]]:
        """(why it is blocked, or None; what the hooks say beside it). A block
        is said to the person too."""
        blocked, notes = self.held(name, given)
        if blocked:
            self.say(f"  blocked {blocked.splitlines()[0][:140]}")
        return blocked, notes

    def held(self, name: str, given: dict) -> tuple[str | None, list[str]]:
        notes = []
        for h in HOOKS:
            code, out, err = self.hook(
                h, "PreToolUse", {"tool_name": name, "tool_input": given}
            )
            if code == 2:
                return f"{h} blocked it: {err.strip() or 'no reason given'}", notes
            if code != 0:
                return f"{h} failed (exit {code}), so it wasn't run", notes
            try:
                said = json.loads(out) if out.strip() else {}
            except ValueError:
                said = {}
            o = said.get("hookSpecificOutput", {}) if isinstance(said, dict) else {}
            if isinstance(o, dict) and o.get("permissionDecision") == "deny":
                return (
                    f"{h} blocked it: {o.get('permissionDecisionReason', '')}".strip(),
                    notes,
                )
            if isinstance(o, dict) and isinstance(o.get("additionalContext"), str):
                notes.append(o["additionalContext"])
        return None, notes

    def alone(self, f: str, limit: int) -> tuple[bool, str]:
        """(whether the test file F passes, what it said), run by itself."""
        py = ["--python", self.python] if self.python else []
        got = self.rt.willow(HOOK_CHECKS, "check", "--repo", self.repo, *py, "--timeout",
                             str(limit), f, root=self.root, **self.cap)  # fmt: skip
        words = got.stdout.strip()
        return (True, words) if got.returncode == 0 else unmarked(words or got.stderr)

    def in_time(self, p: Path, words: str, was: str) -> tuple[bool, str]:
        """(whether an edit's tests pass, the words) when they ran out of time
        together: each test file alone, and one that doesn't end with the
        edit run on WAS, the file before it. One that didn't end then either
        says nothing of the edit (2026-12-30: 31 of 77 of sympy's own fixes
        ran out of time in tests that never end in it)."""
        import fix  # fix imports this module

        rel = p.relative_to(self.repo).as_posix()
        files = sorted(fix.ran_files(words))
        self.say(
            f"  checks the tests ran out of time; {len(files)} test files, one at a time"
        )
        ended, failed = [], []
        for f in files:
            if f in self.slow:
                continue
            ok, said = self.alone(f, ALONE)
            if HUNG in said:
                with fix.trial(self, p, was):
                    before = self.alone(f, ALONE // 2)[1]
                if HUNG in before:
                    self.slow.add(f)
                    continue
            ended.append(f)
            if not ok:
                failed.append(said.split("\n", 1)[-1])
        slow = [f for f in files if f in self.slow]
        left = (f" {len(slow)} more didn't end in time, without the edit either, so they "
                f"say nothing of it: {', '.join(slow)}." if slow else "")  # fmt: skip
        n = f"{len(ended)} test file{'' if len(ended) == 1 else 's'}"
        if failed:
            return False, (f"{rel} compiles; {n} reach it ({', '.join(ended)}), and failed:\n"
                           + "\n".join(failed) + ("\n" + left.strip() if left else ""))  # fmt: skip
        if ended:
            return (
                True,
                f"{rel} compiles; {n} reach it ({', '.join(ended)}): passes.{left}",
            )
        return True, f"{rel} compiles; no test says whether it is right.{left}"

    def checked(
        self, name: str, p: Path, quiet: bool = False, was: str | None = None
    ) -> str:
        """hook-checks after an edit: the file compiled and the tests that
        reach it run, what failed handed back; said to the person in a line,
        unless QUIET. WAS, the file before the edit, tells a test the edit
        made hang from one that never ends in time."""
        code, out, err = self.hook("hook-checks", "PostToolUse",
                                   {"tool_name": name, "tool_input": {"file_path": str(p)}})  # fmt: skip
        try:
            doc = json.loads(out) if out.strip() else {}
        except ValueError:
            doc = {}
        o = doc.get("hookSpecificOutput", {}) if isinstance(doc, dict) else {}
        words = o.get("additionalContext", "") if isinstance(o, dict) else ""
        self.failed = (
            code == 0 and isinstance(doc, dict) and doc.get("decision") == "block"
        )
        if self.failed:
            ok, words = unmarked(words)
            self.failed = not ok
            if ok:
                doc = {}
            elif HUNG in words and was is not None:
                ok, words = self.in_time(p, words, was)
                self.failed = not ok
                if ok:
                    doc = {}
        if code != 0:
            words = f"hook-checks couldn't check it: {err.strip()}"
        if words and not quiet:
            first = words.splitlines()[0]
            self.say(f"  checks {first}")
            why = why_failed(words) if self.failed else ""
            if why:  # "and failed:" alone told the person nothing (2026-12-19)
                self.say(f"  why    {tools.clip(why, 200)}")
        if (
            words
            and code == 0
            and doc.get("decision") != "block"
            and "no test says" not in words
        ):
            words += " Its checks pass: if that was the task, say Done."
        return words

    def mended(
        self, words: str, before: str = "", after: str = "", path: str = ""
    ) -> str:
        """When an edit leaves tests failing, fix's steps that need no model
        come first, on the function the failure lands in: the book, code's
        own fix, the shapes most people make, then every one-token and
        one-statement change, each tested. One that passes waits on your
        `y` like any change, and the model is told what code changed; only
        when none passes is the failure handed back as it was. Only after a
        small edit (self.small lines or fewer changed, BEFORE to AFTER): a near
        miss is what one token mends, and a function written whole isn't."""
        self.mend = False
        if (
            not (words and self.failed and self.mends)
            or lines_changed(before, after) > self.small
            # a test's edit: the code isn't the suspect
            or (path and is_test(Path(path)))
        ):
            return words
        import fix  # fix imports this module

        ts = fix.targets(self.repo, words)
        if not ts:
            return words
        t = ts[0]
        self.say(f"  mend   code's own fixes first, on {t.name} in {t.rel}")
        f = fix.Fix(self, 0, test_files(self.repo), False, [])
        if path == t.rel:  # the lines this edit wrote are tried first
            f.near = added_lines(before, after)
        before = t.p.read_text(encoding="utf-8")
        if not f.one(t):
            return words
        after = t.p.read_text(encoding="utf-8")
        self.rt.mirror_one(self.box, self.repo, t.p)
        self.seen_reads = {k: v for k, v in self.seen_reads.items() if k[0] != str(t.p)}
        again = self.checked("Edit", t.p, was=before)
        self.mend = True
        return (f"Your edit left tests failing, and code fixed {t.name} in {t.rel} "
                f"without you; the person allowed it:\n{diff(t.rel, before, after)}\n"
                + self.now(t.p, t.rel) + ("\n" + again if again else ""))  # fmt: skip

    def undone(
        self, name: str, p: Path, path: str, before: str, after: str, failed: str = ""
    ) -> str:
        """An edit you allowed left tests failing and no mend passed: when the
        tests passed on the file as it was (BEFORE), putting it back is asked
        of you, as its own question. A near miss is a mend's to keep, so this
        comes only after the mends; "" when it isn't asked or you said no.
        The model is told what FAILED with its edit, so it needn't make it
        again (2026-12-19: told only that it was put back, the 7B wrote the
        same test, `self` and all, three more times)."""
        p.write_text(before, encoding="utf-8")
        self.checked(name, p, quiet=True, was=after)
        passed_before = not self.failed
        p.write_text(after, encoding="utf-8")
        self.failed = True
        if not passed_before:  # they failed before it too: not this edit's doing
            return ""
        if not self.allowed(
            "  undo   the tests passed before this edit; put it back as it was?\n"
            + diff(path, after, before)
        ):
            return ""
        p.write_text(before, encoding="utf-8")
        self.rt.mirror_one(self.box, self.repo, p)
        self.failed = False
        self.say(f"  undone {path} is as it was, and its tests pass")
        return (f"Your edit left tests failing that passed before it, and the person "
                f"put {path} back as it was. The task isn't done: another way, or Done.\n"
                + (f"What failed with your edit:\n{failed}\n" if failed else "")
                + self.now(p, path))  # fmt: skip

    def back(self, p: Path, path: str) -> str:
        """A model that flips a line back and forth puts the file back as an
        edit before left it, with the same tests failing: the same action
        twice it isn't, as each flip is another. The first is said; the
        second ends the task (the card's `flips`, FLIPS), and fix takes the tests."""
        if not self.failed or not p.is_file():
            return ""
        key = (str(p), hashlib.sha256(p.read_bytes()).hexdigest())
        if key not in self.went:
            self.went[key] = self.step
            return ""
        self.flips += 1
        self.say(
            f"  back   {path} is as the edit at step {self.went[key] + 1} left it, failing"
        )
        return (f"{path} is now as your edit at step {self.went[key] + 1} left it, and tests "
                "failed then too: this undoes your last change. Don't go back to either; "
                "change something else, or Done.")  # fmt: skip

    def now(self, p: Path, path: str) -> str:
        """The file as an edit left it, which counts as read (the hooks see a
        Read), so the next edit needs no step to read it again."""
        blocked, _ = self.held("Read", {"file_path": str(p)})
        if blocked:
            return "Read it again before another edit."
        self.seen_reads[(str(p), 1)] = (p.read_bytes(), self.step)
        return "It is now:\n" + self.shown(tools.read(self.repo, path))

    def missed(self, p: Path, path: str, old: str) -> str:
        """An edit whose old isn't in the file: where that text is instead
        (a small model copies a test's line as the code's), and the file as
        it is, which counts as read, so the next step is an edit, not a Read;
        a short file, Write whole."""
        out = [f"old was not found in {path}."]
        where = holding(self.repo, old, p)
        if where:
            out.append(f"That text is in {', '.join(where)}, not {path}: old must "
                       f"be text of {path}, the file you are changing.")  # fmt: skip
        out.append(self.now(p, path))
        if len(p.read_text(encoding="utf-8").splitlines()) <= SHORT:
            out.append(f"{path} is short: Write it whole, which needs no old.")
        else:
            out.append("Copy old from those lines exactly, spaces too.")
        return "\n".join(out)

    # ── the person's yes ─────────────────────────────────────────────────

    def allowed(self, show: str) -> bool:
        self.asked, self.note = True, ""
        cli = getattr(self.say, "ask", None)  # view.Cli at a terminal
        if cli is None:
            self.say(show)
        if self.answer is input:
            typed_ahead()  # only what is typed after the question answers it
        if cli is not None:
            yes = cli(show, self.answer)
            self.note = self.say.note
            return yes
        try:
            return self.answer("  allow? [y/N] ").strip().lower() == "y"
        except EOFError:
            return False

    def no(self, what: str) -> str:
        """What the model is told when the person said no to WHAT, with
        their word for it when they gave one."""
        told = f"The person said no to this {what}."
        if self.note:
            return f"{told} They said: {self.note}"
        again = {"edit": "make it", "file": "write it", "command": "run it"}[what]
        return f"{told} Don't {again} again; Done, or another way."

    # ── one action ───────────────────────────────────────────────────────

    def asked_box(self, question: str) -> str:
        """The box's passages for QUESTION, by the kernel's bite through
        privacy (what `rat ask` prints), each kept as served this sitting so a
        reply may cite it and no other."""
        doc = self.rt.read(self.box, question)
        if doc.get("state") == "refused":
            return tools.problem(f"The box answered nothing: {' '.join(doc.get('why', '').split())[:200]}",
                                 "Read or Search the repository instead.")  # fmt: skip
        served = doc.get("served") or []
        if not served:
            return "The box holds no passage for that question."
        out = []
        for p in served:
            where = p.get("where") or p.get("id", "")[:12]
            self.served.add(where)
            lacks = p.get("lacks") or []
            note = f" (lacks: {', '.join(lacks)})" if lacks else ""
            out.append(f"[{where}]{note}\n{p.get('text', '')}")
        self.say(f"  served {len(served)} passage{'s' * (len(served) != 1)}: "
                 + ", ".join(p.get("where", "?") for p in served))  # fmt: skip
        return "\n\n".join(out)

    def replied(self, say: str) -> int:
        """A turn that changed nothing ends in the model's words, shown as
        they are, unless it cites a passage it wasn't served: then struck,
        and the passages it was served are what stand."""
        bad = self.struck(say)
        if bad:
            self.say(f"  struck it cites {', '.join(bad)}, which it wasn't served this sitting")  # fmt: skip
            self.reply = f"(struck: it cited {', '.join(bad)}, never served)"
            return 42
        self.spoke(say)
        return 0

    def spoke(self, say: str) -> None:
        """An answer, as the person is shown it: its first line, then the rest."""
        lines = say.strip().splitlines() or [""]
        self.say(f"  answer {lines[0]}")
        for more in lines[1:]:
            self.say(f"         {more}")

    def struck(self, say: str) -> list[str]:
        """Each [where] the reply cites that was never served this sitting:
        a cite of a passage it wasn't given, which strikes the reply."""
        cited = re.findall(r"\[([^\[\]\s]+?):(\d+)(?:-\d+)?\]", say)
        read = {Path(p).relative_to(self.repo).as_posix() for p, _ in self.seen_reads}
        looked = getattr(self, "first", "") or ""
        return [
            f"{path}:{line}"
            for path, line in cited
            if f"{path}:{line}" not in self.served  # served by Ask
            and path not in read  # a file it read, by its lines
            and f"{path}:{line}" not in looked  # a place the look served
        ]

    def act(self, a: dict) -> str:
        t, repo = a["tool"], self.repo
        if t == "Search":
            return self.places(a["words"])
        if t == "Ask":
            return self.asked_box(a["question"])
        if t == "Glob":
            blocked, _ = self.before(
                "Glob", {"pattern": a["pattern"], "path": str(repo)}
            )
            return blocked or tools.glob(repo, a["pattern"])
        p = (
            tools.inside(repo, a.get("path", ""))
            if t in ("Read", "Edit", "Write")
            else None
        )
        if t in ("Read", "Edit", "Write") and p is None:
            return tools.problem(f"{a['path']!r} is not a file of this repository.",
                                 "Give a path relative to the repository.")  # fmt: skip
        if t in ("Edit", "Write") and p.relative_to(repo).as_posix() in self.keep:
            rel = p.relative_to(repo).as_posix()
            self.say(f"  refused {rel}: the task says not to change it")
            self.kept_off = True
            through = getattr(self, "through", [])
            where = (f" (the failure runs through {', '.join(through)})"
                     if through else "")  # fmt: skip
            return (f"Refused: the task says not to change {rel}, so it wasn't changed. "
                    f"Change the code it tests{where}, or Done.")  # fmt: skip
        if t == "Read":
            start = a.get("from", 1)
            now = p.read_bytes() if p.is_file() else None
            last = self.seen_reads.get((str(p), start))
            if (
                now is not None
                and last
                and last[0] == now
                and self.step - last[1] < self.sizes["kept"]
            ):
                self.reread = True
                return (f"You read {a['path']} from line {start} a step or two ago, and it "
                        "hasn't changed: its lines are above. To a question, Done with the "
                        "answer from them; for a change they asked for, Edit it.")  # fmt: skip
            blocked, _ = self.before("Read", {"file_path": str(p)})
            if blocked:
                return blocked
            if now is not None:
                self.seen_reads[(str(p), start)] = (now, self.step)
            return tools.read(
                repo, a["path"], start, self.sizes["lines"], self.sizes["read"]
            )
        if t == "Edit":
            given = {
                "file_path": str(p),
                "old_string": a["old"],
                "new_string": a["new"],
            }
            after, why = tools.edited(repo, a["path"], a["old"], a["new"])
            if after is None and why.startswith("old was not found"):
                return self.missed(p, a["path"], a["old"])
            if after is None:
                return why
            broke = breaks(p, after)
            if broke:
                return broke
            blocked, notes = self.before("Edit", given)
            if blocked:
                return blocked
            before = p.read_text(encoding="utf-8")
            flag = "  (this changes a test)\n" if is_test(p.relative_to(repo)) else ""
            if not self.allowed(flag + diff(a["path"], before, after)):
                return self.no("edit")
            p.write_text(after, encoding="utf-8")
            self.wrote.setdefault(a["path"], before)
            self.rt.mirror_one(self.box, self.repo, p)
            said = self.mended(
                self.checked("Edit", p, was=before), before, after, a["path"]
            )
            if self.failed and not self.mend:
                put_back = self.undone("Edit", p, a["path"], before, after, said)
                if put_back:
                    return "\n".join([f"Edited {a['path']}.", *notes, put_back])
            # a mended file is shown as it is after the mend, not before it
            done = f"Edited {a['path']}." + (
                "" if self.mend else " " + self.now(p, a["path"])
            )
            return "\n".join(
                [done, *notes, *filter(None, [said, self.back(p, a["path"])])]
            )
        if t == "Write":
            blocked, notes = self.before(
                "Write", {"file_path": str(p), "content": a["content"]}
            )
            if blocked:
                return blocked
            existed = p.is_file()
            before = p.read_text(encoding="utf-8") if existed else ""
            flag = "  (this changes a test)\n" if is_test(p.relative_to(repo)) else ""
            if not self.allowed(flag + diff(a["path"], before, a["content"])):
                return self.no("file")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(a["content"], encoding="utf-8")
            self.wrote.setdefault(a["path"], before if existed else None)
            self.rt.mirror_one(self.box, self.repo, p)
            said = self.mended(
                self.checked("Write", p, was=before if existed else None),
                before,
                a["content"],
                a["path"],
            )
            if existed and self.failed and not self.mend:
                put_back = self.undone(
                    "Write", p, a["path"], before, a["content"], said
                )
                if put_back:
                    return "\n".join([f"Wrote {a['path']}.", *notes, put_back])
            # a mended file is shown as it is after the mend, not before it
            done = f"Wrote {a['path']}." + (
                "" if self.mend else " " + self.now(p, a["path"])
            )
            return "\n".join(
                [done, *notes, *filter(None, [said, self.back(p, a["path"])])]
            )
        if t == "Bash":
            argv, why = tools.argv_of(a["command"])
            if argv is None:
                return why
            blocked, _ = self.before("Bash", {"command": a["command"]})
            if blocked:
                return blocked
            if not self.allowed(f"  $ {a['command']}"):
                return self.no("command")
            code, out = tools.run(repo, argv, self.sizes["read"], self.cap)
            self.ran += 1
            self.rt.keep_mirror(self.box, self.repo)  # a command may change any file
            self.hook("hook-errors", "PostToolUse",
                      {"tool_name": "Bash", "tool_input": {"command": a["command"]}, "exit_code": code})  # fmt: skip
            return f"exit {code}\n{out}"
        return tools.problem(f"There is no {t}.")

    # ── a task ───────────────────────────────────────────────────────────

    def ask(self, chat: list[dict], only: tuple = TOOLS) -> str:
        last = None
        for i, fmt in enumerate(formats(only)[self.fmt :], self.fmt):
            try:
                try:
                    reply = post(self.url, self.model, chat, fmt, self.sizes["reply"])
                except urllib.error.HTTPError:
                    raise
                except (urllib.error.URLError, ConnectionError) as e:
                    # a server that was killed (serve starts it again) is waited for, once
                    self.say(f"  the server stopped answering ({e.__class__.__name__}); "
                             f"waiting up to {BACK} seconds for it to come back")  # fmt: skip
                    if not came_back(self.url, BACK):
                        raise
                    self.say(
                        "  the server answers again; the same question asked again"
                    )
                    reply = post(self.url, self.model, chat, fmt, self.sizes["reply"])
                self.fmt = i
                self.told(self.model, chat, reply)
                return reply
            except urllib.error.HTTPError as e:
                said = e.read().decode("utf-8", "replace")
                last = e
                if "response_format" not in said:
                    self.told(self.model, chat, f"(no reply: {e.code}) {said[:500]}")
                    raise
            except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
                self.told(self.model, chat, f"(no reply: {e.__class__.__name__})")
                raise
        raise last

    def planned(self, task: str) -> str:
        """The plan, before any change: the task's places found by code, as
        the Forge finds them, then the model's plan, free-form; "" when you
        said no to it."""
        steps, forks = placed(task, rows_of(self.repo))
        lines = [f"  {w}: {where}" for w, where in steps.items()]
        lines += [f"  {w}: one of {', '.join(ws)}" for w, ws in forks.items()]
        self.say(
            f"  places {len(steps)} the task names, {len(forks)} that could be several"
        )
        found = ("Places the task's words name in the code:\n" + "\n".join(lines)
                 if lines else "The task's words name no function or constant of the code.")  # fmt: skip
        chat = [
            {"role": "system", "content": PLAN},
            {"role": "user", "content": f"{task}\n\n{found}\n\n{self.first}"},
        ]
        reply = post(*self.plan, chat, None)
        self.told(self.plan[1], chat, reply)
        the_plan = self.shown(reply.strip())[:2000]
        if not the_plan:
            self.say("  the model wrote no plan; nothing was changed")
            return ""
        if not self.allowed("  plan\n" + textwrap.indent(the_plan, "    ")):
            self.say("  not planned; nothing was changed")
            return ""
        return the_plan

    def chat(self, task: str, steps: list[tuple[str, str, str]]) -> list[dict]:
        """What the model is sent: the rule, the task with where the kernel
        found its words (never as a step of the model's own, which a small
        model copies), then its steps, the older a line each: as many kept
        whole as the window holds, with room for the reply (model-window's
        weight, which counts high), never a step cut."""
        for k in range(self.sizes["kept"], 0, -1):
            out = self.chat_of(task, steps, k)
            if self.weight(out) + self.sizes["reply"] <= self.window:
                return out
        # one step kept is still too long: the first look gives way, its end
        # first, else the server refuses the chat whole (2026-12-21: 5 of 20
        # SWE-bench sittings never reached the model)
        first = self.first
        while len(self.first) > 200:
            over = self.weight(out) + self.sizes["reply"] - self.window
            if over <= 0:
                break
            cut = max(200, len(self.first) - max(400, 4 * over))
            self.first = self.first[:cut] + "\n[the rest of the first look is left out]"
            out = self.chat_of(task, steps, 1)
        self.first = first
        return out

    def came_of(self) -> str:
        """What a turn came to, as the next turns are told it: the reply in
        words, and each file it changed."""
        changed = ", ".join(sorted(self.wrote))
        said = " ".join(self.reply.split())[:600] or "(no reply: it stopped)"
        return said + (f" Changed: {changed}." if changed else "")

    def earlier(self) -> str:
        """The sitting so far, the last THREAD turns, as the model is told it."""
        out = ""
        before = [t for t in self.last_turns if not undone(t)]
        if before:
            last = "\n".join(f"- They said: {t.get('said', '')}\n  You: {came_of_kept(t)}"
                             for t in before[-LAST:])  # fmt: skip
            out += (f"You have spoken with them before, in this repository, last on "
                    f"{self.last_at}. That time ended with:\n{last}\n\n")  # fmt: skip
        if self.thread:
            turns = "\n".join(f"- They said: {line}\n  You: {came}" for line, came in self.thread[-THREAD:])  # fmt: skip
            out += f"Earlier in this sitting:\n{turns}\n\n"
        return f"{out}Now they say:\n" if out else ""

    def chat_of(
        self, task: str, steps: list[tuple[str, str, str]], k: int
    ) -> list[dict]:
        opening = f"{self.earlier()}{task}\n\n{self.first}"
        if self.the_plan:
            opening += f"\n\nThe plan, which the person allowed:\n{self.the_plan}"
        out = [
            {"role": "system", "content": RULE},
            {"role": "user", "content": opening},
        ]
        old, kept = steps[:-k] if len(steps) > k else [], steps[-k:]
        if old:
            out.append({"role": "user", "content": "Done before, a line a step:\n"
                        + "\n".join(f"{line} → {seen.splitlines()[0][:80] if seen else ''}"
                                    for _, line, seen in old)})  # fmt: skip
        for reply, _, seen in kept:
            out += [{"role": "assistant", "content": reply},
                    {"role": "user", "content": "Result:\n" + seen}]  # fmt: skip
        return out

    def task(self, task: str) -> int:
        self.said_task = task
        self.seen_reads: dict = {}
        self.went, self.flips = {}, 0
        self.wrote: dict = {}  # each file written this task: its text before (None: new)
        self.acts = []
        self.ran = 0  # commands run this task
        # an edit, a write or a command asked for this task, allowed or not:
        # its Done is a claim to hold to the result, never a reply alone
        self.tried = False
        self.keep = kept(task, self.repo)
        moved = self.rt.keep_mirror(self.box, self.repo)  # once a task, not a search
        if moved and any(moved):
            self.say(
                "  mirror {} new, {} changed, {} gone since the last task".format(
                    *moved
                )
            )
        self.first = self.look(task)
        self.the_plan = ""
        if self.plan:
            try:
                the_plan = self.planned(task)
            except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
                self.say(
                    f"  the planner didn't answer: {self.plan[0]} ({e.__class__.__name__})"
                )
                return 42
            if not the_plan:
                return 42
            self.the_plan = the_plan
        steps: list[tuple[str, str, str]] = []
        asked: dict = {}
        same, unsaid, only = 0, 0, TOOLS
        for self.step in range(self.steps):
            try:
                reply = self.ask(self.chat(task, steps), only)
            except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
                self.say(
                    f"  the model didn't answer: {self.url} ({e.__class__.__name__})"
                )
                return 42
            same = same + 1 if steps and steps[-1][0] == reply else 1
            if same >= min(3, self.stuck):
                return self.handed(
                    f"the model gave the same reply {times(same)} running"
                )
            act = action_of(reply)
            unsaid = unsaid + 1 if act is None else 0
            if unsaid >= min(2, self.stuck):  # told once, and still no action
                # (2026-12-25: a 7B gave three long replies that weren't actions
                # and spent the sitting's 40 minutes before fix had its turn)
                return self.handed(f"the model gave no action {times(unsaid)} running")
            if act is None:
                seen = tools.problem("That reply wasn't one action.",
                                     "Reply with one JSON action, as the rule says.")  # fmt: skip
                steps.append((reply, "(not an action)", seen))
                self.say("  (a reply that wasn't an action)")
                continue
            if act["tool"] == "Done":
                self.reply = str(act["say"])
                failing = getattr(self, "failing_named", [])
                if not self.tried and failing:
                    # the task named tests that fail now, and nothing changed:
                    # words about them are no fix (2026-12-23: 3 of 7 sittings
                    # ended so, at 0 steps, the model saying the tests fail)
                    if not any(r == "(changed nothing)" for _, r, _ in steps):
                        seen = tools.problem(
                            f"Nothing was changed, and {', '.join(failing)} fail now. "
                            "The task asks for a change to the code they test.",
                            "Read that code, then Edit it; Done once it is changed.")  # fmt: skip
                        steps.append((reply, "(changed nothing)", seen))
                        self.say("  (done, with nothing changed: sent back)")
                        continue
                    return self.handed("it said Done, and nothing was changed")
                if (not self.tried and PROMISE.search(self.reply)
                        and not any(r == "(only said it would)" for _, r, _ in steps)):  # fmt: skip
                    seen = tools.problem(
                        "Nothing was changed: that reply only says what you will do.",
                        "Do it now, with Edit or Write, and Done after; if no change was "
                        "asked for, Done with the answer.")  # fmt: skip
                    steps.append((reply, "(only said it would)", seen))
                    self.say("  (it only said what it will do: sent back)")
                    # told alone, the 7B said the same again (2026-12-29)
                    only = tuple(x for x in TOOLS if x != "Done")
                    continue
                if not self.tried:  # no change was so much as asked: a reply, no result
                    return self.replied(self.reply)
                self.say(f"  done   {act['say']}")
                self.say(f"  result {self.result()}")  # code's word, not the model's
                return self.handed("", quiet=True)
            key = json.dumps(
                {k: v for k, v in act.items() if k != "why"}, sort_keys=True
            )
            asked[key] = asked.get(key, 0) + 1
            if asked[key] >= self.stuck:  # the hooks have had their word on the third
                return self.handed(
                    f"the model asked for the same action {nth(asked[key])} time"
                )
            why = " ".join(str(act.get("why", "")).split())
            if why and why.lower() != "next":
                self.say(f"  thinks {why[:200]}")  # the model's own word for the step
            self.say(f"  {line_of(act)}")
            was = self.tried
            if act["tool"] in ("Edit", "Write", "Bash"):
                self.tried = True
            self.reread, self.asked, self.kept_off = False, False, False
            seen = self.shown(self.act(act))
            if self.kept_off:  # a refused edit to a kept file changed nothing
                self.tried = was
            first_line = seen.splitlines()[0] if seen else ""
            if (
                act["tool"] in ("Edit", "Write", "Bash")
                and not self.asked
                and " blocked it:" not in first_line  # a hook's block is said already
            ):
                # turned away before you were asked: say why, not to the model alone
                self.say(f"  not    {tools.clip(first_line, 160)}")
            steps.append((reply, line_of(act), seen))
            self.acts.append([act["tool"], line_of(act), tools.clip(first_line, 160)])
            if self.flips >= self.flip_limit:
                return self.handed(
                    "the model put a file back as an earlier edit left it, failing, "
                    + {1: "once"}.get(self.flip_limit, times(self.flip_limit))
                )
            # a loop starting: a file asked for again unchanged, or the same
            # reply twice running; the next reply can't be that tool
            only = TOOLS
            if self.reread or same == 2:
                only = tuple(x for x in TOOLS if x != act["tool"])
                self.say(f"  next   not {act['tool']} again: one of {', '.join(only)}")
        return self.handed(f"after {self.steps} steps")

    def now_text(self, rel: str) -> str | None:
        """REL's text as it is now; None when there is no such file."""
        p = self.repo / rel
        return p.read_text(encoding="utf-8") if p.is_file() else None

    def result(self) -> str:
        """What this task changed, as rat saw it: the model's Done is its
        own word, and can come after every edit was said no to."""
        ran = (
            f"{self.ran} command{'' if self.ran == 1 else 's'} run" if self.ran else ""
        )
        changed = [rel for rel, was in self.wrote.items() if self.now_text(rel) != was]
        if not changed:
            return "nothing in the repository changed" + (f"; {ran}" if ran else "")
        n = len(changed)
        return (f"{n} file{'' if n == 1 else 's'} changed: " + ", ".join(changed)
                + (f"; {ran}" if ran else ""))  # fmt: skip

    def handed(self, why: str, quiet: bool = False) -> int:
        """The model stopped (WHY), or said it was done (QUIET): the tests
        that still fail go to fix, as `rat fix` takes them, the model asked
        of the lines they land in, not of this chat. 0 when every test
        passes after, as before when none failed; 42 when some still do."""
        if why:
            self.say(
                f"  stopped {why}" if why.startswith("after") else f"  stopped: {why}"
            )
            self.say(f"  result {self.result()}")  # a stop says what changed too
        tests = self.tests_for()
        if not (self.hands and tests):
            self.say(f"  tests  not run at the end: --{'hand' if self.mends else 'mend'} no" if tests else
                     "  tests  none here, so only your own reading says it's right")  # fmt: skip
            return 0 if quiet else 42
        import fix  # fix imports this module

        f = fix.Fix(self, self.runs, tests, issue=getattr(self, "said_task", ""))
        n, words = f.failing()
        if unloaded(words):
            f, n, words = self.put_back(fix, tests, f, n, words)
        over = ", ".join(tests) if len(tests) <= 3 else f"{len(tests)} test files"
        if not n:
            self.say(f"  tests  all pass ({over})")
            return 0
        where = {s.split()[1].split("::")[0] for s in words.splitlines()
                 if s.startswith(("FAILED ", "ERROR ")) and len(s.split()) > 1}  # fmt: skip
        mine = {rel for rel in self.wrote if is_test(Path(rel)) and self.now_text(rel) != self.wrote[rel]}  # fmt: skip
        if where and where <= mine:
            # fix mends code; a test this task wrote is likelier wrong than the
            # code it tests (2026-12-19: fix spent 21 tries and 3 model runs on
            # by_category, which was right, for a test calling self.assertEqual)
            self.say(f"  left   {n} test{'' if n == 1 else 's'} still fail, in "
                     f"{', '.join(sorted(where))}, which this task changed; fix mends "
                     "code, not a test the task wrote, so it isn't handed")  # fmt: skip
            return 42
        self.say(f"  hand   {n} test{'' if n == 1 else 's'} still fail; fix takes them, "
                 "the model asked of the lines they land in")  # fmt: skip
        code = f.go()
        n = f.left
        self.say(f"  tests  {n} still fail{'s' if n == 1 else ''} ({over})" if n else
                 f"  tests  all pass ({over})")  # fmt: skip
        self.rt.keep_mirror(self.box, self.repo)
        self.seen_reads = {}
        return code

    def put_back(self, fix, tests, f, n: int, words: str):
        """(fix, how many fail, what failed) once the code this task changed
        is put back as it was, when that lets a test file it left unable to
        be loaded load again: fix follows what the tests ran, and a file
        lost at its import runs nothing (2026-12-27: a 7B's sympify returned
        a string, and every test of test_pretty.py was lost). As it is,
        when putting it back loads no more."""
        lost = unloaded(words)
        changed = {rel: was for rel, was in self.wrote.items()
                   if not is_test(Path(rel)) and self.now_text(rel) != was}  # fmt: skip
        if not changed:
            return f, n, words
        now = {rel: self.now_text(rel) for rel in changed}

        def put(texts: dict) -> None:
            for rel, text in texts.items():
                if text is None:
                    (self.repo / rel).unlink(missing_ok=True)
                else:
                    fix.written(self.repo / rel, text)

        put(changed)
        g = fix.Fix(self, self.runs, tests, issue=f.issue)
        m, said = g.failing()
        if not unloaded(said) < lost:  # no fewer lost, or others lost
            put(now)
            return f, n, words
        self.say(f"  back   {', '.join(sorted(changed))} as it was: with this task's "
                 f"change {', '.join(sorted(lost - unloaded(said)))} couldn't be loaded, "
                 "so no test in it ran")  # fmt: skip
        return g, m, said

    def tests_for(self) -> list[str]:
        """The tests fix takes: the test files the task names, when it
        names any; else every test file. Every file of a big repository's
        tests is hours (2026-12-21: sympy's ran each SWE-bench sitting to its
        40 minutes after the model said done)."""
        named = []
        for w in NAMED.findall(getattr(self, "said_task", "")):
            p = tools.inside(self.repo, w.strip(".,:;'\""))
            if p is not None and p.is_file() and is_test(p.relative_to(self.repo)):
                named.append(p.relative_to(self.repo).as_posix())
        return list(dict.fromkeys(named)) or test_files(self.repo)

    def sit(self) -> int:
        if hasattr(self.say, "welcome"):
            self.welcome()
        else:
            self.say(f"rat code in {self.repo}, {self.model} at {self.url}.\n"
                     "A task a line; an empty line ends it.")  # fmt: skip
        code = 0
        here = self.answer is input and sys.stdin.isatty()
        if here:
            line_editing()
        while True:
            if here:
                typed_ahead()  # what a paste left after its first line isn't a task
            try:
                line = self.answer("> ")
            except EOFError:
                break
            except KeyboardInterrupt:  # Ctrl-C at the prompt ends the sitting, said
                self.say("")
                break
            if not line.strip():
                break
            line = " ".join(line.split())  # a paste held whole is one task
            if line.lower() in ("/exit", "/quit"):
                break
            if line.startswith("/"):
                self.command(line)
                continue
            told = self.from_record(line)
            if told is not None:  # code's answer, from the record: no model asked
                self.say("  record the sittings kept beside the box, read by code")
                self.spoke(told)
                self.reply, self.wrote, self.acts = told, {}, []
                self.kept_turn(line, 0, by="code")
                continue
            try:
                self.reply = ""
                code = self.task(line.strip())
                self.thread.append((line, self.came_of()))
                self.kept_turn(line, code)
            except KeyboardInterrupt:
                # Ctrl-C in a task ends the sitting there: what it changed is
                # said, since a try of fix's may be in place when it came
                self.say("\n  stopped: Ctrl-C")
                self.say(f"  result {self.result()}")
                self.kept_turn(line, 130)
                self.told_where()
                return 130
        if self.withheld:
            self.say("withheld from the model by privacy: "
                     + ", ".join(f"{n} {k}" for k, n in sorted(self.withheld.items())))  # fmt: skip
        self.told_where()
        return code


IMPORT = re.compile(r"^\s*(?:from\s+([\w.]+)\s+import\b|import\s+([\w.]+))", re.M)
SKIP = {".git", ".venv", "venv", "node_modules", "__pycache__", "build", "dist"}
#: a file this short is better written whole than edited by a model that
#: can't copy its text
SHORT = 40


#: a question about what was said or done before: code answers it from the record
ABOUT_BEFORE = re.compile(
    r"\bwhat (?:did|have|were) (?:i|we|you)\b.*\b(?:last time|last session|last sitting"
    r"|before|previously|earlier|yesterday)\b"
    r"|\bwhat were we (?:doing|working on|talking about)\b"
    r"|\bwhere (?:did|were) we (?:leave off|left off)\b",
    re.I,
)
#: such a question asks of the last sitting, not of this one
LAST_TIME = re.compile(r"\blast (?:time|session|sitting)\b|\byesterday\b", re.I)
#: a reply that only says it doesn't know or has nothing: not carried
NO_ANSWER = re.compile(
    r"^\W*(?:i'?m sorry|sorry|i (?:do not|don't|can ?not|can't) (?:have|find|see|know|help))"
    r"|could you (?:please )?(?:rephrase|clarify|provide more)",
    re.I,
)


def stood(turn: dict) -> bool:
    """Whether a kept turn is carried to the next sitting: the model's reply,
    or a change, that ended well; not code's answers about the record itself,
    nor a struck reply, a stop, or a reply that only says it doesn't know."""
    if "stood" in turn:
        return bool(turn["stood"])
    reply = str(turn.get("reply", ""))
    return (turn.get("by", "model") == "model" and turn.get("code") == 0
            and bool(reply.strip()) and not NO_ANSWER.search(reply))  # fmt: skip


#: a reply that only says what it will do to the code
PROMISE = re.compile(
    r"\b(?:i will|i'll|i am going to|i'm going to|let me|let's)\s+(?:now\s+)?(?:proceed\b"
    r"|(?:add|change|update|edit|fix|create|write|implement|modify|remove|rename|refactor|replace)\b)",
    re.I,
)


def undone(turn: dict) -> bool:
    """Whether a kept turn asked for a change and made none (you said no to
    it, or it was turned away), or only said it would: the person is told of
    it when they ask, the next model isn't (2026-12-29: told "the smallest
    function was not added as requested", a 7B given the task again gave the
    change up at its first reply)."""
    asked = any(a and a[0] in ("Edit", "Write") for a in turn.get("acts", []))
    said = PROMISE.search(str(turn.get("reply", "")))
    return not turn.get("changed") and (asked or bool(said))


def came_of_kept(turn: dict) -> str:
    """A kept turn as a new sitting is told it: as came_of says this one's."""
    said = " ".join(str(turn.get("reply", "")).split())[:600]
    said = said or "(no reply: it stopped)"
    changed = ", ".join(turn.get("changed", []))
    return said + (f" Changed: {changed}." if changed else "")


def holding(repo: Path, text: str, but: Path, most: int = 3) -> list[str]:
    """The repository's files, other than `but`, that hold `text`: at most
    `most`, of the first 2,000 files under a megabyte."""
    out, seen = [], 0
    for q in sorted(repo.rglob("*")):
        if seen >= 2000 or len(out) >= most:
            break
        rel = q.relative_to(repo)
        if (
            q == but
            or not q.is_file()
            or set(rel.parts) & SKIP
            or rel.parts[0].startswith(".")
        ):
            continue
        seen += 1
        try:
            if q.stat().st_size < 1_000_000 and text in q.read_text(encoding="utf-8"):
                out.append(str(rel))
        except (OSError, UnicodeDecodeError):
            continue
    return out


def imported(repo: Path, p: Path) -> list[Path]:
    """The repository's own files that P's import lines name, by module name."""
    try:
        text = p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return []
    names = [
        (a or b).split(".")[-1]
        for a, b in IMPORT.findall(text)
        if (a or b) and not (a or b).startswith(".")
    ]
    out = []
    for name in dict.fromkeys(names):
        for f in sorted(repo.rglob(f"{name}.py")) + sorted(
            repo.rglob(f"{name}/__init__.py")
        ):
            rel = f.relative_to(repo)
            if not SKIP & set(rel.parts) and not is_test(rel) and f != p:
                out.append(f)
                break
    return out


def settings_of(text: str) -> tuple[dict, str]:
    """(what a model's card sets for the seat, why it can't be read): each
    of SETTINGS a whole number in its bounds, and `test memory` a size
    (`2 GiB`, `512 MiB`) or `none`. A key the header doesn't have, or has
    as weights-card's "not in the header", is left to rat."""
    _, marker, rest = text.partition("<!-- willow-model")
    head, end, _ = rest.partition("-->")
    fields = {}
    for line in head.splitlines() if marker and end else []:
        key, sep, value = line.partition(":")
        if sep and value.strip() and value.strip() != NOT_THERE:
            fields[key.strip()] = value.strip()
    out: dict = {}
    for key, (least, most) in SETTINGS.items():
        if key not in fields:
            continue
        v = fields[key]
        if not v.isdigit() or not least <= int(v) <= most:
            return {}, f"its {key}, {v}, isn't a whole number from {least} to {most}"
        out[key] = int(v)
    if "test memory" in fields:
        v = fields["test memory"]
        m = SIZE.fullmatch(v)
        if v.lower() == "none":
            out["test memory"] = None
        elif m and float(m.group(1)) > 0:
            out["test memory"] = int(float(m.group(1)) * UNIT[m.group(2)[0].lower()])
        else:
            return {}, f"its test memory, {v}, isn't a size like 2 GiB, or none"
    return out, ""


def carded(box: Path, weights: str, root: Path) -> tuple[dict, str]:
    """(what WEIGHTS' card sets, why it can't be used): the card `model add`
    kept beside BOX, held to its row on the record first."""
    import runtime

    card = runtime.card_of(box, Path(weights).resolve())
    if not card.is_file():
        return {}, (f"{Path(weights).name} has no card: model add --box BOX "
                    f"--weights {weights} makes one")  # fmt: skip
    got = runtime.willow(runtime.MODEL_CARD, "check", "--box", box, "--from", card, root=root)  # fmt: skip
    if got.returncode != 0:
        said = (
            got.stdout.strip() or got.stderr.strip() or "it didn't check"
        ).splitlines()[0]
        return {}, f"{card.name} isn't the card on your record ({said}), so nothing ran"
    got, why = settings_of(card.read_text(encoding="utf-8"))
    return got, (f"{card.name}: {why}" if why else "")


def card_for(box: Path, model: str, root: Path) -> tuple[dict, str, str]:
    """(what MODEL's card sets, why it can't be used, whose card) when MODEL
    is an Ollama tag with a card beside BOX (`model add --ollama TAG`);
    ({}, "", "") when it has none, so rat's own settings run."""
    import runtime

    try:
        weights = runtime.ollama_tags(root).get(model)
    except (OSError, ValueError, KeyError, AttributeError):
        return {}, "", ""
    if weights is None or not runtime.card_of(box, weights).is_file():
        return {}, "", ""
    card, why = carded(box, str(weights), root)
    return card, why, model


def window_of(root: Path, url: str, model: str, card: dict) -> tuple[int | None, str]:
    """(the model's window in tokens, where it was read): the card's
    `context`, else the model's own server (Willow's model-window); None
    when neither says."""
    import runtime

    if "context" in card:
        return card["context"], "its card"
    try:
        n, where = runtime.load(root, WINDOW, "willow_model_window").window(url, model)
    except (OSError, ValueError, KeyError, TypeError):
        return None, "its server didn't say"
    return n, (f"its server, {where}" if n else f"its server didn't say: {where}")


def said_settings(s: Seat, whose: str, where: str) -> str:
    mem = "no limit" if not s.memory else f"{s.memory / 1024**3:.1f} GiB"
    return (f"  card   steps {s.steps}, stuck after {s.stuck}, flips {s.flip_limit}, "
            f"mend lines {s.small}, fix runs {s.runs}, "
            f"test memory {mem}{whose}\n"
            f"  window {s.window} tokens ({where}): replies up to {s.sizes['reply']}, "
            f"{s.sizes['kept']} steps kept whole, reads up to {s.sizes['read']:,} characters")  # fmt: skip


def times(n: int) -> str:
    return {2: "twice", 3: "three times"}.get(n, f"{n} times")


def nth(n: int) -> str:
    words = ("a second", "a third", "a fourth", "a fifth", "a sixth", "a seventh",
             "an eighth", "a ninth", "a tenth")  # fmt: skip
    return words[n - 2] if 2 <= n <= 10 else f"a {n}th"


def lines_changed(before: str, after: str) -> int:
    """How many lines an edit took out or put in, the larger."""
    d = list(difflib.ndiff(before.splitlines(), after.splitlines()))
    return max(sum(s.startswith("- ") for s in d), sum(s.startswith("+ ") for s in d))


def why_failed(words: str) -> str:
    """The line of a test run that says why it failed: pytest's first `E`
    line (an assertion, a missing fixture), else a FAILED or ERROR line's
    reason; "" when it has neither."""
    lines = words.splitlines()
    for s in lines:
        if re.match(r"\s*E\s+\S", s):
            return re.sub(r"^\s*E\s+", "", s).strip()
    for s in lines:
        if s.startswith(("FAILED ", "ERROR ")) and " - " in s:
            return s.split(" - ", 1)[1].strip()
    return ""


def added_lines(before: str, after: str) -> set[str]:
    """The lines an edit put in, stripped: where the mend looks first."""
    d = difflib.ndiff(before.splitlines(), after.splitlines())
    return {s[2:].strip() for s in d if s.startswith("+ ") and s[2:].strip()}


def breaks(p: Path, after: str) -> str:
    """Why AFTER, a Python file's text, can't stand where its text now
    compiles: the edit is refused, not made, so no test runs over a file
    that can't be imported (2026-12-23: a 7B's edit lost a method's
    indent, it said Done, and fix could run no test). "" when it can."""
    if p.suffix != ".py":
        return ""
    try:
        compile(p.read_text(encoding="utf-8"), str(p), "exec")
    except (SyntaxError, ValueError):
        return ""  # it didn't compile before either: not this edit's doing
    try:
        compile(after, str(p), "exec")
    except (SyntaxError, ValueError) as e:
        at = f" at line {e.lineno}" if getattr(e, "lineno", None) else ""
        return tools.problem(f"That edit would leave {p.name} unable to compile{at}: "
                             f"{getattr(e, 'msg', e)}. It wasn't made.",
                             "Keep each line's indent as Read shows it.")  # fmt: skip
    return ""


def test_files(repo: Path) -> list[str]:
    """Every test file of the repository, as fix runs them by default."""
    return [p.relative_to(repo).as_posix() for p in sorted(repo.rglob("*.py"))
            if is_test(p.relative_to(repo)) and p.name != "conftest.py"
            and not SKIP & set(p.relative_to(repo).parts)]  # fmt: skip


#: "Don't change X", "do not edit X", "leave X alone": what a task keeps
KEEP = re.compile(
    r"\b(?:don'?t|do not|never|without)\s+(?:change|changing|edit|editing|touch|touching|modify|modifying)\s+"
    r"((?:[\w./-]+(?:,\s*|\s+or\s+|\s+and\s+)?)+)"
    r"|\bleave\s+([\w./-]+)\s+(?:alone|as it is|unchanged)",
    re.I,
)


def kept(task: str, repo: Path) -> set[str]:
    """The files of the repository a task says not to change, as paths
    relative to it: only names that are files there count."""
    out = set()
    for m in KEEP.finditer(task):
        for name in re.split(r",\s*|\s+or\s+|\s+and\s+", m.group(1) or m.group(2)):
            name = name.strip().rstrip(".")
            q = tools.inside(repo, name) if name else None
            if q is not None and q.is_file():
                out.add(q.relative_to(repo).as_posix())
    return out


#: a failure's section in pytest's words
SECTION = re.compile(r"^_{3,} (\S+?) _{3,}$")
#: a suite's own word that a test is skipped or expected to fail, raised as
#: an exception where it runs without pytest's plugin (sympy's XFAIL, skip)
MARKER = re.compile(r"^E\s+(?:[\w.]+\.)?(?:Skipped|XFail|XPass)\b")
#: the same word as the reason on pytest's FAILED line, past the test's id
MARKED_LINE = re.compile(r"^FAILED \S+ - (?:[\w.]+\.)?(?:Skipped|XFail|XPass)\b")
#: the terminal width a test run is given, so a FAILED line isn't cut
WIDE = 500


def unloaded(words: str) -> set[str]:
    """The test files pytest couldn't load (an error at collection: an
    ERROR line that names a file, no test in it)."""
    return {s.split()[1] for s in words.splitlines()
            if s.startswith("ERROR ") and len(s.split()) > 1 and "::" not in s.split()[1]}  # fmt: skip


def tested(cap: dict) -> dict:
    """CAP, the arguments that hold a test run, with a terminal wide enough
    that pytest's FAILED line keeps its reason whole: hook-checks shows only
    the first failures in full, and the rest are known by that line alone
    (2026-12-27: sympy-15011's 29 skips for want of numpy, cut to 80
    columns, were handed to fix as 22 failing tests)."""
    return {**cap, "env": {**os.environ, "COLUMNS": str(WIDE)}}


def unmarked(words: str) -> tuple[bool, str]:
    """(whether it passes, hook-checks' failing words less the failures that
    are a suite's skip or expected failure): no code is wrong there
    (2026-12-27: fix spent study 3's sittings on sympy's XFAIL wrapper and
    skip, 5 tasks of 20, and the model was shown them as failing)."""
    marked, name, last = set(), None, ""
    for line in words.splitlines() + ["__ end __"]:
        m = SECTION.match(line)
        if m or line.startswith(("FAILED ", "ERROR ")):
            if name and MARKER.match(last):
                marked.add(name)
            name, last = (m.group(1) if m else None), ""
        elif name and line.startswith("E "):
            last = line
    if not marked and not any(MARKED_LINE.match(s) for s in words.splitlines()):
        return False, words
    keep, drop = [], False
    for line in words.splitlines():
        m = SECTION.match(line)
        if m:
            drop = m.group(1) in marked
        elif line.startswith(("FAILED ", "ERROR ")):
            drop = False
            parts = line.split()
            tid = parts[1] if len(parts) > 1 else ""
            if tid.split("::", 1)[-1].replace("::", ".") in marked or MARKED_LINE.match(
                line
            ):
                continue
        if not drop:
            keep.append(line)
    left = "\n".join(keep)
    if any(s.startswith(("FAILED ", "ERROR ")) for s in keep):
        return False, left
    return True, re.sub(
        r", and failed:$", ": passes, but for skips and expected failures.", left
    )


def is_test(p: Path) -> bool:
    """A test file, by its name or its folder: P is the repository's own path."""
    return (p.name.startswith("test_") or p.stem.endswith("_test")
            or "tests" in p.parts[:-1] or "test" in p.parts[:-1])  # fmt: skip


def diff(path: str, before: str, after: str) -> str:
    lines = difflib.unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True),
                                 f"a/{path}", f"b/{path}")  # fmt: skip
    return "".join(
        "  " + s if s.endswith("\n") else "  " + s + "\n" for s in lines
    ).rstrip("\n")


def main(argv: list[str]) -> int:
    import runtime

    o = runtime.options(
        argv, {"--box", "--url", "--model", "--to", "--steps", "--python", "--plan",
               "--plan-url", "--plan-model", "--mend", "--hand", "--weights", "--view"},
    )  # fmt: skip
    usage = ("code --box BOX --url URL --model NAME [--to REPO] [--steps N] [--python PY] "
             "[--plan yes] [--plan-url URL] [--plan-model NAME] [--mend no] [--hand no] "
             "[--weights FILE] [--view plain]")  # fmt: skip
    if (
        o is None
        or not {"--box", "--url", "--model"} <= set(o)
        or o.get("--mend", "no") != "no"
        or o.get("--hand", "no") != "no"
        or o.get("--view", "cli") not in ("cli", "plain")
    ):
        return runtime.refuse(usage)
    if not o.get("--steps", "25").isdigit() or int(o.get("--steps", "25")) < 1:
        return runtime.refuse(usage)
    box, repo = Path(o["--box"]).resolve(), Path(o.get("--to", ".")).resolve()
    if not (box / "kernel.json").is_file():
        return runtime.refuse(
            f"{box} is not a box: start --box BOX --mirror REPO makes one"
        )
    if not repo.is_dir():
        return runtime.refuse(f"{repo} is not a folder")
    why = runtime.writable(box, repo)
    if why:
        return runtime.refuse(why)
    if ("--plan-url" in o or "--plan-model" in o) and o.get("--plan") != "yes":
        return runtime.refuse("--plan-url and --plan-model plan only with --plan yes")
    plan = None
    if o.get("--plan") == "yes":
        plan = (o.get("--plan-url", o["--url"]), o.get("--plan-model", o["--model"]))
    for url in {o["--url"], *(plan[:1] if plan else ())}:
        if not runtime.on_this_machine(url):
            return runtime.refuse(f"{url} is not on this machine; nothing was sent")
    why = runtime.untestable(o.get("--python", "")) if test_files(repo) else ""
    if why:
        return runtime.refuse(why)
    try:
        root = runtime.pinned_root()
    except ValueError as e:
        print(
            f"refused: the Willow pin doesn't hold, so nothing ran: {e}",
            file=sys.stderr,
        )
        return runtime.PIN_FAILED
    if "--weights" in o:
        card, why = carded(box, o["--weights"], root)
        named = Path(o["--weights"]).name
    else:  # an Ollama tag with a card runs as its card sets
        card, why, named = card_for(box, o["--model"], root)
    if why:
        return runtime.refuse(why)
    steps = int(o["--steps"]) if "--steps" in o else card.get("steps", 25)
    window, where = window_of(root, o["--url"], o["--model"], card)
    if window is None:
        where = f"{where}; {BASE} taken"  # what the sizes here were set for
    seat = Seat(repo, box, root, o["--url"], o["--model"], steps,
                python=o.get("--python", ""), plan=plan, mends="--mend" not in o,
                hands="--hand" not in o, small=card.get("mend lines", SMALL),
                stuck=card.get("stuck after", 4), flips=card.get("flips", FLIPS),
                runs=card.get("fix runs", RUNS),
                memory=card.get("test memory", runtime.tests_memory()),
                window=window)  # fmt: skip
    if o.get("--view", "cli") == "cli" and sys.stdin.isatty() and sys.stdout.isatty():
        import view

        seat.say = view.Cli()  # a coding CLI's look; piped, the plain lines
    whose = f" ({named}'s card)" if named else ""
    seat.whose, seat.where = whose, where
    seat.measured = "test memory" not in card
    seat.steps_given = int(o["--steps"]) if "--steps" in o else 0
    if not hasattr(seat.say, "welcome"):  # the CLI's welcome holds these rows
        seat.say(said_settings(seat, whose, where))
    import fix  # fix imports this module

    fix.ends()
    fix.recover(seat)
    return seat.sit()
