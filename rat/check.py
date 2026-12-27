"""check.py: what a change to rat is held to. Python 3.9+.

    python check.py

The pin (Willow's git holds what willow.pin.json pins), ruff check and
ruff format --check, and the tests. Says pass or fail for each; exit 1 when
any fails, and a tool that won't run is a failure, never a pass.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STEPS = [
    ("pin", [sys.executable, "willow_pin.py", "check"]),
    ("lint", [sys.executable, "-m", "ruff", "check", "."]),
    ("format", [sys.executable, "-m", "ruff", "format", "--check", "."]),
    (
        "tests",
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"],
    ),
]


def main() -> int:
    failed = 0
    for name, argv in STEPS:
        got = subprocess.run(
            argv, cwd=HERE, capture_output=True, text=True, check=False
        )
        ok = got.returncode == 0
        failed += not ok
        print(f"{name:8} {'pass' if ok else 'FAIL'}")
        if not ok:
            print((got.stdout + got.stderr).strip()[-2000:])
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
