"""willow_pin.py: the Willow rat runs on, held to one commit. Python 3.9+.

    python willow_pin.py check
    python willow_pin.py repin [--at REV]

rat runs a few of Willow's files, never the checkout itself: willow.pin.json
names Willow's commit and each file's SHA-256, and `copy()` takes those files
out of Willow's git at that commit (never the files checked out, which may be
on any branch or edited) into a folder of their own, and refuses one that
doesn't hash to its pin. WILLOW names where Willow's git is; with none, a
folder named Willow beside this one.

check    Willow's git holds the pinned commit, and its files there hash to
         the pin. Names every problem; exit 1 if there is one.
repin    the one way to move the pin, done on purpose: reads the same files
         at REV (default HEAD) and pins them. Says what moved.

Standard library only. Willow is read by git and run by its command line,
never imported.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PIN = HERE / "willow.pin.json"
WILLOW_URL = "https://github.com/willow-memory/Willow"
WHAT = (
    "The Willow rat runs on: its commit, and every file of it that runs, by "
    "SHA-256. willow_pin.py copies them out of Willow's git and refuses any "
    "that differ; repin is the one way to move it."
)


def source() -> Path:
    """Where Willow's git is: WILLOW, or a folder named Willow beside this."""
    named = os.environ.get("WILLOW")
    return Path(named).expanduser() if named else HERE.parent / "Willow"


def cache() -> Path:
    """Where the pinned copies are kept: RAT_CACHE, or ~/.cache/rat."""
    named = os.environ.get("RAT_CACHE")
    return Path(named).expanduser() if named else Path.home() / ".cache" / "rat"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load(pin: Path | None = None) -> dict:
    return json.loads((pin or PIN).read_text(encoding="utf-8"))


def git(src: Path, *args: str) -> bytes:
    """A git command in Willow's git; raises CalledProcessError on failure."""
    return subprocess.run(["git", "-C", str(src), *args], capture_output=True, check=True).stdout


def at(src: Path, rev: str, files: list[str]) -> tuple[str, dict[str, bytes]]:
    """(the full commit, each file's bytes at it), read from git."""
    full = git(src, "rev-parse", "--verify", f"{rev}^{{commit}}").decode().strip()
    return full, {f: git(src, "show", f"{full}:{f}") for f in files}


def problems(src: Path | None = None, pin: Path | None = None) -> list[str]:
    """Every way Willow's git at the pinned commit fails the pin."""
    src, pin = source() if src is None else src, pin or PIN
    try:
        p = load(pin)
    except (OSError, ValueError) as e:
        return [f"{pin.name}: can't be read ({type(e).__name__})"]
    want = p.get("files") or {}
    if not want:
        return [f"{pin.name}: pins no files"]
    try:
        _, got = at(src, str(p.get("commit", "")), list(want))
    except (OSError, subprocess.CalledProcessError):
        why = "with every pinned file (set WILLOW to a Willow checkout)"
        return [f"{src}: no Willow git there holds commit {p.get('commit')} {why}"]
    return [
        f"{f}: hashes to {sha(got[f])} at {p['commit']}, the pin says {h}"
        for f, h in want.items()
        if sha(got[f]) != h
    ]


def copy(src: Path | None = None, pin: Path | None = None, into: Path | None = None) -> Path:
    """The folder holding the pinned files as Willow lays them out, made from
    Willow's git the first time and checked every time. Raises ValueError,
    naming the problems, when the pin doesn't hold."""
    p = load(pin)
    root = (cache() if into is None else into) / "willow" / p["commit"]
    want = p.get("files") or {}

    def holds() -> bool:
        return all(
            (root / f).is_file() and sha((root / f).read_bytes()) == h for f, h in want.items()
        )

    if want and holds():
        return root
    found = problems(source() if src is None else src, pin)
    if found:
        raise ValueError("; ".join(found))
    _, got = at(source() if src is None else src, p["commit"], list(want))
    for f, data in got.items():
        (root / f).parent.mkdir(parents=True, exist_ok=True)
        (root / f).write_bytes(data)
    if not holds():
        raise ValueError(f"{root}: the copy doesn't hash to its pin")
    return root


def repin(src: Path, rev: str = "HEAD", pin: Path | None = None) -> str:
    """Pin the same files at REV. Says what moved."""
    pin = pin or PIN
    before = load(pin)
    files = list(before.get("files") or {})
    full, got = at(src, rev, files)
    after = {f: sha(d) for f, d in got.items()}
    doc = {"_what": WHAT, "willow": WILLOW_URL, "commit": full, "files": after}
    pin.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    if before.get("commit") == full:
        return f"pinned again at {full}: nothing moved"
    moved = [f for f in files if before["files"].get(f) != after[f]]
    return f"pinned at {full} (was {before.get('commit')}): " + (
        "changed " + ", ".join(moved) if moved else "no pinned file changed"
    )


def main(argv: list[str]) -> int:
    if argv == ["check"]:
        found = problems()
        for line in found:
            print(line)
        if not found:
            print(f"Willow at {source()} holds the pin")
        return 1 if found else 0
    if argv[:1] == ["repin"] and argv[1:] in ([], ["--at", *argv[2:3]]) and len(argv) in (1, 3):
        try:
            print(repin(source(), argv[2] if len(argv) == 3 else "HEAD"))
        except (OSError, subprocess.CalledProcessError) as e:
            print(f"refused: {source()} can't be read at that commit ({e})", file=sys.stderr)
            return 2
        return 0
    print(__doc__.split("\n\n")[1], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
