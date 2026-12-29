"""The installed command: `ratatosk VERB ...`, or `python -m ratatosk VERB ...`.

rat's modules import each other by their bare names, as they do beside
runtime.py in its repository, so this puts their folder first on the path of
its own process and runs runtime.py's main. The Willow they run is the
bundle the package carries (`willow_pin.py bundle`), held to its pin file by
file before anything runs."""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> int:
    if sys.argv[1:] in (["--version"], ["version"]):
        from importlib.metadata import version

        print(f"ratatosk {version('willow-ratatosk')}")
        return 0
    sys.path.insert(0, str(HERE))
    import runtime

    runtime.ME = "ratatosk"
    return runtime.main(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
