"""layered_chat.py: one chat answered by Willow's layered add-on, a model
run a layer at a time from disk by AirLLM. Python 3.9+.

    PY layered_chat.py WILLOW MODEL LAYERS [--checked] < chat.json

Run by `rat fix --layered` with the Python that has AirLLM (`--layered-python`),
not rat's own. It loads the pinned add-on from WILLOW, holds LAYERS to the
list its split wrote (unless `--checked`: rat held it once already this
run, since that reads every layer), then answers the chat on standard input
(a JSON list of messages) greedily, stopping at the code block's closing
fence, and prints {"reply": ...}. It writes nothing.

Exit codes, the kernel's: 0 answered; 42 a split that isn't whole, or the
model didn't answer; 2 refused (a bad command line).
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path


def closed(said: str) -> bool:
    """Whether the reply has closed its code block: all rat fix reads."""
    return said.count("```") >= 2


def main(argv: list[str]) -> int:
    checked = argv[3:] == ["--checked"]
    if len(argv) != 3 + checked:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    root, model, layers = (Path(a) for a in argv[:3])
    spec = importlib.util.spec_from_file_location(
        "willow_layered_for_rat", root / "adapters" / "deps" / "layered" / "layered.py"
    )
    ly = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ly)
    why = None if checked else ly.whole(layers)
    if why:
        print(why, file=sys.stderr)
        return 42
    try:
        chat = json.loads(sys.stdin.read())
        reply = ly.answer(ly.load(model, layers), chat, enough=closed)
    except (
        ValueError,
        RuntimeError,
        OSError,
        KeyError,
        IndexError,
        TypeError,
        ImportError,
    ) as e:
        print(
            f"{model.name} didn't answer ({e.__class__.__name__}: {str(e)[:200]})",
            file=sys.stderr,
        )
        return 42
    print(json.dumps({"reply": reply}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
