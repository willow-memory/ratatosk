"""fix.py: `rat fix`, failing tests made to pass one small task at a time.
Python 3.9+.

    python runtime.py fix --box BOX [--url URL --model NAME]
                          [--layered MODEL --layers DIR --layered-python PY]
                          [--to REPO] [--python PY] [--runs N] [--issue FILE]
                          [--model-only] [TEST ...]
       python runtime.py fix --box BOX --code-only [--to REPO] [--python PY] [TEST ...]

A small model is given one task and nothing else to do: THIS IS YOUR TASK.
FIX THE BUG IN THIS CODE, the failure and the one function it lands in. It
answers with that function, fixed. Everything else is code:

- **What fails, and where.** The tests (each TEST, else every test file in
  the repository) are run by Willow's hook-checks. Each failure lands in a
  function: the deepest frame of the repository's own code in its trail
  (`src/client.py:8: in make_client`), or, when a value is wrong and the trail
  stops in the test, a function the failing line calls (`seconds_to_ms(2)`).
- **When no trail places it.** Willow's suspects ranks the functions the
  failing tests ran and the passing ones didn't; the first is the task, and
  the next two follow when no try fixes it.
- **When there are words to go by** (the task typed to `rat code`, or
  `--issue FILE`): before any of that, the functions a failing test ran are
  ranked by those words (`worded`), and the first WORDED are each given a
  fix you allowed before, code's own near name, and the model once, with the
  words in what it reads. Only then the trail, and code's own tries.
- **In what order.** A function in a file another target's file imports goes
  first, so a wrong value from below is fixed before what uses it.
- **What it reads.** The functions it calls from the repository and the
  module-level names those read; for a key, name or attribute the failure
  says isn't there, the ones near it, found by difflib.
- **The book first.** Fixes you allowed before, kept by Willow's fix-book
  by their shape, replayed on this function and tested; one that passes
  needs no model. Each fix you allow, not from the book, is kept.
- **Then the starter shapes**, after code's own fix: the one-token fixes
  most people make (True to False, an off-by-one, / to //, if not), counted
  from human-written fixes; one you allow is kept.
- **Then every one-token change** the shapes didn't make (an operator to
  its opposite, a comparison to its neighbour, and to or, True to False, a
  whole number one up or down), at most EVERY a function, each tested.
- **Then a change of one statement**: two arguments of a call swapped, a
  name for its look-alike (min for max), a `self` attribute for another the
  class sets, a local name for another; at most STATEMENTS a function.
- **Code's own fix next.** A missing key, name or attribute with exactly
  one near it is replaced by that one and tested; if that passes, no model
  is asked.
- **N runs of the same task** (3 by default), each a new chat with no
  history: the first at temperature 0, the rest at 0.7 with seeds of their
  own. Each answer is put in place of the function, compiled and tested by
  hook-checks, and the file put back as it was.
- **You decide.** An answer whose tests pass is shown to you as a diff, with
  how many runs passed and how many gave that same fix: one that no longer
  reads what is missing, then one that leaves no name set and never read,
  then the fix most runs agree on, then the one that changes least; one that passes only by a default is said to. Your `y`
  writes it.
- **Whether the tests decide it.** A fix, the model's or not, is tried
  once more before you see it: up to LOOSE other one-token and one-statement changes to the
  lines it changed, and any that pass are named, since then the tests
  don't decide those lines and passing them doesn't say it's right; and a
  name the function read before the fix and still sets but no longer reads
  (a loop's variable it stopped using) is named too.
- **Only what the tests need.** Before you see a model's fix, the comments
  it added are taken out, and each of its other changes (an import, a
  docstring re-indented, a check no one asked for) is undone in turn and
  tested: one the tests still pass without stays undone. At most TRIM
  tests a fix. A line that only sets a name nothing reads goes too, when
  the tests pass without it.
- **The least change.** A model's fix that, trimmed, still changes more
  than SMALLER lines is asked for once more: the code as it was and the
  passing rewrite, for the fewest changes to the code as it was. Its
  answer is shown in the rewrite's place when it changes fewer lines and
  passes the same.
  Then the tests run again, and what still fails is the next task. A target
  no run fixed, or a no, ends it.

Willow's hook-guard and hook-leaks hold each change before you see it.

`--layered MODEL --layers DIR --layered-python PY` asks, in place of a
server, a model too big for this machine's memory, run a layer at a time
from disk by Willow's layered add-on, in PY (the Python that has AirLLM),
from the split `layered.py split` made. It answers greedily, so it is asked
once a task.

**A ladder.** Given both, the server's model is asked first, N runs; only
a task none of its runs fixes climbs to the layered one, asked once. A
small fast model takes what it can, and the big slow one only the rest.

`--model-only` asks the model alone, the book, code's own fix, the starter
shapes and the one-token changes left out: to measure what a model does by
itself. `--code-only` is the other half: those, on the trail and the
suspects, and no model at all.
"""

from __future__ import annotations

import ast
import contextlib
import difflib
import functools
import hashlib
import io
import json
import keyword
import math
import os
import re
import signal
import sys
import tempfile
import textwrap
import time
import tokenize
import urllib.request
import warnings
from collections import Counter
from pathlib import Path

import seat
import tools

HOOK_CHECKS = seat.HOOK_CHECKS
BOOK = "adapters/stdlib/fix-book/fix_book.py"
SUSPECTS = "adapters/stdlib/suspects/suspects.py"
CALL_GRAPH = "adapters/stdlib/call-graph/call_graph.py"
TASK = "THIS IS YOUR TASK. FIX THE BUG IN THIS CODE."
LEAST = "THIS IS YOUR TASK. CHANGE THIS CODE AS LITTLE AS YOU CAN."
#: a model's trimmed fix that changes more lines than this is asked for
#: once more, as the least change to the code as it was
SMALLER = 3
ASK = "Reply with the whole function, fixed, in one ```python block, and nothing else."
#: the most one-token changes tried on one function, after the starter shapes
EVERY = 60
#: what each token may become in a one-token change
SWAPS = {"+": ("-",), "-": ("+",), "*": ("/",), "/": ("*", "//"), "//": ("/",),
         "<": (">", "<="), ">": ("<", ">="), "<=": (">=", "<"), ">=": ("<=", ">"),
         "==": ("!=",), "!=": ("==",), "and": ("or",), "or": ("and",),
         "True": ("False",), "False": ("True",)}  # fmt: skip
#: the most changes of one statement tried on one function, after the
#: one-token ones
STATEMENTS = 60
#: the most seconds code's own tries (the book, the shapes, the swaps and
#: edits) take on one function before the model is asked: each is a run of
#: the tests, and a big suite's run takes seconds (2026-12-27: sympy-14817's
#: sweep ran out the sitting's 40 minutes, and the 7B was never asked)
CODE_SECONDS = 60
#: the most failed tries a sitting remembers, so as not to run them again
TRIED_BEFORE = 20000
#: beside the box, while a try is in a file: what the file was
TRYING = "trying.json"
#: the most tests the trim of one model fix runs
TRIM = 12
#: how many other changes to a fixed line are tried, to see whether the
#: tests decide it, and how many that pass are named
LOOSE = 24
LOOSE_SAID = 3
#: names people mix up, each tried for the other
LOOKALIKE = [("min", "max"), ("append", "extend"), ("startswith", "endswith"),
             ("lstrip", "rstrip"), ("find", "rfind"), ("index", "rindex"),
             ("split", "rsplit"), ("upper", "lower"), ("floor", "ceil"),
             ("any", "all"), ("remove", "discard"), ("keys", "values"),
             ("isinstance", "issubclass"), ("insert", "append")]  # fmt: skip
#: the most tasks one fix runs
TASKS = 10
UP = 2  # how far up the trail a task goes when no try fixes where it lands
DOWN = 3  # how many of what it calls are tried, when no try fixes it or its up
#: how many suspects the fixes no model is needed for are tried on, before a
#: model is asked of the first few: a bad value set in one function (a
#: constructor) can fail in many others, and rank below them
SWEEP = 8
#: how many functions, ranked by the task's words, the model is asked of once
#: before the trail is followed. On 31 sympy fixes (2026-12-28) the function
#: was in the first 8 for 16 by the words, 10 by the trail and 6 by the
#: suspects' own order; and of the 5 the 7B fixed when handed the function, it
#: fixed all 5 at its first try, so once is what it is asked here.
WORDED = 8
#: more functions than any test runs: suspects asked for all it has
EVERYONE = 1_000_000
#: the most characters of the task's words the model reads
WORDS_MOST = 3000
#: hook-checks' words when no test file imports the one it was given
NO_TEST = "no test file imports it"
#: hook-checks' words when the tests never ended
HUNG = seat.HUNG
#: how long a test may run before its stack is shown, when the tests hang
STUCK = 20
#: hook-checks' limit on each try once the tests have hung: a try that hangs
#: as the bug did fails in this, not in hook-checks' own 120 seconds
HUNG_LIMIT = 30
#: once a try's tests end inside it, the limit is TIMES as long as the
#: slowest that ended, not less than HUNG_FLOOR seconds: a try that loops as
#: the bug did is stopped in about the time the tests take, not in thirty
HUNG_FLOOR = 5
# a try's tests may run TIMES as long as the first run of them took, not less
# than FLOOR seconds nor more than hook-checks' own limit: a try that makes
# them hang is stopped in about the time they take, not in two minutes
TIMES, FLOOR, CEILING = 10, 10, 120
#: a stack faulthandler prints: `  File "PATH", line N in NAME`
DUMPED = re.compile(r'^\s+File "([^"]+\.py)", line (\d+) in (\w+)$')
SECTION = seat.SECTION
FRAME = re.compile(r"^([\w./-]+\.py):(\d+): in (\w+)$")
CALL = re.compile(r"\b([A-Za-z_]\w*)\s*\(")
#: a block ends at a fence that begins its line: a docstring may hold one
FENCE = re.compile(r"```[\w+-]*\n(.*?)^[ \t]*```", re.S | re.M)
#: a reply that closes its block at the end of a line of code
LOOSE_FENCE = re.compile(r"```[\w+-]*\n(.*?)```", re.S)


#: seconds a reply may take
ANSWER = 900


def tokens(text: str, each: int = 3) -> int:
    """About how many tokens TEXT is, at EACH characters a token. In 73 of
    the 7B's own replies on sympy (2026-12-28) a token was 4 characters at
    the median and 2.7 at the least: 3 counts high, 4 doesn't."""
    return len(text) // each


def post(url: str, model: str, text: str, run: int, most: int = 1024) -> str:
    """One new chat: TEXT, and the reply. Run 0 at temperature 0; the rest
    at 0.7, each with its own seed."""
    import json

    body = {"model": model, "messages": [{"role": "user", "content": text}],
            "temperature": 0 if run == 0 else 0.7, "seed": run, "max_tokens": most}  # fmt: skip
    req = urllib.request.Request(url.rstrip("/") + "/chat/completions",
                                 data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})  # fmt: skip
    try:
        with urllib.request.urlopen(req, timeout=ANSWER) as r:
            doc = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError:
        raise
    except (urllib.error.URLError, ConnectionError):
        # a server that was killed (serve starts it again) is waited for, once
        if not seat.came_back(url, seat.BACK):
            raise
        with urllib.request.urlopen(req, timeout=ANSWER) as r:
            doc = json.loads(r.read().decode("utf-8"))
    return doc["choices"][0]["message"]["content"] or ""


