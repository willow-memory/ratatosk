"""runtime.py: rat's one runtime. Python 3.9+.

    python runtime.py check
    python runtime.py servers [--url URL ...]
    python runtime.py window --url URL --model NAME [--ctx N]
    python runtime.py ask --box DIR [--url URL ...] [--model NAME ...]
                          [--reasoning none|low|medium|high] QUESTION

Every verb runs Willow's own command line, from a copy of the commit
willow.pin.json pins (willow_pin.default_root), never a checkout as it
happens to be, and nothing runs when a pinned file differs:

check    the pin holds: Willow's git has the commit, and its files hash to it.
servers  the model servers running on this machine, and what each offers
         (Willow's local-model).
window   the window a model runs with, as its own server says it (Willow's
         model-window).
ask      Willow's kernel bites the question in your box; a model on this
         machine suggests an answer from only the passages served; the
         suggestion waits on your seal. `--model` more than once is a ladder
         (Willow's local-model).

Nothing is sent off this machine: every URL is refused unless it is this
machine's, by the add-on that would send to it. Nothing here seals, and
nothing reads your key.

Exit codes are Willow's: 0 done; 42 nothing to say (no server, nothing
served, a reply citing nothing); 2 refused. `check` exits 1 when the pin
doesn't hold, as do the others, since nothing runs on a Willow that differs.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import willow_pin

#: each verb, and the pinned Willow script that answers it
VERBS = {
    "servers": ("adapters/stdlib/local-model/local_model.py", "servers"),
    "window": ("adapters/stdlib/model-window/model_window.py", "window"),
    "ask": ("adapters/stdlib/local-model/local_model.py", "ask"),
}
PIN_FAILED = 1


def willow(script: str, *args: str, **run) -> subprocess.CompletedProcess:
    """SCRIPT of the pinned Willow, run with ARGS by this Python. Raises
    ValueError, naming each file, when the pin doesn't hold."""
    root = willow_pin.default_root()
    off = willow_pin.problems(root)
    if off:
        raise ValueError(f"{root}: " + "; ".join(off))
    return subprocess.run(
        [sys.executable, str(root / script), *args],
        capture_output=True, text=True, encoding="utf-8", check=False, **run,
    )  # fmt: skip


def main(argv: list[str]) -> int:
    if argv == ["check"]:
        return willow_pin.main(["check"])
    if not argv or argv[0] not in VERBS:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    script, verb = VERBS[argv[0]]
    try:
        got = willow(script, verb, *argv[1:])
    except ValueError as e:
        print(
            f"refused: the Willow pin doesn't hold, so nothing ran: {e}",
            file=sys.stderr,
        )
        return PIN_FAILED
    sys.stdout.write(got.stdout)
    sys.stderr.write(got.stderr.replace(Path(script).name, f"runtime.py {verb}"))
    return got.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
