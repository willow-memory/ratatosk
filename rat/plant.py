"""plant.py: bugs no one has seen, planted in code people wrote, for `rat
fix` to find blind. Python 3.9+, standard library only.

    python plant.py make --lib LIB --to DIR --python PY [--modules A,B] [--each N] [--seed S]
                         [--set tokens|statements]
    python plant.py run  --plants DIR --url URL --model NAME --python PY [--runs N] [--model-only]
                         [--part K/N [--left] [--past RESULTS.json ...]]
    python plant.py run  --plants DIR --code-only --python PY [--part K/N [--left] [--past RESULTS.json ...]]
    python plant.py sum  --plants DIR --model NAME [--model-only]
    python plant.py sum  --plants DIR --code-only

`make` takes modules of a Python standard library, LIB (an extracted
CPython source's Lib folder: written by people, and each with its own
tests), and plants bugs in them by undoing the fixes people make most: a fix
from True to False is planted as False back to True. Each fix is one that
human-written fixes in popular Python projects made, with how many times
(PySStuBs, CC BY 4.0, counted the way fix-book's starter shapes are). A
plant is kept only when the module's own tests, run by PY, fail on it; at
most N a module (2 by default), each of a different fix where it can. DIR
gets each module's clean copy and plants.json; no code of LIB is in rat.

With `--set statements` the plants are bigger than a token: a fix of one
statement, by PySStuBs' patterns, undone (an argument the fix added is
dropped, a name it chose is swapped for its look-alike, the variable or
`self` attribute it used is swapped for another of the function's, a call it
put around an expression is taken off, a method call it added is dropped,
an `and` it added to an `if` is dropped, two arguments it swapped are
swapped back), counted by the pattern. No one-token change undoes these.
`rat fix` tries changes of one statement of four of these kinds itself
(arguments swapped, a look-alike name, another variable or attribute), so
those measure finding the function; a dropped argument, call, method call
or `and` it can't put back, and those measure the model.

`run` gives each plant to `rat fix`, in a copy of its own with a new box,
answering y: what fails, the one function, the steps. It says per plant
how it went (fixed, and whether the line came back as it was; by the book,
code, a starter shape, a one-token change, a change of one statement or the
model; how many model calls) and writes
DIR/results-MODEL.json. With `--model-only` the model is asked alone, so a
plant that a starter shape undoes doesn't count for the model. With
`--code-only` no model is asked: the book, code's own fix, the starter
shapes, the one-token changes and the changes of one statement alone, written to
DIR/results-code-only.json. Every plant is one token, so a one-token change
undoes any plant whose function is reached.

`--part K/N` runs only the Kth of N parts, so a long run can go in pieces
that each end before a time limit; each part writes
DIR/results-MODEL-part-K-of-N.json and `sum` adds the parts up. The plants
are cut by Willow's test-shards: by how long each took in the RESULTS files
of an earlier run (their average, when more than one names it), longest
first, each to the part with the least so far, so the parts end about
together. A plant no earlier run has counts as the median of the others; with
no RESULTS each counts the same. Every plant is in exactly one part.
With `--left`, only the plants no part of this run has a result for yet are
cut, into N parts of their own: a run whose parts were too long goes on in
smaller ones, and `sum` adds those up with the rest.
"""

from __future__ import annotations

import ast
import io
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time
import tokenize
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODULES = ("base64", "calendar", "colorsys", "fractions", "getopt", "graphlib",
           "netrc", "quopri", "sched")  # fmt: skip
#: (the code before the fix, after it, how many human fixes made it); a plant
#: finds the after in correct code and puts the before back.
FIXES = (
    ("True", "False", 534), ("False", "True", 488), ("1", "2", 196), ("0", "1", 172),
    ("/", "//", 169), ("1", "0", 156), ("2", "1", 145), ("False", "None", 105),
    ("None", "False", 64), ("0", "None", 48), ("None", "0", 46), ("0", "- 1", 40),
    ("or", "and", 35), ("and", "or", 32), ("None", "True", 31), ("0", "False", 23),
    ("0", "2", 19), ("- 1", "0", 19), ("+", "-", 17), ("2", "0", 16),
    ("True", "None", 15), ("1", "True", 14), ("*", "/", 12), ("-", "+", 12),
    ("if", "if not", 57), ("if not", "if", 52),
)  # fmt: skip
STARTER_FLOOR = 15  # fix-book's starter shapes: fixes made 15 times or more
SKIP = {tokenize.NL, tokenize.COMMENT, tokenize.INDENT, tokenize.DEDENT,
        tokenize.ENDMARKER, tokenize.ENCODING, tokenize.NEWLINE}  # fmt: skip