class Layered:
    """A model run a layer at a time from disk by Willow's layered add-on,
    asked through layered_chat.py in the Python that has AirLLM. It answers
    greedily, so one run is all there is."""

    def __init__(self, python: str, root: Path, model: Path, layers: Path):
        self.python, self.root, self.model, self.layers = python, root, model, layers
        self.held = False  # the split held to its list once this run

    def whole(self) -> str | None:
        """Why the split isn't the one its list names, held once a run: it
        reads every layer, gigabytes, and the split isn't written meanwhile."""
        import runtime

        if self.held:
            return None
        ly = runtime.load(
            self.root, "adapters/deps/layered/layered.py", "willow_layered"
        )
        why = ly.whole(self.layers)
        self.held = why is None
        return why

    def __call__(self, text: str, run: int) -> str:
        import subprocess

        why = self.whole()
        if why:
            raise OSError(why)

        got = subprocess.run(
            [self.python, str(Path(__file__).resolve().parent / "layered_chat.py"),
             str(self.root), str(self.model), str(self.layers), "--checked"],
            input=json.dumps([{"role": "user", "content": text}]),
            capture_output=True, text=True, encoding="utf-8", timeout=7200, check=False,
        )  # fmt: skip
        if got.returncode != 0:
            raise OSError(
                (got.stderr.strip().splitlines() or [f"exit {got.returncode}"])[-1]
            )
        return json.loads(got.stdout)["reply"] or ""


def code_of(reply: str) -> str:
    """The reply's first fenced block, else the reply, at no indent."""
    m = FENCE.search(reply) or LOOSE_FENCE.search(reply)
    return flush((m.group(1) if m else reply).strip("\n"))


def flush(code: str) -> str:
    """CODE with its first line at no indent. A line inside brackets may
    begin left of the function that holds it, and dedent goes by the
    leftmost: the function would keep an indent of its own, and not compile
    (2026-12-28: a 7B's rewrite of sympy's _print_Sum was refused so). Such a
    line is moved right to the first one's, when that changes no more than
    its layout: a string's text isn't moved."""
    first = re.match(r"[ \t]*", code).group(0)
    if not textwrap.dedent(code).startswith((" ", "\t")):
        return textwrap.dedent(code)
    lines = [n.removeprefix(first) if n.startswith(first) else n.lstrip(" \t")
             for n in code.splitlines()]  # fmt: skip
    out = "\n".join(lines)
    try:
        same = ast.dump(ast.parse("if 1:\n" + code)) == ast.dump(
            ast.parse("if 1:\n" + textwrap.indent(out, first))
        )
    except SyntaxError:
        return code
    return out if same else code


def failures(said: str) -> list[tuple[str, list[str]]]:
    """(test name, its lines) for each failure in hook-checks' words."""
    out: list[tuple[str, list[str]]] = []
    for line in said.splitlines():
        m = SECTION.match(line)
        if m:
            out.append((m.group(1), []))
        elif out and not line.startswith(("FAILED ", "ERROR ")):
            out[-1][1].append(line)
    return out


def failed_ids(words: str) -> set[str]:
    """The ids of the tests hook-checks' words say failed."""
    return {
        line.split()[1]
        for line in words.splitlines()
        if line.startswith(("FAILED ", "ERROR ")) and len(line.split()) > 1
    }


def ran_files(words: str) -> set[str]:
    """The test files hook-checks' words say it ran: those that reach it."""
    return {
        f.strip()
        for names in re.findall(r"reach(?:es)? it \(([^)]*)\)", words)
        for f in names.split(",")
    }


def own(tid: str, test: str) -> bool:
    """Whether the pytest id TID is the test TEST (Class.name or name, its
    parameters kept as they are: `test_x[1.5]`)."""
    name, bracket, params = test.partition("[")
    return tid.endswith("::" + name.replace(".", "::") + bracket + params)


def defs(p: Path) -> list[ast.FunctionDef]:
    try:
        tree = ast.parse(p.read_text(encoding="utf-8"))
    except (SyntaxError, ValueError, OSError, UnicodeDecodeError):
        return []
    return [
        n
        for n in ast.walk(tree)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]


def tests_in(p: Path) -> dict[str, tuple[int, int]]:
    """The lines of each test in P, by the name pytest gives it: test_x, or
    TestIt.test_x."""
    try:
        tree = ast.parse(p.read_text(encoding="utf-8"))
    except (SyntaxError, ValueError, OSError, UnicodeDecodeError):
        return {}
    out, left = {}, [("", tree)]
    while left:
        above, at = left.pop()
        for n in at.body:
            if isinstance(n, ast.ClassDef):
                left.append((f"{above}{n.name}.", n))
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out[above + n.name] = span(n)
    return out


def span(fn) -> tuple[int, int]:
    """The function's first and last line, its decorators included."""
    first = min([fn.lineno, *(d.lineno for d in fn.decorator_list)])
    return first, fn.end_lineno


class Target:
    """A function to fix: its file, its name, its lines, and the failure."""

    def __init__(self, repo: Path, p: Path, fn, failure: str, test: str = ""):
        self.repo, self.p, self.name, self.failure = repo, p, fn.name, failure
        self.test = test  # the failing test this task came from
        self.up: list[Target] = []  # the functions above it in the trail, nearest first
        self.why = ""  # why it is next, when it is in another target's up
        self.rest: list[Target] = []  # suspects below its up, for the sweep
        self.first, self.last = span(fn)
        self.line = fn.lineno  # its def line, as call-graph keys it

    @property
    def key(self) -> tuple[Path, int]:
        """Its file and first line: two functions of one name in a file
        (a constructor in each class) are two."""
        return self.p, self.first

    @property
    def rel(self) -> str:
        return self.p.relative_to(self.repo).as_posix()

    def source(self) -> str:
        lines = self.p.read_text(encoding="utf-8").splitlines()
        return "\n".join(lines[self.first - 1 : self.last])

    def put(self, code: str) -> str:
        """The file's text with CODE in the function's place, at its indent."""
        text = self.p.read_text(encoding="utf-8")
        lines = text.splitlines(keepends=True)
        indent = re.match(r"\s*", lines[self.first - 1]).group(0)
        body = textwrap.indent(textwrap.dedent(code), indent)
        if not body.endswith("\n"):
            body += "\n"
        return "".join(lines[: self.first - 1]) + body + "".join(lines[self.last :])


def targets(repo: Path, said: str, about: str = "") -> list[Target]:
    """Where each failure lands, in the repository's own code; those of the
    test ABOUT first, when it is given."""
    out: list[Target] = []
    for name, lines in sorted(failures(said), key=lambda f: f[0] != about):
        frames = [(m.group(1), int(m.group(2)), m.group(3), i)
                  for i, s in enumerate(lines) if (m := FRAME.match(s))]  # fmt: skip
        failure = "\n".join(lines).strip()
        hit, found = None, []
        for path, n, fname, _ in reversed(frames):
            p = tools.inside(repo, path)
            if p is None or not p.is_file() or seat.is_test(p.relative_to(repo)):
                continue
            hit = next(
                (
                    f
                    for f in defs(p)
                    if f.name == fname and f.lineno <= n <= f.end_lineno
                ),
                None,
            )
            if hit and (p, span(hit)[0]) not in [q.key for q in found]:
                found.append(Target(repo, p, hit, failure, name))
        if found:
            found[0].up = found[1 : UP + 1]
            out.append(found[0])
            continue
        if not frames:
            continue
        # the trail stops in the test: a function its failing line calls
        path, n, _, i = frames[-1]
        line = lines[i + 1] if i + 1 < len(lines) else ""
        for called in CALL.findall(line):
            found = defined(repo, called)
            if found:
                out.append(Target(repo, found[0], found[1], failure, name))
                break
    seen, uniq = set(), []
    for t in out:
        if t.key not in seen:
            seen.add(t.key)
            uniq.append(t)
    return sorted(leaf_first(repo, uniq), key=lambda t: bool(about) and t.test != about)


def spawned(repo: Path, said: str) -> list[Target]:
    """When a failing test runs a module of the repository in a process of
    its own (`-m NAME`, or NAME.py), the function the module's
    `if __name__ == "__main__":` calls, or its `main`: no trail of the
    child's reaches the test's failure."""
    out: list[Target] = []
    first = failures(said)
    failure = "\n".join(first[0][1]).strip() if first else said.strip()
    for tid in sorted(failed_ids(said)):
        path, *names = tid.split("::")
        tp = tools.inside(repo, path)
        if tp is None or not tp.is_file() or not names:
            continue
        want = names[-1].split("[")[0]
        fns = [f for f in defs(tp) if f.name == want]
        for fn in fns:
            said_mods = []
            for call in (
                n for n in ast.walk(fn) if isinstance(n, ast.Call) and starts(n)
            ):
                flat = [e for a in call.args
                        for e in (a.elts if isinstance(a, (ast.List, ast.Tuple)) else [a])]  # fmt: skip
                words = [a.value for a in flat
                         if isinstance(a, ast.Constant) and isinstance(a.value, str)]  # fmt: skip
                said_mods += [
                    words[i + 1] for i, w in enumerate(words[:-1]) if w == "-m"
                ]
                said_mods += [
                    w[:-3].replace("/", ".") for w in words if w.endswith(".py")
                ]
            for mod in dict.fromkeys(said_mods):
                if not all(mod.split(".")):  # ".py" alone, "-m ''"
                    continue
                rel = Path(*mod.split("."))
                for f in (repo / rel.with_suffix(".py"), repo / rel / "__main__.py"):
                    p = tools.inside(repo, f.relative_to(repo).as_posix())
                    hit = main_of(p) if p and p.is_file() else None
                    if hit:
                        out.append(Target(repo, p, hit, failure, names[-1]))
                        break
    seen, uniq = set(), []
    for t in out:
        if t.key not in seen:
            seen.add(t.key)
            uniq.append(t)
    return uniq


def starts(call: ast.Call) -> bool:
    """Whether CALL looks like it starts a process: subprocess's and os's,
    and test helpers named for one (spawn_python, assert_python_ok), or any
    call given sys.executable."""
    f = call.func
    name = (
        f.attr
        if isinstance(f, ast.Attribute)
        else f.id
        if isinstance(f, ast.Name)
        else ""
    )
    if any(w in name.lower() for w in ("popen", "run", "call", "check_output", "system",
                                       "spawn", "exec", "python")):  # fmt: skip
        return True
    return "executable" in ast.dump(call)


