"""Willow's kernel, carried inside ratatosk.

``kernel.py`` here is Willow's own, byte for byte, at the commit ``pin.json``
names, and its SHA-256 is pinned beside it. ratatosk carries it so that
nobody needs a Willow checkout beside ratatosk for it to work.

It is Willow's program, not ratatosk's: it is run by its command line
(``python KERNEL bite ...``), never imported, and never edited here. A
change to the kernel goes to Willow
(https://github.com/willow-memory/Willow), and comes back by
``python tools/willow_pin.py repin``, the one way to move the copy.
``tests/test_willow_kernel.py`` holds the copy to its pin, and, when Willow's
git is beside (``WILLOW``), to the bytes that commit holds.
"""

from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).resolve().parent

#: The kernel, to run as a program: ``[sys.executable, str(KERNEL), ...]``.
KERNEL = HERE / "kernel.py"

#: Where the copy came from: Willow's commit, and the copy's SHA-256.
PIN = HERE / "pin.json"