#: the most memory a plant's tests, or the rat fix run on it, may take: a
#: planted bug can make a test grow without end, and the machine is shared
MEMORY = 3 * 1024**3


_NO_MODEL = {"a kept fix": "book", "code's own fix": "code", "a fix most people make": "starter shape",
             "a one-token change": "one-token change", "a change of one statement": "statement change"}  # fmt: skip


def credit(out: str, ok: bool, code_only: bool) -> str:
    """What fixed it, by the last row kept: the stages no model is needed for, or a model's runs.

    A run can keep a row that leaves tests failing, then another that ends them; the
    last is the one that fixed it, so a model's fix after a code row is the model's."""
    if "lands in no function" in out:
        return "not located"
    rows = [(m.start(), _NO_MODEL[m.group(1)]) for m in re.finditer(
        r"no model was asked: (" + "|".join(re.escape(k) for k in _NO_MODEL) + ")", out)]  # fmt: skip
    rows += [
        (m.start(), "model") for m in re.finditer(r"^  \d+ of \d+ runs pass", out, re.M)
    ]
    if rows:
        return max(rows)[1] if ok or max(rows)[1] != "model" else "none"
    return "unknown" if ok and code_only else "model" if ok else "none"


def capped() -> None:
    """In the child, before it runs: its memory held to MEMORY, so a test
    that grows without end fails with MemoryError instead of the machine
    killing whatever is biggest."""
    import resource

    resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))


CONFTEST = "import sys\nfrom pathlib import Path\n\nsys.path.insert(0, str(Path(__file__).resolve().parent))\n"


def said(fix: tuple) -> str:
    return f"{fix[0]} to {fix[1]}"


def tokens(code: str) -> list[tuple[str, int, int]]:
    """(text, start, end) of each token, by character offset."""
    starts, at = [0], 0
    for line in code.splitlines(keepends=True):
        at += len(line)
        starts.append(at)
    return [(t.string, starts[t.start[0] - 1] + t.start[1], starts[t.end[0] - 1] + t.end[1])
            for t in tokenize.generate_tokens(io.StringIO(code).readline)
            if t.type not in SKIP]  # fmt: skip


def bodies(code: str) -> list[tuple[int, int, str]]:
    """(first, last) character offsets and name of each function's body."""
    starts, at = [0], 0
    for line in code.splitlines(keepends=True):
        at += len(line)
        starts.append(at)
    out = []
    for n in ast.walk(ast.parse(code)):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.body:
            first = n.body[0]
            if isinstance(first, ast.Expr) and isinstance(
                getattr(first, "value", None), ast.Constant
            ):
                if len(n.body) == 1:
                    continue
                first = n.body[1]  # not the docstring
            out.append((starts[first.lineno - 1], starts[n.end_lineno], n.name))
    return out


def plants(code: str) -> list[dict]:
    """Every place a fix can be undone inside a function: the plant's
    offsets, what it puts there, and the fix it undoes."""
    toks, out = tokens(code), []
    inside = bodies(code)
    for fix in FIXES:
        bug, right = fix[0].split(), fix[1].split()
        for i in range(len(toks) - len(right) + 1):
            if [t[0] for t in toks[i : i + len(right)]] != right:
                continue
            a, b = toks[i][1], toks[i + len(right) - 1][2]
            if right == ["if"] and (i + 1 >= len(toks) or toks[i + 1][0] == "not"):
                continue  # `if not` is undone by the next fix, not this one
            where = [f for f in inside if f[0] <= a < f[1]]
            if not where:
                continue
            text = " ".join(bug)
            out.append({"start": a, "end": b, "bug": text.replace("- 1", "-1"),
                        "fix": said(fix), "count": fix[2], "function": where[-1][2],
                        "starter": fix[2] >= STARTER_FLOOR})  # fmt: skip
    return out