def main_of(p: Path):
    """The function P's `if __name__ == "__main__":` calls, or, in a
    package's __main__.py, the one it calls at its top level."""
    try:
        tree = ast.parse(p.read_text(encoding="utf-8"))
    except (SyntaxError, ValueError, OSError, UnicodeDecodeError):
        return None
    top = {
        n.name: n
        for n in tree.body
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    for n in tree.body:
        if (isinstance(n, ast.If) and isinstance(n.test, ast.Compare)
                and "__name__" in ast.dump(n.test) and "__main__" in ast.dump(n.test)):  # fmt: skip
            for c in (
                c for b in n.body for c in ast.walk(b) if isinstance(c, ast.Call)
            ):
                if isinstance(c.func, ast.Name) and c.func.id in top:
                    return top[c.func.id]
    if p.name == "__main__.py":
        for c in (c for n in tree.body if isinstance(n, ast.Expr) for c in ast.walk(n)
                  if isinstance(c, ast.Call)):  # fmt: skip
            if isinstance(c.func, ast.Name) and c.func.id in top:
                return top[c.func.id]
    return None


@functools.lru_cache(maxsize=None)
def def_names(p: Path, mtime_ns: int, size: int) -> frozenset:
    """Each name after a `def` in P's text, as P was at MTIME_NS and SIZE."""
    try:
        text = p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return frozenset()
    return frozenset(re.findall(r"\bdef[\s\\]+(\w+)", text))


def defined(repo: Path, name: str):
    """(file, def) of the one top-level function, or class's method, NAME in
    the repository's code; None when it defines none, or more than one: a
    name defined in many places doesn't say which of them runs (sympy-11870:
    the test's `.rewrite(` was taken for fp_groups.rewrite). Only a file whose
    text has the name after a `def` is parsed: a prompt asks for each name its
    function uses, and parsing all of sympy for each took five minutes."""
    got = None
    for p in sorted(repo.rglob("*.py")):
        rel = p.relative_to(repo)
        if seat.SKIP & set(rel.parts) or seat.is_test(rel):
            continue
        st = p.stat()
        if name not in def_names(p, st.st_mtime_ns, st.st_size):
            continue
        try:
            tree = ast.parse(p.read_text(encoding="utf-8"))
        except (SyntaxError, ValueError, UnicodeDecodeError):
            continue
        tops = [
            *tree.body,
            *(m for c in tree.body if isinstance(c, ast.ClassDef) for m in c.body),
        ]
        for n in tops:
            if (
                isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                and n.name == name
            ):
                if got:
                    return None
                got = p, n
    return got


def changed(before: str, after: str) -> int:
    """How many characters the change takes out and puts in."""
    ops = difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes()
    return sum(max(i2 - i1, j2 - j1) for op, i1, i2, j1, j2 in ops if op != "equal")


def uncommented(before: str, after: str) -> tuple[str, int]:
    """AFTER without the comments it adds to BEFORE, and how many: a line
    that is only such a comment goes, one ending in one ends where the code
    does."""

    def comments(code: str) -> list[tuple[int, int, str]]:
        toks = tokenize.generate_tokens(io.StringIO(code).readline)
        return [(*t.start, t.string) for t in toks if t.type == tokenize.COMMENT]

    try:
        had = {c for _, _, c in comments(before)}
        new = [(r, col) for r, col, c in comments(after) if c not in had]
    except (tokenize.TokenError, SyntaxError, IndentationError):
        return after, 0
    lines = after.splitlines(keepends=True)
    for r, col in reversed(new):
        code = lines[r - 1][:col].rstrip()
        lines[r - 1] = code + "\n" if code else ""
    out = "".join(lines)
    try:
        compile(out, "<trim>", "exec")
    except SyntaxError:
        return after, 0
    return out, len(new)


def pieces(before: str, after: str) -> list:
    """The line changes from BEFORE to AFTER, each cut where AFTER has a
    blank line: a block the change adds after a blank line is a piece of
    its own, so a check added below a fix can be undone without it."""
    a = after.splitlines(keepends=True)
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(
        None, before.splitlines(keepends=True), a, autojunk=False
    ).get_opcodes():
        cuts = [j for j in range(j1 + 1, j2) if not a[j].strip() and a[j - 1].strip()]
        if op == "equal" or not cuts:
            out.append((op, i1, i2, j1, j2))
            continue
        ends = [j1, *cuts, j2]
        out.append((op, i1, i2, ends[0], ends[1]))
        out += [("insert", i2, i2, x, y) for x, y in zip(ends[1:], ends[2:])]
    return out


def undone(before: str, after: str, ops: list, back: set) -> str:
    """AFTER with each change of OPS whose index is in BACK as BEFORE had it."""
    b, a = before.splitlines(keepends=True), after.splitlines(keepends=True)
    out = []
    for k, (op, i1, i2, j1, j2) in enumerate(ops):
        out += b[i1:i2] if k in back else a[j1:j2]
    return "".join(out)


def swaps(code: str) -> list[tuple[str, str, str]]:
    """(the line, the line changed, the code changed) of each one-token
    change: an operator to its opposite, a comparison to its neighbour, and
    to or, True to False, a whole number one up or one down."""
    try:
        toks = list(tokenize.generate_tokens(io.StringIO(code).readline))
    except (tokenize.TokenError, IndentationError, SyntaxError):
        return []
    lines = code.splitlines(keepends=True)
    out, seen = [], set()
    for tok in toks:
        if tok.type == tokenize.NUMBER and tok.string.isdigit():
            n = int(tok.string)
            news = [str(n + 1)] + ([str(n - 1)] if n else [])
        elif tok.type in (tokenize.OP, tokenize.NAME):
            news = list(SWAPS.get(tok.string, ()))
        else:
            continue
        (r, a), (_, b) = tok.start, tok.end
        if r != tok.end[0]:
            continue
        line = lines[r - 1]
        for new in news:
            changed_line = line[:a] + new + line[b:]
            whole = "".join(lines[: r - 1]) + changed_line + "".join(lines[r:])
            if whole not in seen:
                seen.add(whole)
                out.append((line.strip(), changed_line.strip(), whole))
    return out


def edits(code: str, attrs: list[str] = ()) -> list[tuple[str, str, str]]:
    """(the line, the line changed, the code changed) of each change of one
    statement code can try: two arguments of a call swapped, a name for its
    look-alike (min for max), a `self` attribute for another of ATTRS, a
    local name for another of the function's. In that order, each still
    compiling, the first function of CODE only."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []
    fn = next((n for n in tree.body
               if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))), None)  # fmt: skip
    if fn is None:
        return []
    lines = code.splitlines(keepends=True)
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))

    def at(row: int, col: int) -> int:  # ast's columns count UTF-8 bytes
        return starts[row - 1] + len(
            lines[row - 1].encode("utf-8")[:col].decode("utf-8")
        )

    def a(n) -> int:
        return at(n.lineno, n.col_offset)

    def b(n) -> int:
        return at(n.end_lineno, n.end_col_offset)

    look = {x: y for p in LOOKALIKE for x, y in (p, p[::-1])}
    args = fn.args
    mine = sorted(({x.arg for x in args.posonlyargs + args.args + args.kwonlyargs}
                   | {n.id for n in ast.walk(fn) if isinstance(n, ast.Name)
                      and isinstance(n.ctx, ast.Store)}) - {"self", "cls"})  # fmt: skip
    kinds: dict[str, list[tuple[int, int, str]]] = {"args": [], "name": [], "attr": [], "ident": []}  # fmt: skip
    for n in (x for st in fn.body for x in ast.walk(st)):
        if isinstance(n, ast.Call):
            f, xs = n.func, n.args
            if not any(isinstance(x, ast.Starred) for x in xs):
                for x, y in zip(xs, xs[1:]):
                    kinds["args"].append((a(x), b(y), code[a(y):b(y)] + code[b(x):a(y)]
                                          + code[a(x):b(x)]))  # fmt: skip
            if isinstance(f, ast.Name) and f.id in look:
                kinds["name"].append((a(f), b(f), look[f.id]))
            elif isinstance(f, ast.Attribute) and f.attr in look:
                kinds["name"].append((b(f) - len(f.attr), b(f), look[f.attr]))
        elif (isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Load)
              and isinstance(n.value, ast.Name) and n.value.id == "self"
              and n.attr in attrs):  # fmt: skip
            kinds["attr"] += [
                (b(n) - len(n.attr), b(n), o) for o in attrs if o != n.attr
            ]
        elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in mine:
            kinds["ident"] += [(a(n), b(n), o) for o in mine if o != n.id]
    out, seen = [], {code}
    for start, end, new in (x for k in kinds.values() for x in k):
        whole = code[:start] + new + code[end:]
        if whole in seen:
            continue
        seen.add(whole)
        try:
            compile(whole, "<edit>", "exec")
        except SyntaxError:
            continue
        r = code.count("\n", 0, start)
        out.append((lines[r].strip(), whole.splitlines()[r].strip(), whole))
    return out


def attrs_of(p: Path, line: int) -> list[str]:
    """The `self` attributes the class whose method starts at LINE sets."""
    try:
        tree = ast.parse(p.read_text(encoding="utf-8"))
    except (SyntaxError, OSError, UnicodeDecodeError):
        return []
    for c in ast.walk(tree):
        if isinstance(c, ast.ClassDef) and any(
            isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and f.lineno == line
            for f in c.body
        ):
            return sorted({n.attr for n in ast.walk(c) if isinstance(n, ast.Attribute)
                           and isinstance(n.value, ast.Name) and n.value.id == "self"
                           and isinstance(n.ctx, ast.Store)})  # fmt: skip
    return []


def names(node) -> set[str]:
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)} | {
        n.attr for n in ast.walk(node) if isinstance(n, ast.Attribute)
    }


#: what a string, list, dict, set, tuple or number answers to by itself
BUILTIN = {n for c in (str, bytes, list, dict, set, tuple, int, float) for n in dir(c)}


def outside(fn) -> set[str]:
    """The names FN reads that may be the repository's: not the ones it binds
    itself (a parameter `s` isn't a function named s), nor a method every
    string or list has (`", ".join` isn't a printer's join), unless it is
    asked of self or cls."""
    own = {a.arg for a in ast.walk(fn) if isinstance(a, ast.arg)} | {
        n.id for n in ast.walk(fn)
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
    }  # fmt: skip
    got = {n.id for n in ast.walk(fn) if isinstance(n, ast.Name)} - own
    for n in ast.walk(fn):
        if isinstance(n, ast.Attribute):
            mine = isinstance(n.value, ast.Name) and n.value.id in ("self", "cls")
            if mine or n.attr not in BUILTIN:
                got.add(n.attr)
    return got


def uses(t: Target, most: int = 3000) -> str:
    """What the function uses from the repository's own code, to read: each
    function it calls that is defined elsewhere, and the module-level names
    that function reads in its own file. Code finds them; the model only
    reads them."""
    fn = next(
        (f for f in defs(t.p) if f.name == t.name and span(f)[0] == t.first), None
    )
    if fn is None:
        return ""
    out, seen = [], {(t.p, t.name)}
    for name in sorted(outside(fn)):
        found = defined(t.repo, name)
        if not found or (found[0], name) in seen:
            continue
        p, f = found
        seen.add((p, name))
        lines = p.read_text(encoding="utf-8").splitlines()
        tree = ast.parse("\n".join(lines))
        wanted = names(f)
        for n in tree.body:
            if isinstance(n, (ast.Assign, ast.AnnAssign)):
                held = {
                    x.id
                    for x in ast.walk(n)
                    if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)
                }
                if held & wanted and (p, tuple(held)) not in seen:
                    seen.add((p, tuple(held)))
                    out.append((p, n.lineno, n.end_lineno))
        a, b = span(f)
        out.append((p, a, b))
    parts = []
    for p, a, b in out:
        lines = p.read_text(encoding="utf-8").splitlines()
        parts.append(
            f"{p.relative_to(t.repo).as_posix()}:{a}\n" + "\n".join(lines[a - 1 : b])
        )
    text = "\n\n".join(parts)
    return text if len(text) <= most else text[:most] + "\n…"


MISSING = re.compile(
    r"(KeyError: |NameError: name |has no attribute )['\"]([A-Za-z_][\w.-]*)['\"]"
)
WORD = re.compile(r"\b[A-Za-z_]\w*\b")
KEY = re.compile(r"""['"]([A-Za-z_][\w.-]*)['"]""")


def missing(failure: str) -> list[tuple[str, str]]:
    """(kind, name) of each key, name or attribute the failure says isn't there."""
    kinds = {
        "KeyError: ": "key",
        "NameError: name ": "name",
        "has no attribute ": "attribute",
    }
    return list(dict.fromkeys((kinds[k], n) for k, n in MISSING.findall(failure)))


def closest(failure: str, code: str) -> list[tuple[str, str, list[str]]]:
    """(kind, name, the ones near it in CODE) for each key, name or attribute
    the failure says isn't there, found by difflib, not a guess."""
    out = []
    for kind, name in missing(failure):
        pool = set(KEY.findall(code)) if kind == "key" else set(WORD.findall(code))
        pool -= {name, *keyword.kwlist}
        close = difflib.get_close_matches(name, pool, n=3, cutoff=0.6)
        if close:
            out.append((kind, name, close))
    return out


def near(failure: str, code: str) -> str:
    """The line of fact closest() gives, for the model to read."""
    return "\n".join(
        f"There is no {kind} '{name}'. The {kind}s near it in this code: "
        + ", ".join(f"'{c}'" for c in close) + "."
        for kind, name, close in closest(failure, code)
    )  # fmt: skip


def renamed(failure: str, source: str, used: str) -> list[tuple[str, str, str]]:
    """Code's own fix, no model: where a missing key, name or attribute has
    exactly one near it, the function with that one put in its place.
    (old, new, the function), one for each."""
    out = []
    sets = names_of(source)[1]
    for kind, name, close in closest(failure, source + "\n" + used):
        if kind == "name" and len(close) > 1:
            # a name the function itself sets is the likeliest one meant
            # (sympy-13480: `cotm` read just after `cothm = coth(m)`, with
            # cot and coth near it as well)
            close = [c for c in close if c in sets] or close
        if len(close) != 1:
            continue
        if kind == "key":
            pattern = rf"""(['"]){re.escape(name)}\1"""
            fixed = re.sub(
                pattern, lambda m: m.group(1) + close[0] + m.group(1), source
            )
        else:
            fixed = re.sub(rf"\b{re.escape(name)}\b", close[0], source)
        if fixed != source:
            out.append((name, close[0], fixed))
    return out


def masks(failure: str, code: str) -> list[str]:
    """Each missing key, name or attribute the fixed function CODE still
    reads: it passes by a default, not by reading what is there."""
    return [n for _, n in missing(failure) if re.search(rf"\b{re.escape(n)}\b", code)]


def names_of(src: str) -> tuple[set[str], set[str]]:
    """The names SRC reads and the ones it sets (a parameter isn't set:
    the caller sets it)."""
    try:
        tree = ast.parse(textwrap.dedent(src))
    except SyntaxError:
        return set(), set()
    read, sets = set(), set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Name):
            (read if isinstance(n.ctx, ast.Load) else sets).add(n.id)
    return read, sets


def unread_sets(code: str, dead: set[str]) -> list[tuple[int, int]]:
    """The lines (first, last, from 1) of each statement in CODE that only
    sets names in DEAD, last first."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []
    out = []
    for n in ast.walk(tree):
        if isinstance(n, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            ts = n.targets if isinstance(n, ast.Assign) else [n.target]
            if all(isinstance(x, ast.Name) and x.id in dead for x in ts):
                out.append((n.lineno, n.end_lineno or n.lineno))
    return sorted(out, reverse=True)


def split_words(text: str) -> list[str]:
    """TEXT's words as code and prose share them: `_print_MatAdd` is print,
    mat, add and itself, so an issue that says MatAdd finds it."""
    out = []
    for w in re.findall(r"[A-Za-z_]\w*", text):
        parts = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", w)
        out += [x.lower() for x in parts]
        if len(parts) > 1:
            out.append(w.lower())
    return out


def by_words(text: str, codes: list[str]) -> list[int]:
    """CODES' places in the order TEXT's words rank them, by BM25: a word
    few of them hold counts for more, and a long one's count for less.
    Those holding none of its words are left out."""
    docs = [Counter(split_words(c)) for c in codes]
    held = Counter(w for d in docs for w in d)
    mean = sum(sum(d.values()) for d in docs) / len(docs) if docs else 0
    score = []
    for d in docs:
        size = 1.2 * (0.25 + 0.75 * sum(d.values()) / mean) if mean else 0
        score.append(
            sum(
                math.log(1 + (len(docs) - held[w] + 0.5) / (held[w] + 0.5))
                * d[w]
                * 2.2
                / (d[w] + size)
                for w in sorted(set(split_words(text)))
                if w in d
            )
        )
    return [
        i for i in sorted(range(len(docs)), key=lambda i: (-score[i], i)) if score[i]
    ]


def leaf_first(repo: Path, ts: list[Target]) -> list[Target]:
    """A target whose file another target's file imports goes before it."""
    below = {t.p: set(seat.imported(repo, t.p)) for t in ts}
    return sorted(ts, key=lambda t: -sum(t.p in below[u.p] for u in ts))


def written(p: Path, text: str) -> None:
    """TEXT in P, and P's compiled copies gone. Python keeps a module's
    compiled copy while the source's size and second it was written match:
    two tries the same size in one second would test the first try's code."""
    p.write_text(text, encoding="utf-8")
    for c in (p.parent / "__pycache__").glob(f"{p.stem}.*.pyc"):
        c.unlink(missing_ok=True)


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@contextlib.contextmanager
def trial(s, p: Path, text: str):
    """TEXT in P while its tests run, then P as it was. What P was is kept
    beside the box meanwhile, so a run killed in the middle of a try doesn't
    leave the try in your file: `recover` puts it back."""
    before = p.read_text(encoding="utf-8")
    note = s.rt.beside_path(s.box) / TRYING
    note.parent.mkdir(parents=True, exist_ok=True)
    part = note.with_suffix(".part")
    part.write_text(json.dumps({"file": str(p), "was": before, "try": sha(text),
                                "pid": os.getpid()}), encoding="utf-8")  # fmt: skip
    part.replace(note)  # whole or not at all
    try:
        written(p, text)
        yield
    finally:
        written(p, before)
        note.unlink(missing_ok=True)


def recover(s) -> None:
    """The file a killed run left holding a try, as it was before it; not when
    that run is still going, nor when the file was changed since."""
    note = s.rt.beside_path(s.box) / TRYING
    try:
        doc = json.loads(note.read_text(encoding="utf-8"))
        p, was, tried, pid = Path(doc["file"]), doc["was"], doc["try"], int(doc["pid"])
        now = p.read_text(encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError):
        return  # none, or nothing in it to go by
    if s.repo not in p.resolve().parents:
        return  # another repository's: its own run puts it back
    if os.name == "posix" and pid != os.getpid():
        try:
            os.kill(pid, 0)  # asks only whether it is there
            return
        except ProcessLookupError:
            pass
        except PermissionError:
            return
    if now != was and sha(now) != tried:
        s.say(f"  note   a run was stopped in the middle of a try on {p.relative_to(s.repo)}, and "
              f"the file changed since, so it is left; what it was before is in {note}")  # fmt: skip
        return
    if now != was:
        written(p, was)
        s.say(f"  back   {p.relative_to(s.repo)} as it was: a run stopped in the middle of a "
              "try had left the try in it")  # fmt: skip
    note.unlink(missing_ok=True)


def ends() -> None:
    """A kill or a closed terminal ends rat as Ctrl-C does, so what it was
    trying is put back."""

    def stop(n, frame):
        raise SystemExit(128 + n)

    for name in ("SIGTERM", "SIGHUP"):
        n = getattr(signal, name, None)
        if n is not None and signal.getsignal(n) == signal.SIG_DFL:
            signal.signal(n, stop)


class Fix:
    asked: frozenset | set = frozenset()
    gate = False  # whether an answer must first help a test that failed

    def __init__(
        self,
        s: seat.Seat,
        runs: int,
        tests: list[str],
        model_only: bool = False,
        rungs=None,
        issue: str = "",
    ):
        self.s, self.runs, self.tests, self.model_only = s, runs, tests, model_only
        # the ladder: (its name, ask(text, run) -> reply, its runs), climbed
        # in order when no run of a rung fixes a task; a server at the seat's
        # URL, unless given
        self.rungs = rungs if rungs is not None else [
            (s.model, lambda text, run: post(s.url, s.model, text, run, self.room),
             runs)  # fmt: skip
        ]  # fmt: skip
        self.rungs = [(name, self.kept(name, ask), k) for name, ask, k in self.rungs]
        self.left = 0  # how many tests failed when they were last all run
        self.room = s.sizes["fix reply"]  # the tokens the next reply may take
        self.issue = issue.strip()  # the task's words, when there are any
        self.asked_once: set = set()  # each function `worded` asked the model of
        self.failed: set[str] = set()  # the tests that fail, while it asks
        self.base: set[str] = set()
        self.asked: set[str] = set()  # of the tests asked for, those that fail
        self.bases: dict[
            str, set[str]
        ] = {}  # what fails before, by file, till a fix is written
        self.swept: set = set()  # (file, first line) of each function the sweep tried
        self.limit: int | None = None  # hook-checks' limit, once the tests hung
        self.hung = False  # whether the tests hung before any try
        self.ended = 0.0  # the slowest run of the tests that ended, once they hung
        # by file whose tests don't all end in time, the test files that do
        self.apart: dict[str, set[str]] = {}
        self.near: set[str] = set()  # lines an edit just wrote, stripped: tried first
        self.graph: dict | None = None  # call-graph's, till a fix is written
        # the tries that failed, kept on the seat so a sitting's every fix shares them
        self.tried_before: dict = getattr(s, "tried_before", None)
        if self.tried_before is None:
            self.tried_before = {}
        self.recalled = False  # whether the last try tested was one that failed before
        self.around: dict[
            str, str
        ] = {}  # the rest of the repository, by file, till a fix is written

    def checks(self, rel: str, first: list[str] | None = None) -> tuple[bool, str]:
        """hook-checks on REL; FIRST, tests run alone before the rest."""
        py = ["--python", self.s.python] if self.s.python else []
        lim = ["--timeout", str(self.limit)] if self.limit else []
        ids = [a for i in first or [] for a in ("--first", i)]
        began = time.monotonic()
        got = self.s.rt.willow(HOOK_CHECKS, "check", "--repo", self.s.repo, *py, *lim, *ids,
                               rel, root=self.s.root, **self.s.cap)  # fmt: skip
        if self.hung and HUNG not in got.stdout:
            self.ended = max(self.ended, time.monotonic() - began)
            limit = min(HUNG_LIMIT, max(HUNG_FLOOR, math.ceil(TIMES * self.ended)))
            if limit != self.limit:
                self.s.say(f"  limit  a try's tests may run {limit}s: they ended in "
                           f"{self.ended:.1f}s, and a try that loops is stopped")  # fmt: skip
                self.limit = limit
        if got.returncode == 0:
            return True, got.stdout.strip()
        return seat.unmarked(got.stdout.strip())

    def judged(self, rel: str, first: list[str] | None = None) -> tuple[bool, str]:
        """hook-checks on REL; and when no test file imports REL itself (one
        reached only through another module), the tests the run was asked
        for, which reach it that way: never a pass for want of a test."""
        if rel in self.apart:
            return self.judged_apart(rel, first)
        ok, words = self.checks(rel, first)
        if not ok or NO_TEST not in words:
            return ok, words
        said, ok = [words], True
        for test in self.tests:
            good, w = self.checks(test)
            if not good:
                ok = False
                said.append(w)
        return ok, "\n".join(said)

    def judged_apart(
        self, rel: str, first: list[str] | None = None
    ) -> tuple[bool, str]:
        """`judged` for a file whose tests don't all end in time: those that
        do, a test file at a time, the ones holding FIRST before the rest."""
        p = self.s.repo / rel
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                compile(p.read_bytes(), rel, "exec", dont_inherit=True)
        except (SyntaxError, ValueError) as e:
            return False, f"{rel} doesn't compile, so no test was run:\n{e}"
        ids: dict[str, list[str]] = {}
        for i in first or []:
            ids.setdefault(i.split("::")[0], []).append(i)
        said, ok = [], True
        for f in sorted(self.apart[rel], key=lambda f: (f not in ids, f)):
            good, words = self.checks(f, ids.get(f))
            said.append(words)
            ok = ok and good
            if not good and (HUNG in words or set(ids.get(f, ())) & failed_ids(words)):
                break
        return ok, "\n".join(said)

    def set_apart(self, rel: str, files: set[str]) -> None:
        """Of FILES, the test files that reach REL, those that end in half
        the limit on the code as it is, and the ones asked for. The rest say
        nothing of a try: they ran out of time before it too (2026-12-30: the
        right word in sympy's coth was turned down so, from code and from the
        model, because two files of series and solvers don't end in time)."""
        whole, slow = self.limit, []
        self.limit = max(1, (whole or CEILING) // 2)
        try:
            for f in sorted(files - set(self.tests)):
                if HUNG in self.checks(f)[1]:
                    slow.append(f)
        finally:
            self.limit = whole
        self.apart[rel] = (files | set(self.tests)) - set(slow)
        if slow:
            self.s.say(f"  slow   {len(slow)} of the {len(files)} test files that reach {rel} "
                       f"don't end in time before any try, so they judge none: {', '.join(slow)}")  # fmt: skip

    def failing(self) -> tuple[int, str]:
        """(how many tests fail, what failed) over the tests asked for. A
        run that failed naming no test (one that never ended) counts as one,
        with the stack it was stuck in."""
        said, n, slowest, hung = [], 0, 0.0, False
        for rel in self.tests:
            began = time.monotonic()
            ok, words = self.checks(rel)
            slowest = max(slowest, time.monotonic() - began)
            if not ok:
                k = sum(
                    1 for s in words.splitlines() if s.startswith(("FAILED ", "ERROR "))
                )
                if not k and HUNG in words:
                    words += "\n" + self.stuck(rel)
                    hung = True
                said.append(words)
                n += max(k, 1)
        if hung and not self.hung:
            self.hung, self.limit = True, HUNG_LIMIT
        elif not self.hung:
            self.limit = min(CEILING, max(FLOOR, math.ceil(TIMES * slowest)))
        self.asked = failed_ids("\n".join(said))
        self.left = n
        return n, "\n".join(said)

    def kept(self, name: str, ask):
        """ASK, with what it was sent and what came back kept beside the box."""

        def asked(text: str, run: int) -> str:
            chat = [{"role": "user", "content": text}]
            try:
                reply = ask(text, run)
            except Exception as e:
                self.s.told(name, chat, f"(no reply: {e.__class__.__name__})")
                raise
            self.s.told(name, chat, reply)
            return reply

        return asked

    def stuck(self, rel: str) -> str:
        """Where the tests in REL are stuck, as a failure in hook-checks'
        words: pytest's faulthandler prints every thread's stack once a test
        has run STUCK seconds, and the run is stopped soon after."""
        import subprocess

        cmd = [self.s.python or sys.executable, "-m", "pytest", "-q", "-x",
               "-p", "no:cacheprovider", "-o", f"faulthandler_timeout={STUCK}", rel]  # fmt: skip
        try:
            got = subprocess.run(cmd, cwd=self.s.repo, capture_output=True, text=True,
                                 timeout=STUCK + 10, check=False, **self.s.cap)  # fmt: skip
            out = got.stdout + got.stderr
        except subprocess.TimeoutExpired as e:
            out = "".join(
                x.decode("utf-8", "replace") if isinstance(x, bytes) else x or ""
                for x in (e.stdout, e.stderr)
            )
        frames = []
        for line in out.splitlines():
            m = DUMPED.match(line)
            if m:
                p = tools.inside(self.s.repo, m.group(1))
                if p is not None:
                    frames.append(
                        f"{p.relative_to(self.s.repo).as_posix()}:{m.group(2)}: in {m.group(3)}"
                    )
            elif frames and not line.strip():
                break  # the first thread's stack: the one running the test
        if not frames:
            return ""
        frames.reverse()  # faulthandler: most recent first; pytest: last
        return "\n".join([f"_____ {rel} _____", *frames,
                          f"E   TimeoutError: the test ran past {STUCK} seconds here"])  # fmt: skip

    def tried(self, t: Target, run: int, ask) -> tuple[str, bool, str, int]:
        """(the code it gave, whether its tests pass, what they said, how
        many tests still fail)."""
        wrong = (
            f"What is wrong:\n{self.s.shown(self.issue[:WORDS_MOST])}\n\n"
            if self.issue
            else ""
        )
        text = (f"{TASK}\n\n{wrong}What fails:\n{self.s.shown(t.failure)}\n\n"
                f"The code, from {t.rel}:\n```python\n{self.s.shown(t.source())}\n```\n\n")  # fmt: skip
        used = uses(t)
        if used:
            text += f"What it uses, for reading only:\n```python\n{self.s.shown(used)}\n```\n\n"
        hint = near(t.failure, t.source() + "\n" + used)
        if hint:
            text += hint + "\n\n"
        text += ASK
        # the reply is the whole function: cut short, it can't be right
        self.recalled = False
        whole, left = tokens(t.source(), 4), self.s.window - tokens(text, 4)
        if whole > left:
            return "", False, (f"not asked: {t.name} is about {whole:,} tokens to write out, and "
                               f"the model's window has {max(0, left):,} left"), 0  # fmt: skip
        self.room = max(self.s.sizes["fix reply"],
                        min(self.s.window - tokens(text), tokens(t.source()) * 5 // 4 + 200))  # fmt: skip
        code = code_of(ask(text, run))
        if not re.search(rf"\bdef\s+{re.escape(t.name)}\s*\(", code):
            return code, False, f"it didn't answer with {t.name}", 0
        return (code, *self.tested(t, code))

    def tested(self, t: Target, code: str) -> tuple[bool, str, int]:
        """CODE in the function's place, compiled and tested; the file put
        back. It passes when every test passes, or when it compiles, no test
        fails that didn't before, fewer fail, and this task's test is not
        among them: another bug's test in the same file may still fail. With
        no test of its own (a suspect), one of the tests asked for must pass:
        others that reach the file may fail for reasons nobody asked about
        (2026-12-28: an `if` to `if not` in sympy's parser quieted three such
        tests and was kept in 3 tasks of 18, the asked ones failing still)."""
        if self.gate and self.failed:
            self.recalled = False
            good, words = self.helps(t, code)
            if not good:
                return False, words, 0
        if self.gate:
            self.base, self.gate = self.based(t), False
        before = t.p.read_text(encoding="utf-8")
        # first, alone, the tests that decide most tries: this task's own
        # (a try that leaves it failing fails), or, with none, every test
        # that failed before (a try that leaves them all failing fails)
        mine = sorted(i for i in self.base if own(i, t.test)) if t.test else []
        first = mine or sorted(self.base)
        key = self.state(t, code, first)
        self.recalled = key in self.tried_before
        if self.recalled:
            return self.tried_before[key]
        with trial(self.s, t.p, t.put(code)):
            ok, words = self.judged(t.rel, first)
            if HUNG in words and not self.hung and t.rel not in self.apart:
                # with nothing failing early, the tests ran on past the limit:
                # whether they would have before says if the try did it
                written(t.p, before)
                self.set_apart(t.rel, ran_files(words))
                written(t.p, t.put(code))
                ok, words = self.judged(t.rel, first)
            after = failed_ids(words)
            # hook-checks runs the test files that import REL itself; a file
            # of FIRST that reaches it through another module never ran, pass
            # or fail: "fewer fail" is no keep while this task's test is
            # unseen (2026-12-27: a None to False in sympy's __repr__ was
            # kept so, and the task's 4 failing were 4 still)
            for f in sorted({i.split("::")[0] for i in first} - ran_files(words)):
                good, w = self.checks(f)
                if not good:
                    ok, words = False, f"{words}\n{w}"
                    after |= failed_ids(w)
            asked = self.asked & self.base
            idle = not mine and bool(asked) and asked <= after
            if not ok and not mine and not idle and after and after < self.base:
                # some passed that failed before: only the whole file says
                # whether it fixed them without breaking another
                ok, words = self.judged(t.rel)
                # and what fails in a file of FIRST that run doesn't reach
                ran = ran_files(words)
                unseen = {i for i in after if i.split("::")[0] not in ran}
                ok, after = ok and not unseen, failed_ids(words) | unseen
        if ok or "doesn't compile" in words:
            got = ok, words, 0
        else:
            still = [i for i in after if t.test and own(i, t.test)]
            good = (bool(after) and after < self.base and not still and not idle
                    and HUNG not in words)  # fmt: skip
            got = good, words, len(after)
        if not got[0] and not self.hung and len(self.tried_before) < TRIED_BEFORE:
            self.tried_before[key] = (
                got  # tests that hang may not fail the same way twice
            )
        return got

    def state(self, t: Target, code: str, first: list[str]) -> str:
        """What decides a try: the file with CODE in place, the rest of the
        repository's Python files, the tests asked and what failed before.
        A model that undoes its own edit puts a file back as it was, and the
        tries that failed on it then would fail again."""
        if t.rel not in self.around:
            h = hashlib.sha256()
            for f in sorted(t.repo.rglob("*.py")):
                if f != t.p and ".rat" not in f.parts and "__pycache__" not in f.parts:
                    h.update(
                        f.relative_to(t.repo).as_posix().encode()
                        + b"\0"
                        + f.read_bytes()
                        + b"\0"
                    )
            self.around[t.rel] = h.hexdigest()
        return hashlib.sha256("\0".join(
            [t.rel, t.put(code), self.around[t.rel], *first, "|", *sorted(self.base), "|",
             *sorted(self.asked), "|", t.test]
        ).encode()).hexdigest()  # fmt: skip

    def trimmed(self, t: Target, code: str, left: int) -> str:
        """CODE, a model's passing fix, with no comment it added and none of
        its changes the tests pass without: each undone in turn and tested,
        till a round undoes none or TRIM tests ran."""
        before = textwrap.dedent(t.source()) + "\n"
        code = textwrap.dedent(code)
        code = code if code.endswith("\n") else code + "\n"
        out, dropped = uncommented(before, code)
        ops = pieces(before, out)
        changes = [k for k, o in enumerate(ops) if o[0] != "equal"]
        back: set[int] = set()
        ran = 0
        while len(changes) - len(back) > 1 and ran < TRIM:
            undid = False
            for k in changes:
                if k in back or len(changes) - len(back) == 1 or ran >= TRIM:
                    continue
                trial = undone(before, out, ops, back | {k})
                try:
                    compile(trial, "<trim>", "exec")
                except SyntaxError:
                    continue
                ran += 1
                ok, _, n = self.tested(t, trial)
                if ok and n <= left:
                    back.add(k)
                    undid = True
            if not undid:
                break
        out = undone(before, out, ops, back)
        dead = set(self.unread(t, out))
        cut = 0
        for first, last in unread_sets(out, dead):
            if ran >= TRIM:
                break
            lines = out.splitlines(keepends=True)
            trial = "".join(lines[: first - 1] + lines[last:])
            try:
                compile(trial, "<trim>", "exec")
            except SyntaxError:
                continue
            ran += 1
            ok, _, n = self.tested(t, trial)
            if ok and n <= left:
                out, cut = trial, cut + 1
        if dropped or back or cut:
            said = (
                [f"{dropped} comment{'s' * (dropped != 1)} it added"] if dropped else []
            )
            if back:
                said.append(
                    f"{len(back)} of its {len(changes)} changes the tests pass without"
                )
            if cut:
                said.append(
                    f"{cut} line{'s' * (cut != 1)} setting a name nothing reads"
                )
            self.s.say(f"  trim   took out {' and '.join(said)}")
        return out

    def least(self, t: Target, code: str, left: int, ask) -> str:
        """CODE, a model's passing fix; when it still changes more than
        SMALLER lines, the model is asked once more, with the code as it was
        and CODE beside it, for the least change that passes the same; that
        one, when its tests pass and it changes fewer lines, else CODE."""
        was = textwrap.dedent(t.source())
        n = seat.lines_changed(was, textwrap.dedent(code))
        if n <= SMALLER:
            return code
        text = (f"{LEAST}\n\nThe code as it was, from {t.rel}:\n```python\n"
                f"{self.s.shown(was)}\n```\n\nThis rewrite of it passes the tests:\n"
                f"```python\n{self.s.shown(textwrap.dedent(code))}\n```\n\n"
                "Make the fewest changes to the code as it was that pass the same "
                "tests: keep every line of it you can, and change only the lines "
                f"the bug is in.\n\n{ASK}")  # fmt: skip
        try:
            small = code_of(ask(text, 0))
        except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
            self.s.say(f"  least  the model didn't answer ({e.__class__.__name__})")
            return code
        if not re.search(rf"\bdef\s+{re.escape(t.name)}\s*\(", small):
            self.s.say(f"  least  it didn't answer with {t.name}; the rewrite stays")
            return code
        m = seat.lines_changed(was, textwrap.dedent(small))
        if m >= n:
            self.s.say(
                f"  least  its answer changes {m} lines, not fewer; the rewrite stays"
            )
            return code
        ok, _, still = self.tested(t, small)
        if not ok or still > left:
            self.s.say(
                f"  least  its {m}-line change fails; the {n}-line rewrite stays"
            )
            return code
        self.s.say(
            f"  least  asked once more: {m} line{'s' * (m != 1)} changed in place "
            f"of {n}, and it passes"
        )
        return small

    def stage(
        self, t: Target, tries: list[tuple[str, str]], until: float | None = None
    ) -> list[tuple[str, bool, int]]:
        """Each (label, code) tested and said; the one that leaves the fewest
        tests failing, then one that leaves no name set and never read
        (`unread`), first of equals, as [(code, True, left)], or []. A pass
        that leaves such a name doesn't end the stage: the rest are tried
        for one that doesn't. Past UNTIL (time.monotonic's), none is begun,
        and `cut` says so."""
        best, rank, again, self.cut = None, None, 0, False
        for label, code in tries:
            if until is not None and time.monotonic() > until:
                self.cut = True
                break
            ok, _, left = self.tested(t, code)
            if self.recalled:
                again += 1
                continue
            self.s.say(f"  {label}: " + ("fails" if not ok else "passes" if not left
                                         else f"passes, {left} other still failing"))  # fmt: skip
            if not ok:
                continue
            clean = not self.unread(t, code)
            if rank is None or (left, not clean) < rank:
                best, rank = (code, True, left), (left, not clean)
            if not left and clean:
                break
        if again:
            self.s.say(
                f"  again  {again} that failed before on the code as it is now, not run again"
            )
        return [best] if best else []

    def loose(self, t: Target, code: str) -> list[str]:
        """The other one-token and one-statement changes to the lines CODE
        changed that pass as well, at most LOOSE_SAID of LOOSE tried: when
        there are any, the tests don't decide those lines, and CODE passing
        them says less than that it is right."""
        before = (textwrap.dedent(t.source()) + "\n").splitlines()
        fixed = textwrap.dedent(code)
        fixed = fixed if fixed.endswith("\n") else fixed + "\n"
        lines = fixed.splitlines()
        mine = {j for op, _, _, j1, j2 in
                difflib.SequenceMatcher(None, before, lines).get_opcodes()
                if op != "equal" for j in range(j1, max(j2, j1 + 1))}  # fmt: skip
        out: list[str] = []
        tried = 0
        seen = {t.put("\n".join(before) + "\n"), t.put(fixed)}
        for a, b, c in swaps(fixed) + edits(fixed, attrs_of(t.p, t.line)):
            if tried >= LOOSE or len(out) >= LOOSE_SAID:
                break
            ops = difflib.SequenceMatcher(None, lines, c.splitlines()).get_opcodes()
            where = {i for op, i1, i2, _, _ in ops if op != "equal"
                     for i in range(i1, max(i2, i1 + 1))}  # fmt: skip
            if not where or not where <= mine or t.put(c) in seen:
                continue
            seen.add(t.put(c))
            tried += 1
            ok, _, left = self.tested(t, c)
            if ok and not left:
                out.append(f"`{a}` to `{b}`")
        return out

    def unread(self, t: Target, code: str) -> list[str]:
        """The names CODE sets and never reads that the function before it
        didn't leave so: one it read before and stopped reading (a loop's
        variable a change stopped using), or one the fix added and never
        uses. Either says the change is likelier wrong, or more than the
        fix needs."""
        read, sets = names_of(t.source())
        now, sets_now = names_of(code)
        dead_before = sets - read
        return sorted(n for n in sets_now - now - dead_before if n != "_")

    def said_loose(self, t: Target, code: str) -> None:
        """What `loose` and `unread` find in the fix about to be shown."""
        also = self.loose(t, code)
        if also:
            self.s.say("  loose  the tests don't decide this line: " + "; ".join(also)
                       + " pass" + "es" * (len(also) == 1)
                       + " too, so passing them doesn't say it's right")  # fmt: skip
        gone = self.unread(t, code)
        if gone:
            self.s.say("  loose  it leaves " + ", ".join(f"`{n}`" for n in gone)
                       + " set and never read, which the tests don't notice")  # fmt: skip

    def nearest(self, tries: list[tuple[str, str, str]]) -> list[tuple[str, str, str]]:
        """TRIES (the line, the line changed, the code) with those on a line an
        edit just wrote (`near`) first, each kept in its order: after an edit
        leaves tests failing, the lines it wrote are the likeliest fault, and
        EVERY and STATEMENTS cap how many are tried."""
        if not self.near:
            return list(tries)
        return sorted(tries, key=lambda x: x[0].strip() not in self.near)

    def based(self, t: Target) -> set[str]:
        """What fails before any try: the same for every function of a file
        till a fix is written, so run once a file."""
        if t.rel not in self.bases:
            words = self.judged(t.rel)[1]
            if HUNG in words and not self.hung and t.rel not in self.apart:
                self.set_apart(t.rel, ran_files(words))
                words = self.judged(t.rel)[1]
            base = failed_ids(words)
            # an asked test file that reaches REL only through another
            # module isn't among those run for it: what fails there before
            # is part of what a try may not add to
            for f in sorted(set(self.tests) - ran_files(words)):
                base |= failed_ids(self.checks(f)[1])
            self.bases[t.rel] = base
        return self.bases[t.rel]

    def helps(self, t: Target, code: str) -> tuple[bool, str]:
        """(whether CODE makes a test that failed pass, what those tests
        say), from the tests that failed alone. A file at a big project's
        core is reached by twenty test files, and what fails in them before
        is minutes to learn: not for an answer that mends nothing
        (2026-12-28: four functions took sympy-22005's 40 minutes)."""
        after = t.put(code)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # the repository's own odd escapes
            try:
                compile(after, t.rel, "exec", dont_inherit=True)
            except (SyntaxError, ValueError) as e:
                return False, f"{t.rel} doesn't compile: {e}"
        words = ""
        with trial(self.s, t.p, after):
            for f in sorted({i.split("::")[0] for i in self.failed}):
                mine = {i for i in self.failed if i.split("::")[0] == f}
                ok, words = self.checks(f, sorted(mine))
                left = failed_ids(words)
                # an id with no test in it: the file itself couldn't be loaded
                if ok or (left and all("::" in i for i in left) and mine - left):
                    return True, words
        return False, words

    def one(self, t: Target, once: bool = False) -> bool:
        """T, tried: code's own fixes, then the model. ONCE: only a fix you
        allowed before and code's own near name, then the first rung once."""
        say = self.s.say
        say(f"  task   {t.name} in {t.rel}:{t.first}")
        self.unfixed = False  # set when no try passed, not when you said no
        # asked once, what fails before is run only for an answer that helps
        self.base, self.gate = (set(), True) if once else (self.based(t), False)
        # the fixes no model is needed for, unless the sweep tried them here
        code_only = not self.model_only and t.key not in self.swept
        found = self.book(t) if code_only else []
        kept = [(f"book   {lb}", c) for lb, c, starter in found if not starter]
        own = [
            (f"code   '{o}' to '{n}'", c)
            for o, n, c in renamed(t.failure, t.source(), uses(t))
            if code_only
        ]
        shapes = [(f"shape  {lb}", c) for lb, c, starter in found if starter]
        listed = {t.put(c) for _, c in kept + own + shapes}
        every = [(f"swap   `{a}` to `{b}`", c)
                 for a, b, c in self.nearest(swaps(textwrap.dedent(t.source()) + "\n"))
                 if code_only and t.put(c) not in listed][:EVERY]  # fmt: skip
        listed |= {t.put(c) for _, c in every}
        stmts = [(f"edit   `{a}` to `{b}`", c)
                 for a, b, c in self.nearest(edits(textwrap.dedent(t.source()) + "\n",
                                                   attrs_of(t.p, t.line)) if code_only else [])
                 if t.put(c) not in listed][:STATEMENTS]  # fmt: skip
        if once:
            shapes, every, stmts = [], [], []
        got: list[
            tuple[str, bool, int]
        ] = []  # (code, passes, how many tests still fail)
        booked = False
        until = time.monotonic() + CODE_SECONDS
        stages = ((kept, "a kept fix passes"), (own, "code's own fix passes"),
                  (shapes, "a fix most people make passes"),
                  (every, "a one-token change passes"),
                  (stmts, "a change of one statement passes"))  # fmt: skip
        for k, (stage, why) in enumerate(stages):
            got = self.stage(t, stage, until)
            if got:
                booked = stage is kept
                say(f"  no model was asked: {why}")
                break
            if time.monotonic() > until:
                if self.cut or any(rest for rest, _ in stages[k + 1 :]):
                    say(f"  enough code's own tries took their {CODE_SECONDS}s here; "
                        "the rest aren't run")  # fmt: skip
                break
        asked = 0
        rungs = self.rungs[:1] if once else self.rungs
        for i, (name, ask, runs) in enumerate([] if got else rungs):
            if i:
                say(
                    f"  climb  no run of {self.rungs[i - 1][0]} fixed {t.name}; {name} next"
                )
            # the first run is greedy: asked the same again, it says the same
            begin = int(i == 0 and runs > 1 and not once and t.key in self.asked_once)
            for run in range(begin, 1 if once else runs):
                try:
                    code, ok, words, left = self.tried(t, run, ask)
                except TimeoutError:
                    # it is there, and slow: this function's try, not the end
                    say(
                        f"  run {run + 1}  no answer in {ANSWER // 60} minutes; no more runs of it here"
                    )
                    break
                except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
                    say(f"  the model didn't answer: {name} ({e.__class__.__name__})")
                    if i == len(rungs) - 1 and not any(ok for _, ok, _ in got):
                        return False
                    break
                asked += 1
                if once:
                    self.asked_once.add(t.key)
                got.append((code, ok, left))
                said = "passes" if ok and not left else f"passes, {left} other still failing" if ok else (
                    words.splitlines()[0][:120] if words else "fails")  # fmt: skip
                say(
                    f"  run {run + 1}  {said}"
                    + (" (failed before, not run again)" if self.recalled else "")
                )
            if any(ok for _, ok, _ in got):
                break
        before = t.p.read_text(encoding="utf-8")
        passing = [t.put(c) for c, ok, _ in got if ok]
        if not passing:
            say(f"  no run fixed {t.name}; nothing was changed")
            self.unfixed = True
            return False
        still = {t.put(c): masks(t.failure, c) for c, ok, _ in got if ok}
        dead = {t.put(c): bool(self.unread(t, c)) for c, ok, _ in got if ok}
        left = {t.put(c): n for c, ok, n in got if ok}
        # Fewest tests still failing; then one that reads what is there; then
        # the fix most runs agree on; then among equals the one that changes least.
        after = max(
            dict.fromkeys(passing),
            key=lambda a: (
                -left[a],
                not still[a],
                not dead[a],
                passing.count(a),
                -changed(before, a),
            ),
        )
        agree = passing.count(after)
        chosen = next(c for c, ok, _ in got if ok and t.put(c) == after)
        notes = still[after]
        if asked:
            chosen = self.trimmed(t, chosen, left[after])
            chosen = self.least(t, chosen, left[after], ask)
            after = t.put(chosen)
        blocked = self.held(t, before, after)
        if blocked:
            say(f"  blocked {blocked}")
            return False
        if asked:
            say(f"  {len(passing)} of {asked} runs pass; {agree} gave this fix")
        self.said_loose(t, chosen)
        for n in notes:
            say(
                f"  note   it still reads '{n}', which isn't there: it passes by a default"
            )
        if not self.s.allowed(seat.diff(t.rel, before, after)):
            say("  not changed")
            return False
        was = textwrap.dedent(t.source())
        written(t.p, after)
        self.bases.clear()
        self.around.clear()
        self.asked_once.clear()
        self.graph = None
        if not booked:
            self.keep(t, was, textwrap.dedent(chosen))
        return True

    def suspected(
        self, said: str, done: set, why: str = "places no failure"
    ) -> list[Target]:
        """When no trail places a failure: Willow's suspects, the functions
        the failing tests ran and the passing ones didn't, as one target and
        the next ones as its up, each given the first failure."""
        if self.hung:
            # suspects runs every test to its end, and one of them never ends:
            # it would wait out its own limit (300s) and give nothing
            self.s.say(
                "  suspects not asked: the tests hang, so their run would never end"
            )
            return []
        out: list[Target] = []
        ranks: list[dict] = []
        # the count of failing tests would have the others outvote the one the
        # task is about
        about = self.fits(said)[0]
        rows = self.fitted(said, done)[:SWEEP] if about else self.ran(said, SWEEP, done)
        for t, g in rows:
            t.why = f"{t.name} is the next suspect"
            out.append(t)
            g["at"] = f"{t.name} in {t.rel}:{t.first}"
            ranks.append(g)
        if not out:
            return []
        by = f"how they fit {about}" if about else "the tests that ran them"
        self.s.say(f"  trail  {why}; the suspects, by {by}:")
        for g in ranks[: UP + 1]:
            self.s.say(f"         {g['score']:.2f}  {g['at']}  ({g['failed']} failing "
                       f"ran it, {g['passed']} passing)")  # fmt: skip
        out[0].up = out[1 : UP + 1]
        out[0].rest = out[UP + 1 : SWEEP]
        return out[:1]

    def fits(self, said: str) -> tuple[str, str, str]:
        """(name, failure, code) of the failing test the task is about: with
        the task's words and several failing, the one whose own code they fit
        best, else the first, its name left out: no words chose it. The others may fail for a reason of their own
        (2026-12-29, sympy-15609: this Python breaks two parser tests, and
        fix gave its time to the parser)."""
        fs = [(n, "\n".join(ls).strip()) for n, ls in failures(said)]
        if not fs:
            return "", said.strip(), ""
        ids, codes, read = failed_ids(said), [], {}
        for name, _ in fs:
            code = ""
            for tid in sorted(i for i in ids if own(i, name)):
                p = tools.inside(self.s.repo, tid.split("::")[0])
                if p is None or not p.is_file():
                    continue
                if p not in read:
                    read[p] = tests_in(p), p.read_text(encoding="utf-8").splitlines()
                if at := read[p][0].get(name.partition("[")[0]):
                    code = "\n".join(read[p][1][at[0] - 1 : at[1]])
                    break
            codes.append(code)
        order = by_words(self.issue, codes) if self.issue and len(fs) > 1 else []
        k = order[0] if order else 0
        return fs[k][0] if order else "", fs[k][1], codes[k]

    def ran(self, said: str, most: int, done: set) -> list[tuple[Target, dict]]:
        """(target, suspects' row) of the functions the failing tests ran, at
        most MOST, in suspects' order, each given the first failure."""
        py = ["--python", self.s.python] if self.s.python else []
        got = self.s.rt.willow(SUSPECTS, "--repo", self.s.repo, *py, "--json", "--most", str(most),
                               *self.tests, root=self.s.root, **self.s.cap)  # fmt: skip
        if got.returncode == 2:
            self.s.say(f"  suspects {got.stderr.strip()}")
        if got.returncode != 0:
            return []
        failure = self.fits(said)[1]
        out, read = [], {}  # each file parsed once
        for g in json.loads(got.stdout):
            p = tools.inside(self.s.repo, g["path"])
            if p is None or not p.is_file():
                continue
            if p not in read:
                read[p] = {(f.name, span(f)[0]): f for f in defs(p)}
            fn = read[p].get((g["name"], g["line"]))
            if fn is not None and (p, g["line"]) not in done:
                out.append((Target(self.s.repo, p, fn, failure), g))
        return out

    def long(self, t: Target) -> int:
        """About how many tokens T is to write out, when that is more than
        the first ask waits for; else 0."""
        n = tokens(t.source(), 4)
        return n if n > self.s.sizes["fix reply"] else 0

    def fitted(self, said: str, done: set) -> list[tuple[Target, dict]]:
        """What the failing tests ran, as `ran` gives it: the one the task's
        words fit best (of those short enough to ask of now), then in the
        order the failing test the task is about fits them, by its code and
        its failure. On 50 sympy tasks (2026-12-30) a function the real fix
        changes was among the first eight in 27 by the task's words, 35 by
        the test; the task's own first is kept for the bug it names and its
        test doesn't."""
        rows = self.ran(said, EVERYONE, done)
        texts: dict = {}
        for t, _ in rows:
            if t.p not in texts:
                texts[t.p] = t.p.read_text(encoding="utf-8").splitlines()
        codes = [
            f"{t.rel} {t.name} {t.name}\n" + "\n".join(texts[t.p][t.first - 1 : t.last])
            for t, _ in rows
        ]
        _, failure, code = self.fits(said)
        task = by_words(self.issue, codes)
        test = by_words(f"{code}\n{failure}", codes) if code else []
        n = next((k + 1 for k, i in enumerate(task) if not self.long(rows[i][0])), 0)
        return [rows[i] for i in dict.fromkeys(task[:n] + test + task)]

    def worded(self, said: str) -> list[Target]:
        """The first of `fitted`, up to WORDED to ask of now; the long ones
        met on the way wait and aren't counted. None when the tests hang."""
        out, now = [], 0
        for t, _ in self.fitted(said, set()) if not self.hung else []:
            if now == WORDED:
                break
            now += not self.long(t)
            out.append(t)
        return out

    def asked_by_words(self, said: str) -> bool | None:
        """Each function the task's words rank first, tried once; True once
        one is fixed, None when you said no to a fix, a hook held it or no
        model answered, any of which ends it."""
        ts = self.worded(said)
        self.failed = failed_ids(said)
        if ts:
            now = sum(not self.long(t) for t in ts)
            self.s.say(f"  words  the {now} function{'' if now == 1 else 's'} the failing tests ran that the "
                       "task and its test fit best, the model asked once of each:")  # fmt: skip
        for t in ts:
            # written out at a laptop's 3 tokens a second, sympify is 15
            # minutes: long ones wait for the runs that follow the trail
            long = self.long(t)
            if long:
                self.s.say(
                    f"  later  {t.name} in {t.rel}: about {long:,} tokens to write out"
                )
                continue
            self.unfixed = True
            if self.one(t, once=True):
                return True
            if not self.unfixed:
                return None
        return False

    def sweep(self, t: Target) -> bool:
        """The fixes no model is needed for (the book, code's own, the
        starter shapes), on T, its up and the suspects below them, before a
        model is asked of any: they cost seconds, not a model's runs."""
        if self.model_only:
            return False
        ts = [t, *t.up, *t.rest]
        self.s.say(
            f"  sweep  the fixes no model is needed for, on {len(ts)} suspects first"
        )
        rungs, self.rungs = self.rungs, []
        try:
            for u in ts:
                if u.key in self.swept:
                    continue
                fixed = self.one(u)
                self.swept.add(u.key)
                if fixed:
                    return True
        finally:
            self.rungs = rungs
        return False

    def book(self, t: Target) -> list[tuple[str, str, bool]]:
        """(what it is, function, whether a starter shape) of each fix
        fix-book replays on this one: the kept rows, then the starter shapes."""
        with tempfile.TemporaryDirectory() as d:
            f, c, u = (Path(d) / n for n in ("failure", "code", "uses"))
            f.write_text(t.failure, encoding="utf-8")
            c.write_text(textwrap.dedent(t.source()), encoding="utf-8")
            u.write_text(uses(t), encoding="utf-8")
            at = [int(n) for n in re.findall(rf"^{re.escape(t.rel)}:(\d+):", t.failure, re.M)
                  if t.first <= int(n) <= t.last]  # fmt: skip
            line = ["--line", str(at[-1] - t.first + 1)] if at else []
            got = self.s.rt.willow(BOOK, "try", "--box", self.s.box, "--failure", f,
                                   "--code", c, "--uses", u, *line, "--json", root=self.s.root)  # fmt: skip
        if got.returncode == 2:
            self.s.say(f"  book   {got.stderr.strip()}")
        if got.returncode != 0:
            return []
        return [
            (f"row {g['row']}", g["code"], False) if g["row"] is not None
            else (f"{g['starter']} ({g['count']} human fixes)", g["code"], True)
            for g in json.loads(got.stdout)
        ]  # fmt: skip

    def keep(self, t: Target, before: str, after: str) -> None:
        """The fix you allowed, kept in the book by its shape."""
        with tempfile.TemporaryDirectory() as d:
            f, b, a = (Path(d) / n for n in ("failure", "before", "after"))
            f.write_text(t.failure, encoding="utf-8")
            b.write_text(before, encoding="utf-8")
            a.write_text(after, encoding="utf-8")
            got = self.s.rt.willow(BOOK, "keep", "--box", self.s.box, "--failure", f,
                                   "--before", b, "--after", a, "--where", t.rel, root=self.s.root)  # fmt: skip
        said = (got.stdout if got.returncode == 0 else got.stderr).strip().splitlines()
        self.s.say(f"  kept   {said[0] if said else f'exit {got.returncode}'}")

    def held(self, t: Target, before: str, after: str) -> str | None:
        """hook-guard and hook-leaks on the change, as an Edit."""
        call = {"tool_name": "Edit", "tool_input": {"file_path": str(t.p), "old_string": before,
                                                    "new_string": after}}  # fmt: skip
        for h in ("hook-guard", "hook-leaks"):
            code, _, err = self.s.hook(h, "PreToolUse", call)
            if code != 0:
                return f"{h}: {err.strip() or f'exit {code}'}"
        return None

    def walk(self, t: Target, done: set) -> bool:
        """T, and when no try fixes it, the ones in its up, in turn."""
        done.add(t.key)
        fixed = self.one(t)
        for above in t.up if not fixed and self.unfixed else []:
            if above.key in done:
                continue
            self.s.say(
                f"  up     no try fixed {t.name}; {above.why or above.name + ' calls it'}"
            )
            done.add(above.key)
            fixed = self.one(above)
            if fixed or not self.unfixed:
                break
        return fixed

    def callees(self, t: Target, done: set) -> list[Target]:
        """What T calls, by Willow's call-graph, in the order it calls them:
        a function that handed T a wrong value has returned, so no traceback
        shows it. The repository's own code, never a test."""
        import runtime

        if self.graph is None:
            cg = runtime.load(self.s.root, CALL_GRAPH, "willow_call_graph")
            self.graph = cg.graph(self.s.repo)
        me = self.graph.get(f"{t.rel}:{t.line}")
        out: list[Target] = []
        for k in me.calls if me else []:
            callee = self.graph[k]
            p = tools.inside(self.s.repo, callee.path)
            if p is None or not p.is_file() or seat.is_test(p.relative_to(self.s.repo)):
                continue
            fn = next((f for f in defs(p) if f.lineno == callee.line), None)
            if fn is None or (p, span(fn)[0]) in done:
                continue
            u = Target(self.s.repo, p, fn, t.failure, t.test)
            u.why = f"{t.name} calls {u.name}"
            out.append(u)
        return out[:DOWN]

    def down(self, t: Target, done: set) -> bool:
        """When no try fixed T or its up: the fixes no model is needed for,
        on what T calls, each in turn. A model is asked only of the suspects
        after, which the tests that ran each function rank: a callee is
        named by the code, not by the failure."""
        if self.model_only:
            return False
        rungs, self.rungs = self.rungs, []
        try:
            for u in self.callees(t, done):
                if u.key in self.swept:
                    continue
                self.s.say(f"  down   no try fixed {t.name}; {u.why}")
                fixed = self.one(u)
                self.swept.add(u.key)
                if fixed or not self.unfixed:
                    return fixed
        finally:
            self.rungs = rungs
        return False

    def go(self) -> int:
        say = self.s.say
        n, said = self.failing()
        say(
            f"rat fix in {self.s.repo}, {self.s.model}: {n} test{'' if n == 1 else 's'} fail"
        )
        done: set = set()
        for _ in range(TASKS):
            if not n:
                say("  every test asked for passes")
                return 0
            if self.issue and self.rungs and not self.model_only:
                by = self.asked_by_words(said)
                if by is None:
                    return 42
                if by:
                    n, said = self.failing()
                    say(f"  now    {n} test{'' if n == 1 else 's'} fail")
                    continue
            about = self.fits(said)[0]
            if about and about != failures(said)[0][0]:
                say(
                    f"  about  {about}, of the failing tests the one the task's words fit"
                )
            ts = [t for t in targets(self.s.repo, said, about) if t.key not in done]
            # a trail of another test's says nothing of the one it is about
            other = ts if about and not any(t.test == about for t in ts) else []
            placed = bool(ts) and not other
            if not placed:
                ts = self.suspected(said, done)
            if not ts and other:
                ts, placed = other, True
            if not ts:
                ts = [t for t in spawned(self.s.repo, said) if t.key not in done]
                if ts:
                    say(f"  trail  the failing test runs {ts[0].rel} in a process of its "
                        f"own; {ts[0].name} is what runs there")  # fmt: skip
            if not ts:
                say("  what fails lands in no function of the repository's own code")
                return 42
            fixed = (not placed and self.sweep(ts[0])) or self.walk(ts[0], done)
            if not fixed and self.unfixed and placed:
                fixed = self.down(ts[0], done)
            if not fixed and self.unfixed and placed:
                # the trail pointed past the bug: the tests that ran each
                # function say where else to look
                more = self.suspected(said, done, "no try fixed what it points at")
                if more:
                    fixed = self.sweep(more[0]) or self.walk(more[0], done)
            if not fixed:
                return 42
            n, said = self.failing()
            say(f"  now    {n} test{'' if n == 1 else 's'} fail")
        return 42 if n else 0


def main(argv: list[str]) -> int:
    import runtime

    usage = ("fix --box BOX [--url URL --model NAME] [--layered MODEL --layers DIR "
             "--layered-python PY] [--to REPO] [--python PY] [--runs N] [--weights FILE] "
             "[--issue FILE] [--model-only] [TEST ...]"
             " | fix --box BOX --code-only [--to REPO] [--python PY] [--weights FILE] [TEST ...]")  # fmt: skip
    opts, tests, model_only, code_only = [], [], False, False
    it = iter(argv)
    for a in it:
        if a == "--model-only" and not model_only:
            model_only = True
        elif a == "--code-only" and not code_only:
            code_only = True
        elif a.startswith("--"):
            opts += [a, next(it, "")]
        else:
            tests.append(a)
    o = runtime.options(opts, {"--box", "--url", "--model", "--to", "--python", "--runs",
                               "--layered", "--layers", "--layered-python", "--weights",
                               "--issue"})  # fmt: skip
    served = {"--url", "--model"}
    layered = {"--layered", "--layers", "--layered-python"}
    if o is None or "--box" not in o or "" in o.values():
        return runtime.refuse(usage)
    # a server, a layered model, or both: a ladder, the server first; or,
    # code only, neither
    if code_only and "--issue" in o:  # its words are for the model to read
        return runtime.refuse(usage)
    if any(0 < len(want & set(o)) < len(want) for want in (served, layered)) or (
        bool((served | layered | {"--runs"}) & set(o)) if code_only else not (served | layered) & set(o)
    ) or (code_only and model_only):  # fmt: skip
        return runtime.refuse(usage)
    if not o.get("--runs", "3").isdigit() or not 1 <= int(o.get("--runs", "3")) <= 9:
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
    for k in ("--layered", "--layers"):
        if k in o and not Path(o[k]).is_dir():
            return runtime.refuse(f"{o[k]} is not a folder")
    if "--url" in o and not runtime.on_this_machine(o["--url"]):
        return runtime.refuse(f"{o['--url']} is not on this machine; nothing was sent")
    issue = ""
    if "--issue" in o:
        try:
            issue = Path(o["--issue"]).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            return runtime.refuse(
                f"{o['--issue']} can't be read ({e.__class__.__name__})"
            )
    for t in tests:
        p = tools.inside(repo, t)
        if p is None or not p.is_file():
            return runtime.refuse(f"{t} is not a file of {repo}")
    why = runtime.untestable(o.get("--python", ""))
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
    if not tests:
        tests = seat.test_files(repo)
    named = ""
    if "--weights" in o:
        card, why = seat.carded(box, o["--weights"], root)
    elif "--model" in o:  # an Ollama tag with a card runs as its card sets
        card, why, named = seat.card_for(box, o["--model"], root)
    else:
        card, why = {}, ""
    if why:
        return runtime.refuse(why)
    if named:
        print(f"  card   {named}'s card" + ("" if card else ", which sets nothing yet"))
    memory = card.get("test memory", runtime.memory() // 2 or None)
    runs, rungs = int(o.get("--runs", card.get("fix runs", 3))), []
    if "--url" in o:
        url, name = o["--url"], o["--model"]
        rungs.append((name, lambda text, run: post(url, name, text, run, f.room), runs))
    if "--layered" in o:
        model, layers = Path(o["--layered"]).resolve(), Path(o["--layers"]).resolve()
        ask = Layered(o["--layered-python"], root, model, layers)
        rungs.append((f"{model.name} (a layer at a time)", ask, 1))
        if runs > 1 and len(rungs) == 1:  # greedy: every run would be the first
            print("  layered answers greedily, so one run, not "
                  f"{runs}: the rest would be the same")  # fmt: skip
    if code_only:
        s = seat.Seat(repo, box, root, "no model", "code only",
                      python=o.get("--python", ""), memory=memory)  # fmt: skip
        ends()
        recover(s)
        return Fix(s, 0, tests, False, []).go()
    where = o.get("--url") or f"{Path(o['--layers']).name}, a layer at a time"
    window = (seat.window_of(root, o["--url"], o["--model"], card)[0]
              if "--url" in o else card.get("context"))  # fmt: skip
    s = seat.Seat(repo, box, root, where, rungs[0][0], python=o.get("--python", ""),
                  memory=memory, window=window)  # fmt: skip
    ends()
    recover(s)
    f = Fix(s, rungs[0][2], tests, model_only, rungs, issue)
    code = f.go()
    s.told_where()
    return code
