"""The build step: the package carries the Willow its pin names.

From rat's folder, `willow_pin.py bundle` writes it, read from Willow's git
(WILLOW, or a Willow beside rat) and each file held to its hash; from an
sdist the bundle is there already. Either way it is held to the pin here, and
nothing is built when a file differs."""

from __future__ import annotations

import sys
from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

sys.path.insert(0, str(Path(__file__).resolve().parent))


class Carried(BuildHookInterface):
    def initialize(self, version: str, build_data: dict) -> None:
        import willow_pin

        at = Path(self.root) / "willow"
        if willow_pin.bundled_commit(at) != willow_pin.load()["commit"]:
            code, said = willow_pin.bundle(at)
            if code:
                raise RuntimeError(said)
        wrong = willow_pin.problems(at)
        if wrong:
            raise RuntimeError(f"{at} isn't the pinned Willow: " + "; ".join(wrong))
        for p in sorted(at.rglob("*")):
            if p.is_file() and "__pycache__" not in p.parts:
                rel = p.relative_to(at).as_posix()
                build_data["force_include"][str(p)] = f"willow/{rel}"