#: statement plants: (the fix that undoes it, how many human fixes made it),
#: from PySStuBs' patterns, counted by the pattern
PATTERNS = {"args": ("Same Function More Args", 9958),
            "name": ("Wrong Method/Function Name", 9092),
            "ident": ("Change Identifier Used", 8973),
            "around": ("Add Function Around Expression", 6363),
            "attr": ("Change Attribute Used", 5229),
            "method": ("Add Method Call", 3338),
            "if": ("More Specific If", 2443),
            "swap": ("Same Function Swap Args", 336)}  # fmt: skip
#: names a fix changes one for the other, either way
LOOKALIKE = [("min", "max"), ("append", "extend"), ("startswith", "endswith"),
             ("lstrip", "rstrip"), ("find", "rfind"), ("index", "rindex"),
             ("split", "rsplit"), ("upper", "lower"), ("floor", "ceil"),
             ("any", "all"), ("remove", "discard"), ("keys", "values"),
             ("isinstance", "issubclass"), ("insert", "append")]  # fmt: skip
#: a call the fix put around an expression: planted as the expression alone
AROUND = {"int", "str", "float", "len", "list", "tuple", "abs", "bool", "sorted",
          "set", "round", "repr", "bytes"}  # fmt: skip
#: a method with no arguments the fix added: planted as what it was called on
METHODS = {"strip", "lower", "upper", "copy", "rstrip", "lstrip", "items",
           "keys", "values"}  # fmt: skip


def statements(code: str) -> list[dict]:
    """Every place a statement fix can be undone inside a function: the
    plant's offsets, what it puts there, and the pattern of the fix it
    undoes. Each plant still compiles."""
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

    swap = {x: y for p in LOOKALIKE for x, y in (p, p[::-1])}
    out: list[dict] = []

    def add(fn, start: int, end: int, bug: str, kind: str) -> None:
        new = code[:start] + bug + code[end:]
        if new == code:
            return
        try:
            compile(new, "<plant>", "exec")
        except SyntaxError:
            return
        fix, count = PATTERNS[kind]
        out.append({"start": start, "end": end, "bug": bug, "fix": fix, "count": count,
                    "function": fn.name, "starter": False})  # fmt: skip

    tree = ast.parse(code)
    classes = {}
    for c in ast.walk(tree):
        if isinstance(c, ast.ClassDef):
            got = sorted({n.attr for n in ast.walk(c) if isinstance(n, ast.Attribute)
                          and isinstance(n.value, ast.Name) and n.value.id == "self"
                          and isinstance(n.ctx, ast.Store)})  # fmt: skip
            for f in c.body:
                classes[id(f)] = got
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        params = [
            x.arg for x in fn.args.posonlyargs + fn.args.args + fn.args.kwonlyargs
        ]
        stored = [n.id for n in ast.walk(fn) if isinstance(n, ast.Name)
                  and isinstance(n.ctx, ast.Store)]  # fmt: skip
        mine = sorted(set(params + stored) - {"self", "cls"})
        attrs = classes.get(id(fn), [])
        body = [s for s in fn.body]
        for n in (x for s in body for x in ast.walk(s)):
            if (
                isinstance(n, ast.Name)
                and isinstance(n.ctx, ast.Load)
                and n.id in mine
                and len(mine) > 1
            ):
                other = mine[(mine.index(n.id) + 1) % len(mine)]
                add(fn, a(n), b(n), other, "ident")
            elif (isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Load)
                  and isinstance(n.value, ast.Name) and n.value.id == "self"
                  and n.attr in attrs and len(attrs) > 1):  # fmt: skip
                other = attrs[(attrs.index(n.attr) + 1) % len(attrs)]
                add(fn, b(n.value) + 1, b(n), other, "attr")
            elif isinstance(n, ast.If) or isinstance(n, ast.While):
                t = n.test
                if isinstance(t, ast.BoolOp) and isinstance(t.op, ast.And):
                    add(fn, b(t.values[-2]), b(t.values[-1]), "", "if")
            if not isinstance(n, ast.Call):
                continue
            f, args = n.func, n.args
            name = (
                f.id
                if isinstance(f, ast.Name)
                else f.attr
                if isinstance(f, ast.Attribute)
                else None
            )
            if name in swap:
                s = a(f) if isinstance(f, ast.Name) else b(f.value) + 1
                add(fn, s, b(f), swap[name], "name")
            starred = any(isinstance(x, ast.Starred) for x in args)
            if (
                isinstance(f, ast.Name)
                and f.id in AROUND
                and len(args) == 1
                and not n.keywords
                and not starred
            ):
                add(fn, a(n), b(n), code[a(args[0]) : b(args[0])], "around")
            if (
                isinstance(f, ast.Attribute)
                and f.attr in METHODS
                and not args
                and not n.keywords
            ):
                add(fn, b(f.value), b(n), "", "method")
            every = sorted(list(args) + list(n.keywords), key=a)
            if (
                len(every) >= 2
                and not starred
                and not any(k.arg is None for k in n.keywords)
            ):
                add(fn, b(every[-2]), b(every[-1]), "", "args")
            if len(args) >= 2 and not starred:
                x, y = args[0], args[1]
                between = code[b(x) : a(y)]
                add(
                    fn,
                    a(x),
                    b(y),
                    code[a(y) : b(y)] + between + code[a(x) : b(x)],
                    "swap",
                )
    seen: set = set()
    return [
        p
        for p in out
        if (k := (p["start"], p["end"], p["bug"])) not in seen and not seen.add(k)
    ]


