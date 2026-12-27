"""QuixBugs as plants: the Hugging Face copy's 40 Python programs, each a
module that holds the correct program and a plant that puts its bug back.

`make` reads the copy's rows (Muennighoff/quixbugs, a JSON line each: name,
buggy_program, docstring, solution, tests) and writes a plants dir that
plant.py runs, as `plant.py make` does from a standard library:

    python quixbugs.py make --rows quixbugs_python.jsonl --to DIR

Each NAME/clean holds NAME.py (the solution, its docstring put back in
the function), test/test_NAME.py (the row's tests, its asserts in one test
when it has no tests of its own) and a conftest.py that puts NAME.py on the
path. The plant is the least span where the buggy program differs from the
solution: putting it back gives the buggy program, docstring and all.
A module ends in a newline, as rat writes one, so a fix can read as it was.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

CONFTEST = (
    "import sys\nfrom pathlib import Path\n\n"
    "sys.path.insert(0, str(Path(__file__).resolve().parent))\n"
)


def documented(code: str, name: str, doc: str) -> str:
    """CODE with DOC put in as the first statement of function NAME."""
    lines = code.split("\n")
    at = next(i for i, x in enumerate(lines) if x.startswith(f"def {name}("))
    while not lines[at].rstrip().endswith(":"):
        at += 1
    body = next(x for x in lines[at + 1 :] if x.strip())
    pad = body[: len(body) - len(body.lstrip())]
    docs = [pad + x if x.strip() else "" for x in doc.strip().split("\n")]
    return "\n".join(lines[: at + 1] + docs + lines[at + 1 :])


def tests(module: str, text: str) -> str:
    # the row's own calls of its tests at the top (test1() ...) would run them on import
    text = "\n".join(
        x for x in text.strip("\n").split("\n") if not re.fullmatch(r"test\w*\(\)", x)
    )
    text = text.strip("\n")
    if "def test" not in text:
        text = f"def test_{module}():\n" + "\n".join(
            "    " + x if x.strip() else "" for x in text.split("\n")
        )
    return f"from {module} import *\n\n\n{text}\n"


def plant(row: dict) -> tuple[str, dict]:
    """The clean module and the plant that puts ROW's bug back."""
    name = row["name"]
    clean = documented(row["solution"].rstrip("\n"), name, row["docstring"]) + "\n"
    bad = documented(row["buggy_program"].rstrip("\n"), name, row["docstring"]) + "\n"
    a = 0
    while a < min(len(clean), len(bad)) and clean[a] == bad[a]:
        a += 1
    z = 0
    while z < min(len(clean), len(bad)) - a and clean[-1 - z] == bad[-1 - z]:
        z += 1
    p = {"id": name, "module": name, "start": a, "end": len(clean) - z, "bug": bad[a : len(bad) - z],
         "fix": "QuixBugs", "count": 0, "function": name, "starter": False}  # fmt: skip
    return clean, p


def make(rows: Path, to: Path) -> list[dict]:
    to.mkdir(parents=True)
    out = []
    for line in rows.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        clean, p = plant(row)
        if clean[p["start"] : p["end"]] == p["bug"]:
            continue  # no difference to plant
        d = to / p["id"] / "clean"
        (d / "test").mkdir(parents=True)
        (d / f"{p['module']}.py").write_text(clean, encoding="utf-8")
        (d / "test" / f"test_{p['module']}.py").write_text(
            tests(p["module"], row["tests"]), encoding="utf-8"
        )
        (d / "conftest.py").write_text(CONFTEST, encoding="utf-8")
        out.append(p)
    (to / "plants.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="quixbugs.py", description=__doc__.split("\n\n")[0]
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser(
        "make", help="write a plants dir from the Hugging Face copy's rows"
    )
    m.add_argument("--rows", type=Path, required=True)
    m.add_argument("--to", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.to.exists():
        print(f"{a.to} is there already; give a new folder", file=sys.stderr)
        return 2
    print(f"{len(make(a.rows, a.to))} plants in {os.fspath(a.to)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
