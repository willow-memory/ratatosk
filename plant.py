"""plant.py: bugs no one has seen, planted in code people wrote, for `rat
fix` to find blind. Python 3.9+, standard library only.

    python plant.py make --lib LIB --to DIR --python PY [--modules A,B] [--each N] [--seed S]
    python plant.py run  --plants DIR --url URL --model NAME --python PY [--runs N] [--model-only]

`make` takes modules of a Python standard library, LIB (an extracted
CPython source's Lib folder: written by people, and each with its own
tests), and plants bugs in them by undoing the fixes people make most: a fix
from True to False is planted as False back to True. Each fix is one that
human-written fixes in popular Python projects made, with how many times
(PySStuBs, CC BY 4.0, counted the way fix-book's starter shapes are). A
plant is kept only when the module's own tests, run by PY, fail on it; at
most N a module (2 by default), each of a different fix where it can. DIR
gets each module's clean copy and plants.json; no code of LIB is in rat.

`run` gives each plant to `rat fix`, in a copy of its own with a new box,
answering y: what fails, the one function, the steps. It says per plant
how it went (fixed, and whether the line came back as it was; by the book,
code, a starter shape or the model; how many model calls) and writes
DIR/results-MODEL.json. With `--model-only` the model is asked alone, so a
plant that a starter shape undoes doesn't count for the model.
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
        found = plants(code)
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


def run(o: dict) -> int:
    d, python = Path(o["--plants"]), o["--python"]
    ps = json.loads((d / "plants.json").read_text(encoding="utf-8"))
    alone = "--model-only" in o
    name = re.sub(r"[^\w.-]", "_", o["--model"]) + ("-model-only" if alone else "")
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
                        "--pile", work / "repo"], capture_output=True, check=False)  # fmt: skip
        began = time.monotonic()
        try:
            got = subprocess.run(
                [*rt, "fix", "--box", work / "box", "--url", o["--url"], "--model", o["--model"],
                 "--repo", work / "repo", "--python", python, "--runs", o.get("--runs", "3"),
                 *(["--model-only"] if alone else []), f"test/test_{p['module']}.py"],
                input="y\n" * 12, capture_output=True, text=True, timeout=1800, check=False,
                preexec_fn=capped,
            )  # fmt: skip
            out = got.stdout
        except subprocess.TimeoutExpired:
            out = "timed out"
        took = time.monotonic() - began
        (work / "fix.txt").write_text(out, encoding="utf-8")
        ok, _ = tests_pass(work / "repo", p["module"], python)
        by = re.findall(
            r"no model was asked: (a kept fix|code's own fix|a fix most people make)",
            out,
        )
        how = ("not located" if "lands in no function" in out else
               "starter shape" if by and by[0] == "a fix most people make" else
               "book" if by and by[0] == "a kept fix" else "code" if by else
               "model" if ok else "none")  # fmt: skip
        r = {"id": p["id"], "fix": p["fix"], "starter": p["starter"], "fixed": ok,
             "restored": src.read_text(encoding="utf-8") == clean, "by": how,
             "model_calls": len(re.findall(r"^  run \d+ ", out, re.M)), "seconds": round(took, 1)}  # fmt: skip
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


def main(argv: list[str]) -> int:
    verbs = {"make": ({"--lib", "--to", "--python"}, {"--modules", "--each", "--seed"}),
             "run": ({"--plants", "--url", "--model", "--python"}, {"--runs"})}  # fmt: skip
    if not argv or argv[0] not in verbs:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    need, may = verbs[argv[0]]
    o, it = {}, iter(argv[1:])
    for a in it:
        if a == "--model-only" and argv[0] == "run":
            o[a] = True
        elif a in need | may and a not in o:
            o[a] = next(it, "")
        else:
            print(__doc__.split("\n\n")[1], file=sys.stderr)
            return 2
    if not need <= set(o) or "" in o.values():
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    return make(o) if argv[0] == "make" else run(o)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
