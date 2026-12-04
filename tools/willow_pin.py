"""willow_pin.py: ratatosk's copy of Willow's kernel, held to its pin.

    python tools/willow_pin.py check [--willow DIR]
    python tools/willow_pin.py repin --willow DIR [--at COMMIT]

ratatosk carries Willow's kernel.py inside the package
(ratatosk/willow/kernel.py), so nobody needs a Willow checkout beside it.
ratatosk/willow/pin.json says where the copy came from: Willow's commit, and
the copy's SHA-256.

check    the copy hashes to its pin. With --willow (or WILLOW), the git
         there holds the pinned commit, and that commit's kernel.py is the
         copy byte for byte. Names every problem; exit 1 if there is one.
repin    the one way to move the copy, done on purpose: reads kernel.py
         from Willow's git at COMMIT (default HEAD; a branch, a tag,
         origin/main), never from the files checked out, writes it as the
         copy, and pins it. Then says what moved.

Standard library only. Willow is read by git, never imported.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COPY = ROOT / "ratatosk" / "willow" / "kernel.py"
PIN = ROOT / "ratatosk" / "willow" / "pin.json"
WILLOW_URL = "https://github.com/willow-memory/Willow"
WHAT = (
    "Where ratatosk's copy of Willow's kernel came from: Willow's commit, and "
    "the copy's SHA-256. tools/willow_pin.py repin is the one way to move it; "
    "tests/test_willow_kernel.py holds the copy to it."
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_pin(pin: Path = PIN) -> dict:
    return json.loads(pin.read_text(encoding="utf-8"))


def git(willow: Path, *args: str) -> bytes:
    """A git command in Willow's git; raises CalledProcessError on failure."""
    return subprocess.run(
        ["git", "-C", str(willow), *args], capture_output=True, check=True
    ).stdout


def at_commit(willow: Path, commit: str) -> tuple[str, bytes]:
    """(full commit, kernel.py's bytes at it), read from git, not the files."""
    full = git(willow, "rev-parse", "--verify", f"{commit}^{{commit}}").decode()
    full = full.strip()
    return full, git(willow, "show", f"{full}:kernel.py")


def problems(
    willow: Path | None = None, copy: Path = COPY, pin: Path = PIN
) -> list[str]:
    """Every way the copy differs from its pin, and from Willow when given."""
    try:
        p = read_pin(pin)
    except (OSError, ValueError) as e:
        return [f"{pin.name}: can't be read ({type(e).__name__})"]
    if not copy.is_file():
        return [f"{copy.name}: missing"]
    found = []
    got = sha256(copy.read_bytes())
    want = p.get("files", {}).get("kernel.py")
    if got != want:
        found.append(f"kernel.py: hashes to {got}, the pin says {want}")
    if willow is not None:
        try:
            full, theirs = at_commit(willow, p.get("commit", ""))
        except (OSError, subprocess.CalledProcessError):
            return [*found, f"{willow}: no git there holds commit {p.get('commit')}"]
        if theirs != copy.read_bytes():
            found.append(f"kernel.py: not Willow's at {full}, byte for byte")
    return found


def repin(
    willow: Path, commit: str = "HEAD", copy: Path = COPY, pin: Path = PIN
) -> str:
    """Copy kernel.py from Willow's git at COMMIT and pin it. Says what moved."""
    full, data = at_commit(willow, commit)
    before = read_pin(pin) if pin.is_file() else {}
    copy.write_bytes(data)
    pin.write_text(
        json.dumps(
            {
                "_what": WHAT,
                "willow": WILLOW_URL,
                "commit": full,
                "files": {"kernel.py": sha256(data)},
            },
            indent=1,
        )
        + "\n",
        encoding="utf-8",
    )
    if not before:
        return f"pinned at {full}: the first pin"
    if before.get("commit") == full:
        return f"pinned again at {full}: nothing moved"
    old = before.get("files", {}).get("kernel.py")
    moved = "the kernel did not change" if old == sha256(data) else "the kernel changed"
    return f"pinned at {full} (was {before.get('commit', 'nothing')}): {moved}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="willow_pin.py", description=__doc__.split("\n\n")[0]
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--willow", type=Path, default=None)
    r = sub.add_parser("repin")
    r.add_argument("--willow", type=Path, required=True)
    r.add_argument("--at", default="HEAD")
    a = ap.parse_args(argv)
    if a.cmd == "repin":
        try:
            print(repin(a.willow, a.at))
        except (OSError, subprocess.CalledProcessError) as e:
            print(
                f"refused: {a.willow} has no kernel.py at {a.at} ({e})", file=sys.stderr
            )
            return 1
        return 0
    willow = a.willow or (
        Path(os.environ["WILLOW"]) if os.environ.get("WILLOW") else None
    )
    found = problems(willow)
    for line in found:
        print(line)
    if not found:
        print(
            "the copy holds its pin"
            + (f", and is Willow's at {willow}" if willow else "")
        )
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