def planted(code: str, p: dict) -> str:
    return code[: p["start"]] + p["bug"] + code[p["end"] :]


def tests_pass(repo: Path, module: str, python: str) -> tuple[bool, str]:
    try:
        got = subprocess.run(
            [python, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", f"test/test_{module}.py"],
            cwd=repo, capture_output=True, text=True, timeout=120, check=False,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}, preexec_fn=capped,
        )  # fmt: skip
    except subprocess.TimeoutExpired:
        return False, "timed out"
    last = (got.stdout.strip().splitlines() or [""])[-1]
    return got.returncode == 0, last


def clean_copy(lib: Path, module: str, to: Path) -> Path:
    r = to / module / "clean"
    if r.exists():
        shutil.rmtree(r)
    (r / "test").mkdir(parents=True)
    shutil.copy(lib / f"{module}.py", r)
    shutil.copy(lib / "test" / "__init__.py", r / "test")
    shutil.copytree(lib / "test" / "support", r / "test" / "support")
    shutil.copy(lib / "test" / f"test_{module}.py", r / "test")
    (r / "conftest.py").write_text(CONFTEST, encoding="utf-8")
    return r


def make(o: dict) -> int:
    lib, to, python = Path(o["--lib"]), Path(o["--to"]), o["--python"]
    each, rng = int(o.get("--each", "2")), random.Random(int(o.get("--seed", "0")))
    mods = o["--modules"].split(",") if "--modules" in o else list(MODULES)
    to.mkdir(parents=True, exist_ok=True)
    kept = []
    for m in mods:
        if (
            not (lib / f"{m}.py").is_file()
            or not (lib / "test" / f"test_{m}.py").is_file()
        ):
            print(f"{m}: no module or no test of it in {lib}; left out")
            continue
        r = clean_copy(lib, m, to)
        ok, last = tests_pass(r, m, python)
        if not ok:
            print(f"{m}: its tests don't pass untouched ({last}); left out")
            continue
        code = (r / f"{m}.py").read_text(encoding="utf-8")
        found = statements(code) if o.get("--set") == "statements" else plants(code)
        rng.shuffle(found)
        used, tried, mine = set(), 0, []
        for p in found:  # in the shuffled order, one plant a fix
            if len(mine) >= each:
                break
            if p["fix"] in used:
                continue
            (r / f"{m}.py").write_text(planted(code, p), encoding="utf-8")
            try:
                ok, last = tests_pass(r, m, python)
            finally:
                (r / f"{m}.py").write_text(code, encoding="utf-8")
            tried += 1
            if not ok:
                line = code.count("\n", 0, p["start"]) + 1
                p.update(id=f"{m}-{len(mine) + 1}", module=m, line=line,
                         right=code.splitlines()[line - 1].strip(),
                         wrong=planted(code, p).splitlines()[line - 1].strip())  # fmt: skip
                mine.append(p)
                used.add(p["fix"])
        print(f"{m}: {len(found)} places, {tried} tried, {len(mine)} the tests catch")
        for p in mine:
            print(f"  {p['id']:12} {p['function']}:{p['line']}  {p['right']}  ->  {p['wrong']}"
                  f"  (undoes {p['fix']}, {p['count']} human fixes)")  # fmt: skip
        kept += mine
    (to / "plants.json").write_text(json.dumps(kept, indent=1) + "\n", encoding="utf-8")
    print(f"{len(kept)} plants in {to / 'plants.json'}")
    return 0 if kept else 42


def results_name(o: dict) -> str:
    if "--code-only" in o:
        return "code-only"
    alone = "--model-only" in o
    return re.sub(r"[^\w.-]", "_", o["--model"]) + ("-model-only" if alone else "")


def part_of(spec: str) -> tuple[int, int] | None:
    """(K, N) of "K/N", or None when it isn't one part of at least one."""
    m = re.fullmatch(r"([1-9]\d*)/([1-9]\d*)", spec)
    if not m or int(m[1]) > int(m[2]):
        return None
    return int(m[1]), int(m[2])


def past_ms(files: list[str]) -> dict[str, int]:
    """{plant id: whole milliseconds it took}, averaged over the files that
    name it. OSError or ValueError for a file that can't be read."""
    seen: dict[str, list[float]] = {}
    for f in files:
        for r in json.loads(Path(f).read_text(encoding="utf-8")):
            seen.setdefault(r["id"], []).append(float(r["seconds"]))
    return {k: round(1000 * sum(v) / len(v)) for k, v in seen.items()}


def parts(ids: list[str], past: dict[str, int], n: int) -> list[list[str]]:
    """The plants cut into n parts by Willow's test-shards."""
    import runtime
    import willow_pin

    shards = runtime.load(willow_pin.default_root(), "adapters/stdlib/test-shards/shards.py",
                          "willow_test_shards")  # fmt: skip
    known = [past[i] for i in ids if i in past]
    middle = shards.median(known) if known else 1000
    return shards.split({i: past.get(i, middle) for i in ids}, n)


def run(o: dict) -> int:
    d, python = Path(o["--plants"]), o["--python"]
    ps = json.loads((d / "plants.json").read_text(encoding="utf-8"))
    alone = "--model-only" in o
    name = results_name(o)
    if "--part" in o:
        k, n = part_of(o["--part"])
        try:
            past = past_ms(o.get("--past", []))
        except (OSError, ValueError, KeyError, TypeError) as e:
            print(f"refused: can't read the earlier results ({e.__class__.__name__})",
                  file=sys.stderr)  # fmt: skip
            return 2
        if "--left" in o:
            ran = done(d, name)
            ps = [p for p in ps if p["id"] not in ran]
            name += f"-left{len(ps)}"
        mine = set(parts([p["id"] for p in ps], past, n)[k - 1]) if ps else set()
        ps = [p for p in ps if p["id"] in mine]
        known = [past[p["id"]] for p in ps if p["id"] in past]
        print(f"part {k}/{n}: {len(ps)} plants"
              + (f", {sum(known) / 1000:.0f}s last time for {len(known)} of them" if known else ""),
              flush=True)  # fmt: skip
        name += f"-part-{k}-of-{n}"
    results = []
    for p in ps:
        work = d / "runs" / name / p["id"]
        if work.exists():
            shutil.rmtree(work)
        # no bytecode: a copy's would name the clean folder's files, not its own
        shutil.copytree(d / p["module"] / "clean", work / "repo",
                        ignore=shutil.ignore_patterns("__pycache__"))  # fmt: skip
        src = work / "repo" / f"{p['module']}.py"
        clean = src.read_text(encoding="utf-8")
        src.write_text(planted(clean, p), encoding="utf-8")
        rt = [sys.executable, str(HERE / "runtime.py")]
        subprocess.run([*rt, "start", "--box", work / "box", "--key", work / "key",
                        "--mirror", work / "repo"], capture_output=True, check=False)  # fmt: skip
        began = time.monotonic()
        try:
            asked = (["--code-only"] if "--code-only" in o else
                     ["--url", o["--url"], "--model", o["--model"], "--runs", o.get("--runs", "3"),
                      *(["--model-only"] if alone else [])])  # fmt: skip
            got = subprocess.run(
                [*rt, "fix", "--box", work / "box", "--to", work / "repo", "--python", python,
                 *asked, f"test/test_{p['module']}.py"],
                input="y\n" * 12, capture_output=True, text=True, timeout=1800, check=False,
                preexec_fn=capped,
            )  # fmt: skip
            out = got.stdout
        except subprocess.TimeoutExpired:
            out = "timed out"
        took = time.monotonic() - began
        (work / "fix.txt").write_text(out, encoding="utf-8")
        ok, _ = tests_pass(work / "repo", p["module"], python)
        how = credit(out, ok, "--code-only" in o)
        r = {"id": p["id"], "fix": p["fix"], "starter": p["starter"], "fixed": ok,
             "restored": src.read_text(encoding="utf-8") == clean, "by": how,
             "model_calls": len(re.findall(r"^  (?:run \d+|least) ", out, re.M)), "seconds": round(took, 1)}  # fmt: skip
        results.append(r)
        print(f"{p['id']:13} {p['fix']:15} {'fixed' if ok else 'NOT fixed':9} "
              f"{'as it was' if r['restored'] else 'otherwise' if ok else '':9} by {how:13} "
              f"{r['model_calls']} model calls  {took:5.0f}s", flush=True)  # fmt: skip
    (d / f"results-{name}.json").write_text(
        json.dumps(results, indent=1) + "\n", encoding="utf-8"
    )
    n = len(results)
    fixed = sum(r["fixed"] for r in results)
    print(f"{fixed} of {n} fixed, {sum(r['restored'] for r in results)} as they were; "
          f"{sum(r['model_calls'] for r in results)} model calls")  # fmt: skip
    return 0


def done(d: Path, name: str) -> dict[str, dict]:
    """{plant id: its result} from every part of the run NAME in DIR."""
    got: dict[str, dict] = {}
    for f in sorted(d.glob(f"results-{name}-*part-*-of-*.json")):
        if not re.fullmatch(
            re.escape(name) + r"(-left\d+)?-part-\d+-of-\d+", f.stem[len("results-") :]
        ):
            continue
        for r in json.loads(f.read_text(encoding="utf-8")):
            got[r["id"]] = r
    return got


def total(o: dict) -> int:
    """The parts of one run, added up into DIR/results-MODEL.json."""
    d, name = Path(o["--plants"]), results_name(o)
    ids = [p["id"] for p in json.loads((d / "plants.json").read_text(encoding="utf-8"))]
    got = done(d, name)
    results = [got[i] for i in ids if i in got]
    missing = [i for i in ids if i not in got]
    (d / f"results-{name}.json").write_text(
        json.dumps(results, indent=1) + "\n", encoding="utf-8"
    )
    print(f"{sum(r['fixed'] for r in results)} of {len(results)} fixed, "
          f"{sum(r['restored'] for r in results)} as they were; "
          f"{sum(r['model_calls'] for r in results)} model calls")  # fmt: skip
    if missing:
        print(
            f"{len(missing)} of {len(ids)} plants in no part yet: {', '.join(missing)}"
        )
        return 42
    return 0


def main(argv: list[str]) -> int:
    verbs = {"make": ({"--lib", "--to", "--python"}, {"--modules", "--each", "--seed", "--set"}),
             "run": ({"--plants", "--url", "--model", "--python"}, {"--runs", "--part"}),
             "sum": ({"--plants", "--model"}, set())}  # fmt: skip
    if not argv or argv[0] not in verbs:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    need, may = verbs[argv[0]]
    o, it = {}, iter(argv[1:])
    for a in it:
        if (
            a in ("--model-only", "--code-only")
            and argv[0] in ("run", "sum")
            or a == "--left"
            and argv[0] == "run"
        ):
            o[a] = True
        elif a == "--past" and argv[0] == "run":
            o.setdefault(a, []).append(next(it, ""))
        elif a in need | may and a not in o:
            o[a] = next(it, "")
        else:
            print(__doc__.split("\n\n")[1], file=sys.stderr)
            return 2
    bad = (
        "--left" in o
        and "--part" not in o
        or "--part" in o
        and not part_of(o["--part"])
        or "--past" in o
        and ("--part" not in o or "" in o["--past"])
        or o.get("--set", "tokens") not in ("tokens", "statements")
    )
    if "--code-only" in o:  # no model: none named, and not alone as well
        need = need - {"--url", "--model"}
        bad = bad or bool({"--url", "--model", "--runs", "--model-only"} & set(o))
    if not need <= set(o) or "" in o.values() or bad:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    return {"make": make, "run": run, "sum": total}[argv[0]](o)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
