"""runtime.py: rat's one runtime. Python 3.9+.

    python runtime.py check
    python runtime.py first FOLDER [--url URL] [--model NAME] [QUESTION]
    python runtime.py start --box BOX --key FILE [--pile FOLDER] [--from NAME=FOLDER ...]
                            [--words FILE]
    python runtime.py start --box BOX --key FILE --mirror REPO [--words FILE]
    python runtime.py servers [--url URL ...]
    python runtime.py serve WEIGHTS [--port N] [--ctx N] [--threads N] [--python PY]
    python runtime.py window --url URL --model NAME [--ctx N]
    python runtime.py ask --box BOX QUESTION
    python runtime.py suggest --box BOX [--weights FILE] [--url URL ...] [--model NAME ...]
                              [--reasoning none|low|medium|high] [--system FILE]
                              QUESTION
    python runtime.py model add --box BOX (--weights FILE | --ollama TAG|all) [--runs URL]
    python runtime.py models --box BOX
    python runtime.py same-way --box BOX --url URL --model NAME [--questions FILE]
                               [--times N] [--reasoning EFFORT]
    python runtime.py drift freeze --box BOX --url URL --model NAME [--questions FILE]
                                   [--weights FILE] [--reasoning EFFORT]
    python runtime.py drift again --box BOX --url URL --model NAME [--weights FILE]
    python runtime.py pin-hooks --box BOX [--now TS]
    python runtime.py code --box BOX --url URL --model NAME [--to REPO] [--steps N]
                           [--python PY]
    python runtime.py fix --box BOX --url URL --model NAME [--to REPO] [--python PY]
                          [--runs N] [TEST ...]

Every verb runs Willow's own command line, from a copy of the commit
willow.pin.json pins (willow_pin.default_root), never a checkout as it
happens to be, and nothing runs when a pinned file differs:

check    the pin holds: Willow's git has the commit, and its files hash to it.
first    one command from a folder to a first answer: a box over FOLDER
         where it is, laid once under RAT_HOME (~/.rat), its key beside it;
         the model servers running here; and with a QUESTION, the answer a
         model running here suggests (the first model the first running
         server offers, or `--model`; `--url` for a server on a port of its own), or with none running, the passages
         the box holds for it. Under an answer, each passage it cites,
         whole: a passage's own words can answer another question, and
         that is yours to see before you seal. Run again, the box made
         before is used.
start    makes your box the first time, by the kernel's own `init`: your
         folder read where it is (`--pile`, or `--from` for several places),
         never copied; with neither, a new folder beside the box (BOX-files).
         The kernel writes your seal key at `--key`, and nothing here reads
         it. Without `--words`, Willow's starter list is copied beside the
         box (BOX-words.txt) for you to edit. A box, key or words list
         that is there already is refused: laid again beside, never over,
         and nothing of a start that fails is left behind.
         `--mirror REPO` is for a repository `code` and `fix` change: what
         rat writes (`--to`) is never a box's pile, an original, so the box
         reads a mirror of REPO's text kept beside it (BOX.rat/mirror),
         brought current once a task and each file rat writes at once.
servers  the model servers running on this machine, and what each offers
         (Willow's local-model).
serve    runs llama-cpp-python's server on WEIGHTS (a .gguf), on this machine
         only (127.0.0.1, port 8080 unless `--port`), named by the file's
         stem, window `--ctx` (8192), in PY (`--python`, this Python by
         default, which needs llama-cpp-python[server]), until you stop it.
         The weights are read into memory once, not mapped from the file:
         mapped, a CPU that repacks them holds them twice (the 7B coder:
         11.2 GB mapped, 6.9 GB not, the same speed). Refused when the
         file's header doesn't read, when `--ctx` is past the window the
         model was trained for, or when this machine hasn't free about what
         the server will hold: the weights, the window's cache, 2 GB more.
         A server the machine kills is started again, 3 times at most; a
         sitting (`code`) or `fix` waiting on it waits up to 300 seconds for
         it to answer again, then asks again.
window   the window a model runs with, as its own server says it (Willow's
         model-window).
ask      the passages your box holds for the question, with no model: the
         kernel's own bite, answered from the index kept beside the box and
         brought current first (Willow's indexed-bite), with the same
         passages, exit code and row on your record. Beside each passage,
         what it `lacks`: the question's words it doesn't hold. What prints
         goes through Willow's privacy: personal numbers and keys withheld,
         and counted.
suggest  a model on this machine suggests an answer from only the passages
         the kernel served; the suggestion waits on your seal. Two tiers, in
         turn: with `--weights`, the model loaded inside this program
         (Willow's in-process, in RAT_PYTHON's Python when llama-cpp-python
         is there), and only after weights-pin finds the file is the one its
         card describes; then a model server on this machine, `--model` more
         than once a ladder (Willow's local-model), its answer asked for with
         the passages it cites and held to them (`--checked`, always,
         in both tiers):
         an answer that adds a word or cites the wrong passage is struck. A tier that has nothing
         to propose (42) passes to the next. What prints goes through
         privacy too.
model    `add` keeps a weights file's card beside the box (Willow's
         weights-card: its SHA-256, size, architecture, licence) and puts
         the card's hash on your record (model-card), so a model can't
         change unseen: the one way a file comes to run in this program.
         `--ollama TAG` (or `all`) makes it from an Ollama tag's own file,
         found from Ollama's manifest (Willow's model-shelf), so `code`'s
         `--model TAG` and `/model TAG` run as that card sets.
         `--runs URL` says the server on this machine that serves that
         file, for a model a server runs. `again` puts the card back on
         your record once you've changed it (what the model's header sets
         for `code` and `fix`: steps, stuck after, flips, mend lines, fix runs,
         test memory).
         `models` lists them.
same-way your questions (BOX.rat/questions.txt, one a line, or
         `--questions`) asked of a model on this machine N times, the same
         way, and how often its answer flips (Willow's same-way). Nothing
         goes on the record.
drift    `freeze` asks your questions once and keeps the answers beside the
         box (BOX.rat/drift/MODEL.json, never over one there); `again` asks
         them again and flags an answer that changed while the model's
         name and card stayed the same (Willow's model-drift). `--weights`
         names the weights file whose card stands for the model, so a new
         card reads as a new model, never as drift.
code     a model on this machine changes code in your repository, one
         action at a time (seat.py): the kernel looks first, Willow's hooks
         hold every call, and each edit, file or command waits for your y.
fix      failing tests made to pass one small task at a time (fix.py): code
         finds the function each failure lands in; a model is asked only to
         fix that function, N times afresh; code compiles and tests each
         answer, and a passing one waits for your y.

Nothing is sent off this machine: every URL is refused unless it is this
machine's, by the add-on that would send to it. Nothing here seals, and
nothing reads your key.

Exit codes are Willow's: 0 done; 42 nothing to say (no server, nothing
served, a reply citing nothing); 2 refused. `check` exits 1 when the pin
doesn't hold, as do the others, since nothing runs on a Willow that differs.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

import willow_pin

ALIVE, ESCALATE, REFUSED = 0, 42, 2

#: what you type to run rat, in what it tells you to type next: the
#: installed command (`__main__.py`) puts its own name here
ME = "python runtime.py"

#: `python SCRIPT ARGS`, but with the script's compiled code kept between
#: runs (osier's): Python compiles a script it is handed from source every
#: time and keeps a module's, so the script is loaded as `__main__` from its
#: file by the loader that reads and writes __pycache__
LAUNCH = (
    "import importlib.util as u,os,sys;"
    "p=sys.argv[1];sys.argv=sys.argv[1:];"
    "os.path.isfile(p) or (print(sys.executable+': can'+chr(39)+'t open file '+repr(p),"
    "file=sys.stderr),sys.exit(2));"
    "sys.path[0]=os.path.dirname(os.path.abspath(p));"
    "s=u.spec_from_file_location('__main__',os.path.abspath(p));m=u.module_from_spec(s);"
    "sys.modules['__main__']=m;s.loader.exec_module(m)"
)

#: each verb passed to a pinned Willow script whole, and that script
VERBS = {
    "servers": ("adapters/stdlib/local-model/local_model.py", "servers"),
    "window": ("adapters/stdlib/model-window/model_window.py", "window"),
}
LOCAL_MODEL = "adapters/stdlib/local-model/local_model.py"
WEIGHTS_CARD = "adapters/stdlib/weights-card/weights_card.py"
WEIGHTS_PIN = "adapters/stdlib/weights-pin/weights_pin.py"
IN_PROCESS = "adapters/deps/in-process/in_process.py"
MODEL_CARD = "adapters/stdlib/model-card/model_card.py"
MODEL_SHELF = "adapters/stdlib/model-shelf/model_shelf.py"
#: where Ollama serves on this machine, the `runs` of a card made from its tag
OLLAMA_URL = "http://127.0.0.1:11434/v1"
SAME_WAY = "adapters/stdlib/same-way/same_way.py"
MODEL_DRIFT = "adapters/stdlib/model-drift/model_drift.py"
INDEX_CACHE = "adapters/stdlib/index-cache/index_cache.py"
INDEXED_BITE = "adapters/stdlib/indexed-bite/indexed_bite.py"
PRIVACY = "adapters/stdlib/privacy/privacy.py"
PIN_FAILED = 1


def willow(
    script: str, *args, root: Path | None = None, python: str = "", **run
) -> subprocess.CompletedProcess:
    """SCRIPT of the pinned Willow (ROOT, once checked), run with ARGS by
    this Python. Raises ValueError, naming each file, when the pin doesn't
    hold."""
    root = pinned_root() if root is None else root
    if "input" not in run:  # a hook is handed its call on standard input
        run["stdin"] = subprocess.DEVNULL
    return subprocess.run(
        [python or sys.executable, "-c", LAUNCH, str(root / script), *map(str, args)],
        capture_output=True, text=True, encoding="utf-8", check=False, **run,
    )  # fmt: skip


def capped(limit: int | None) -> dict:
    """subprocess.run's arguments that hold a run, and what it starts, to
    LIMIT bytes of memory (the address space): a test a model's edit made
    eat memory fails on its own, and the model server beside it lives.
    None, or a system with no such limit (Windows), holds nothing."""
    if not limit:
        return {}
    try:
        import resource
    except ImportError:
        return {}

    def hold():
        # under a hard limit already lower (a shell's ulimit -v), that one holds
        _, hard = resource.getrlimit(resource.RLIMIT_AS)
        most = limit if hard == resource.RLIM_INFINITY else min(limit, hard)
        resource.setrlimit(resource.RLIMIT_AS, (most, hard))

    return {"preexec_fn": hold}


def memory() -> int:
    """This machine's memory in bytes, or 0 when it can't be read."""
    try:
        import os

        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (ValueError, OSError, AttributeError):
        return 0


#: what a test run leaves free beside the model server, for rat itself and the
#: rest of the machine; and the least a test run gets, however little is free
SPARE, LEAST = 2 * 1024**3, 2 * 1024**3


def tests_memory() -> int | None:
    """What a run of the tests may take when no card says: half this
    machine's memory, or, when that is less, what is free now but SPARE. With
    a model server up, a test that eats memory then fails before the machine
    kills the server (2026-12-31: half was 8 GB of 16, beside a 14B's 11).
    None where the memory can't be read."""
    half = memory() // 2
    free = memory_free()
    if not half or free is None:
        return half or None
    return min(half, max(free - SPARE, LEAST))


def refuse(why: str) -> int:
    print(f"refused: {why}", file=sys.stderr)
    return REFUSED


def untestable(python: str) -> str:
    """Why no test can run under PYTHON (this one when none is named); ""
    when they can. Asked before anything else: installed as a tool, rat's own
    Python has no pytest, and every test then reads as failing."""
    py = python or sys.executable
    try:
        got = subprocess.run([py, "-c", "import pytest"], capture_output=True, check=False)  # fmt: skip
    except OSError as e:
        return f"--python {py} can't be run ({e.__class__.__name__})"
    if got.returncode == 0:
        return ""
    return (f"pytest isn't installed for {py}, so no test can run: name the "
            "Python your project's tests run under with --python (its "
            "environment's bin/python), or install pytest for that one")  # fmt: skip


def beside(box: Path) -> Path:
    """Where rat keeps what is the box's but not in it: BOX.rat."""
    d = beside_path(box)
    d.mkdir(exist_ok=True)
    return d


def options(argv: list[str], takes: set, many: set = frozenset()) -> dict | None:
    """--NAME VALUE pairs, each once but those in MANY; None when any isn't."""
    o: dict = {n: [] for n in many}
    it = iter(argv)
    for a in it:
        v = next(it, None)
        if v is None or a not in takes | many or (a in o and a not in many):
            return None
        if a in many:
            o[a].append(v)
        else:
            o[a] = v
    return o


def pin_hooks(argv: list[str]) -> int:
    """Each of the seat's hooks proposed as a hook-pin pin, its file's
    SHA-256 and command, for the person to seal; one sealed and unchanged,
    or waiting, is left as it is. Nothing here seals."""
    import seat

    o = options(argv, {"--box", "--now"})
    if o is None or "--box" not in o:
        return refuse("pin-hooks --box BOX [--now TS]")
    box = Path(o["--box"]).resolve()
    if not (box / "kernel.json").is_file():
        return refuse(f"{box} is not a box: start --box BOX --pile REPO makes one")
    try:
        root = pinned_root()
    except ValueError as e:
        return refuse(f"the Willow pin doesn't hold, so nothing was proposed: {e}")
    hp = load(root, seat.HOOK_PIN, "willow_hook_pin")
    rows, breaks = hp.kernel.read(box / "record.jsonl")
    if breaks:
        return refuse(f"{box}'s record doesn't verify")
    pinned, waiting = hp.pins(box, rows)
    now = ["--now", o["--now"]] if "--now" in o else []
    proposed = 0
    for name in seat.ALL_HOOKS:
        f = root / seat.hook_file(name)
        state, said = hp.state(f, pinned, waiting)
        if state in ("pinned", "waiting"):
            print(f"{name:16} {state}")
            continue
        got = willow(seat.HOOK_PIN, "--box", box, "approve", "--file", f,
                     "--hook", seat.hook_command(root, name), *now, root=root)  # fmt: skip
        if got.returncode != ESCALATE:
            sys.stderr.write(got.stderr)
            return got.returncode or REFUSED
        subj = re.search(r"proposal:[0-9a-f]{64}", got.stdout)
        print(
            f"{name:16} proposed: python kernel.py seal --box {box} {subj[0] if subj else '?'}"
        )
        proposed += 1
    if proposed:
        print("nothing is pinned till you seal each with your key")
    return ESCALATE if proposed else 0


def start(argv: list[str]) -> int:
    o = options(argv, {"--box", "--key", "--pile", "--words", "--mirror"}, {"--from"})
    if (o is None or "--box" not in o or "--key" not in o
            or "--mirror" in o and ("--pile" in o or o["--from"])):  # fmt: skip
        return refuse("start --box BOX --key FILE [--pile FOLDER] [--from NAME=FOLDER ...] "
                      "[--words FILE] | start --box BOX --key FILE --mirror REPO [--words FILE]")  # fmt: skip
    box, key = Path(o["--box"]).resolve(), Path(o["--key"]).resolve()
    for p in (box, key, beside_path(box)):
        if p.exists():
            return refuse(
                f"{p} is there already; a box is laid again beside, never over"
            )
    if not box.parent.is_dir():
        return refuse(f"{box.parent} is not a folder")
    try:
        root = pinned_root()
    except ValueError as e:
        return refuse(f"the Willow pin doesn't hold, so nothing was made: {e}")
    pile = Path(o["--pile"]).resolve() if "--pile" in o else None
    if pile is not None and not pile.is_dir():
        return refuse(f"{pile} is not a folder")
    repo = Path(o["--mirror"]).resolve() if "--mirror" in o else None
    if repo is not None:
        if not repo.is_dir():
            return refuse(f"{repo} is not a folder")
        if overlaps(repo, box) or overlaps(repo, beside_path(box)):
            return refuse(f"{repo} holds the box or is in it: lay the box outside it")
        pile = mirror_path(box)
    made_pile = None
    if pile is None and not o["--from"]:
        made_pile = pile = box.with_name(box.name + "-files")
        if pile.exists():
            return refuse(f"{pile} is there already; name it with --pile to read it")
    made_words, words = None, Path(o["--words"]).resolve() if "--words" in o else None
    if words is not None and not words.is_file():
        return refuse(f"{words} is not a file")
    if words is None:
        words = box.with_name(box.name + "-words.txt")
        if words.exists():
            return refuse(f"{words} is there already; name it with --words to use it")
        got = willow("adapters/stdlib/starter-words/starter.py", "copy", "--to", words,
                     root=root)  # fmt: skip
        if got.returncode != ALIVE:
            return refuse(
                f"starter-words refused: {(got.stderr or got.stdout).strip()}"
            )
        made_words = words
    if made_pile is not None:
        made_pile.mkdir()
    if repo is not None:
        pile.mkdir(parents=True)
        mirror(repo, pile)
    argv = ["init", "--box", box, "--key", key, "--words", words]
    argv += ["--pile", pile] if pile is not None else []
    for f in o["--from"]:
        argv += ["--from", f]
    got = willow("kernel.py", *argv, root=root)
    if got.returncode != ALIVE:  # nothing of this start is left behind
        if made_words is not None:
            made_words.unlink(missing_ok=True)
        if made_pile is not None and not any(made_pile.iterdir()):
            made_pile.rmdir()
        if repo is not None:
            shutil.rmtree(beside_path(box), ignore_errors=True)
        if box.is_dir() and not (box / "record.jsonl").exists():
            shutil.rmtree(box, ignore_errors=True)
        return refuse(
            f"the kernel refused the box: {(got.stderr or got.stdout).strip()}"
        )
    pin = willow_pin.load()
    (beside(box) / "install.json").write_text(json.dumps({
        "willow": pin["commit"], "add_ons": pin["add_ons"], "key": str(key),
        "words": str(words), **({"mirror_of": str(repo)} if repo else {})},
        indent=1) + "\n")  # fmt: skip
    said = keep_index(box, root)
    print(f"your box is {box}")
    print(f"  your seal key is {key}: keep it; nothing here reads it")
    if repo is not None:
        print(f"  it reads a mirror of {repo}, beside it, so rat may write {repo}")
    elif pile is not None:
        print(f"  it reads {pile}{', made for you' if made_pile else ', where it is'}")
    for f in o["--from"]:
        print(f"  it reads {f.split('=', 1)[0]} where it is")
    print(f"  your words list is {words}"
          f"{' (a first-day copy: add your own words)' if made_words else ''}")  # fmt: skip
    print(f"  index: {said}")
    print(f"\nNext:\n  {ME} ask --box {box} your question")
    print(f"  {ME} servers\n  {ME} suggest --box {box} --model NAME your question")
    return ALIVE


def beside_path(box: Path) -> Path:
    return box.parent / (box.name + ".rat")


#: what a mirror leaves out: a repository's machinery, not its text
MIRROR_SKIP = {".git", ".hg", ".svn", ".venv", "venv", "node_modules", "__pycache__",
               ".tox", ".mypy_cache", ".pytest_cache", ".ruff_cache", "build", "dist"}  # fmt: skip
#: the biggest file a mirror holds, in bytes
MIRROR_MOST = 1_000_000


def mirror_path(box: Path) -> Path:
    return beside_path(box) / "mirror"


_LOCKS: dict[str, int] = {}  # the box locks this process holds, and how deep


@contextlib.contextmanager
def box_lock(box: Path):
    """One writer at a time to what is kept beside the box, across processes
    (osier's: flock on POSIX, msvcrt.locking on Windows, a lock file of its
    own). The process that holds it may take it again. Waits for the other."""
    path = str(beside(box) / ".lock")
    if _LOCKS.get(path):
        _LOCKS[path] += 1
        try:
            yield
        finally:
            _LOCKS[path] -= 1
        return
    with open(path, "a+b") as fh:
        try:
            import fcntl
        except ImportError:  # Windows
            import msvcrt

            fh.seek(0)
            while True:
                try:
                    msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
                    break
                except OSError:
                    continue  # LK_LOCK gives up after ten tries: wait on
        else:
            fcntl.flock(fh, fcntl.LOCK_EX)
        _LOCKS[path] = 1
        try:
            yield
        finally:
            del _LOCKS[path]
            if os.name == "nt":
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(fh, fcntl.LOCK_UN)


def mirrored(p: Path, q: Path) -> str:
    """P brought to Q: "new", "changed", "" when Q is P already, or "gone"
    when P is no file a mirror holds (a link, too big, binary) and Q was
    taken out. Q is P whole or as it was, never part: copied beside it, then
    renamed over it."""
    st = p.stat() if p.is_file() and not p.is_symlink() else None
    ok = st is not None and st.st_size <= MIRROR_MOST
    try:
        qs = q.stat()
    except OSError:
        qs = None
    if ok and qs and qs.st_size == st.st_size and qs.st_mtime_ns == st.st_mtime_ns:
        return ""
    if ok:
        with p.open("rb") as f:
            ok = b"\0" not in f.read(8192)
    if not ok:
        if qs is None:
            return ""
        q.unlink()
        return "gone"
    q.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=q.parent, prefix=q.name + ".", suffix=".tmp")
    os.close(fd)
    try:
        shutil.copy2(p, tmp)
        os.replace(tmp, q)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise
    return "changed" if qs else "new"


def mirror(repo: Path, to: Path) -> tuple[int, int, int]:
    """TO made the same as REPO's text: each file under MIRROR_MOST bytes
    with no NUL in its first 8 KB, out of MIRROR_SKIP's folders and no link,
    copied when its size or time differ, and what REPO no longer has taken
    out of TO. REPO is only read. (new, changed, gone)."""
    kept, count = set(), {"new": 0, "changed": 0, "gone": 0, "": 0}
    for top, dirs, names in os.walk(repo):
        dirs[:] = sorted(d for d in dirs if d not in MIRROR_SKIP
                         and not d.endswith(".egg-info")
                         and not os.path.islink(os.path.join(top, d)))  # fmt: skip
        for n in names:
            p = Path(top) / n
            rel = p.relative_to(repo)
            got = mirrored(p, to / rel)
            count[got] += 1
            if got != "gone" and (to / rel).is_file():
                kept.add(rel)
    for top, dirs, names in os.walk(to, topdown=False):
        for n in names:
            q = Path(top) / n
            if q.relative_to(to) not in kept:
                q.unlink()
                count["gone"] += 1
        if Path(top) != to and not os.listdir(top):
            os.rmdir(top)
    return count["new"], count["changed"], count["gone"]


def mirror_of(box: Path) -> Path | None:
    """The repository BOX's pile mirrors, when `start --mirror` made it."""
    try:
        got = json.loads((beside_path(box) / "install.json").read_text())
        return Path(got["mirror_of"]) if got.get("mirror_of") else None
    except (OSError, ValueError, KeyError):
        return None


def keep_mirror(box: Path, repo: Path) -> tuple[int, int, int] | None:
    """BOX's mirror brought current, when it is REPO's, one writer at a
    time: (new, changed, gone), or None when BOX mirrors no REPO."""
    if mirror_of(box) != repo:
        return None
    with box_lock(box):
        return mirror(repo, mirror_path(box))


def mirror_one(box: Path, repo: Path, p: Path) -> None:
    """P, a file of REPO rat just wrote, brought to BOX's mirror alone, when
    it mirrors REPO: no walk of the repository for one file."""
    if mirror_of(box) != repo:
        return
    rel = p.resolve().relative_to(repo)
    if MIRROR_SKIP & set(rel.parts) or any(x.endswith(".egg-info") for x in rel.parts):
        return
    with box_lock(box):
        mirrored(p, mirror_path(box) / rel)


def overlaps(a: Path, b: Path) -> bool:
    return a == b or a in b.parents or b in a.parents


def writable(box: Path, to: Path) -> str:
    """Why rat may not write TO with BOX, or "": TO is the box, beside it,
    or what it reads (its pile, a --from folder), or holds one of them."""
    try:
        doc = json.loads((box / "kernel.json").read_text())
    except (OSError, ValueError):
        doc = {}
    read = [doc.get("pile")] + [
        v for f in doc.get("from") or [] for v in ([f] if isinstance(f, str) else
                                                   list(f.values()) if isinstance(f, dict) else [])]  # fmt: skip
    for what, p in [("the box", box), ("beside the box", beside_path(box))] + [
            ("what the box reads", Path(r)) for r in read if isinstance(r, str) and r]:  # fmt: skip
        p = p.resolve()
        if overlaps(to, p):
            return (f"{to} is {what} ({p}) or holds it, and rat never writes an "
                    "original: start --mirror REPO lays a box that reads a mirror of it")  # fmt: skip
    return ""


def pinned_root() -> Path:
    """The pinned Willow; raises ValueError naming each file that differs."""
    root = willow_pin.default_root()
    off = willow_pin.problems(root)
    if off:
        raise ValueError(f"{root}: " + "; ".join(off))
    return root


def load(root: Path, rel: str, name: str):
    """A module of the pinned Willow, by its file, loaded once (osier's way:
    ask runs Willow's bite in this program, which is what makes it fast)."""
    if name in sys.modules:
        return sys.modules[name]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    spec = importlib.util.spec_from_file_location(name, root / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def index_of(box: Path) -> Path:
    return beside(box) / "index"


def keep_index(box: Path, root: Path) -> str:
    """Bring the box's index current; say what index-cache said."""
    at = index_of(box)
    got = willow(INDEX_CACHE, "--box", box, "--to", at, root=root)
    if at.is_dir():
        os.chmod(at, 0o700)
    return (got.stdout or got.stderr).strip()


def lacking(root: Path, box: Path, question: str, doc: dict) -> dict:
    """Beside each passage served, the question's content words it doesn't
    hold, by the kernel's own matching, with the box's words list (osier's).
    What is served, and its order, stay the kernel's."""
    kernel = load(root, "kernel.py", "kernel")
    want = sorted(set(kernel.words(question)) - kernel.FUNCTION)
    try:
        cfg = json.loads((box / "kernel.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    alias: dict = {}
    if isinstance(cfg, dict) and "words" in cfg:
        got, _, why = kernel.read_words(Path(cfg["words"]), box)
        alias = got if not why and got else {}
    for s in doc.get("served", []):
        c = {"text": s["text"], "path": s["where"].rsplit(":", 1)[0]}
        s["lacks"] = [w for w in want if not kernel.held_by(w, kernel.toks(c), alias)]
    return doc


def withheld(root: Path, doc: dict) -> dict:
    """The same passages through privacy's own scrub: personal data and keys
    withheld, and counted (osier's)."""
    privacy = load(root, PRIVACY, "willow_privacy")
    found: dict = {}
    for s in doc.get("served", []):
        listed = privacy.password_list(s["where"].rsplit(":", 1)[0])
        s["text"] = privacy.scrub(s["text"], found, listed)
    if "answer" in doc:
        doc["answer"] = privacy.scrub(doc["answer"], found)
    doc["withheld"] = dict(sorted(found.items()))
    return doc


def scrubbed(root: Path, out: str, err: str) -> tuple[str, str]:
    """What a Willow command printed, through privacy, with what it withheld."""
    privacy = load(root, PRIVACY, "willow_privacy")
    found: dict = {}
    out, err = privacy.scrub(out, found), privacy.scrub(err, found)
    if found:
        err += "withheld by privacy: " + ", ".join(
            f"{n} {k}" for k, n in sorted(found.items())) + "\n"  # fmt: skip
    return out, err


def read(box: Path, question: str) -> dict:
    """What `ask` prints, as a dict with its exit code; a refusal as
    {"state": "refused", "why", "said", "code"}."""
    try:
        root = pinned_root()
    except ValueError as e:
        return {"state": "refused", "why": f"refused: the Willow pin doesn't hold: {e}\n",
                "said": "", "code": PIN_FAILED}  # fmt: skip
    if not (box / "kernel.json").is_file():
        return {"state": "refused", "why": f"refused: {box} is not a box: start makes one\n",
                "said": "", "code": REFUSED}  # fmt: skip
    ib = load(root, INDEXED_BITE, "willow_indexed_bite")
    at = index_of(box)
    code, out, err = ib.bite(box, question, at, keep=True)
    if at.is_dir():
        os.chmod(at, 0o700)
    try:
        doc = json.loads(out)
    except ValueError:  # a refusal: the kernel's words, untouched
        return {"state": "refused", "why": err, "said": out, "code": code}
    doc = withheld(root, lacking(root, box, question, doc))
    doc["code"] = code
    return doc


def ask(argv: list[str]) -> int:
    if len(argv) < 3 or argv[0] != "--box":
        return refuse("ask --box BOX QUESTION")
    doc = read(Path(argv[1]).resolve(), " ".join(argv[2:]))
    code = doc.pop("code")
    if doc["state"] == "refused":
        print(doc["said"], end="")
        print(doc["why"], end="", file=sys.stderr)
        return code
    print(json.dumps(doc, ensure_ascii=False))
    return code


def models_of(box: Path) -> Path:
    return beside(box) / "models"


def card_of(box: Path, weights: Path) -> Path:
    """A weights file's card: one per file name, kept beside the box."""
    return models_of(box) / f"{weights.name}.md"


def on_this_machine(url: str) -> bool:
    import ipaddress
    import urllib.parse

    host = urllib.parse.urlsplit(url).hostname or ""
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def ollama_tags(root: Path | None = None) -> dict[str, Path]:
    """Each Ollama tag on this machine and its weights file, read from
    Ollama's own manifests by Willow's model-shelf: the file is named by its
    SHA-256, so nothing is hashed to find it."""
    root = root or pinned_root()
    shelf = load(root, MODEL_SHELF, "willow_model_shelf")
    out: dict[str, Path] = {}
    for runtime_name, folders in shelf.places(Path.home(), dict(os.environ), Path("/")):
        if runtime_name != "ollama":
            continue
        for folder in folders:
            if folder.is_dir():
                for m in shelf.ollama(folder):
                    if m.path.is_file():
                        out.setdefault(m.name, m.path)
    return out


def model(argv: list[str]) -> int:
    o = (
        options(argv[1:], {"--box", "--weights", "--runs", "--ollama"})
        if argv[:1] == ["add"]
        else options(argv[1:], {"--box", "--weights"})
        if argv[:1] == ["again"]
        else None
    )
    if (
        o is None
        or "--box" not in o
        or ("--weights" in o) == ("--ollama" in o and argv[0] == "add")
        or (argv[0] == "again" and "--weights" not in o)
    ):
        return refuse("model add --box BOX (--weights FILE [--runs URL] | --ollama TAG|all) | "
                      "model again --box BOX --weights FILE")  # fmt: skip
    if argv[0] == "again":
        return again(Path(o["--box"]).resolve(), Path(o["--weights"]).resolve())
    if "--ollama" in o:
        return from_ollama(Path(o["--box"]).resolve(), o["--ollama"], o.get("--runs", OLLAMA_URL))  # fmt: skip
    return add_card(Path(o["--box"]).resolve(), Path(o["--weights"]).resolve(), o.get("--runs"))  # fmt: skip


def from_ollama(box: Path, tag: str, runs: str) -> int:
    """A card for an Ollama tag, or for every tag here without one (`all`):
    its weights file found from Ollama's manifest, its card made as any's."""
    try:
        tags = ollama_tags()
    except ValueError as e:
        return refuse(f"the Willow pin doesn't hold, so nothing was added: {e}")
    if tag != "all" and tag not in tags:
        near = ", ".join(sorted(tags)[:8]) or "none"
        return refuse(f"{tag} isn't an Ollama tag on this machine (Ollama has: {near})")
    want = sorted(tags) if tag == "all" else [tag]
    code = ALIVE
    for t in want:
        same = [u for u in want if u < t and tags[u] == tags[t]]
        if card_of(box, tags[t]).exists():
            print(f"{t}: has a card already" + (f" (the same file as {same[0]})" if same else ""))  # fmt: skip
            continue
        print(f"{t}: {tags[t].name[:19]}…")
        got = add_card(box, tags[t], runs, name=t)
        code = code if got == ALIVE else got
    return code


def add_card(box: Path, weights: Path, runs: str | None, name: str = "") -> int:
    """WEIGHTS' card beside BOX, its hash on your record; NAME, when given,
    is what a server calls the model (an Ollama tag), kept as `serves`."""
    o = {"--box": str(box), "--weights": str(weights)}
    if runs:
        o["--runs"] = runs
    if "--runs" in o and not on_this_machine(o["--runs"]):
        return refuse(
            f"{o['--runs']} is not on this machine; rat runs no model elsewhere"
        )
    box, weights = Path(o["--box"]).resolve(), Path(o["--weights"]).resolve()
    if not (box / "kernel.json").is_file():
        return refuse(f"{box} is not a box: start makes one")
    if not weights.is_file():
        return refuse(f"{weights} is not a file")
    card = card_of(box, weights)
    if card.exists():
        return refuse(f"{weights.name} has a card already ({card}); a file of that name "
                      "is added once")  # fmt: skip
    try:
        root = pinned_root()
    except ValueError as e:
        return refuse(f"the Willow pin doesn't hold, so nothing was added: {e}")
    card.parent.mkdir(exist_ok=True)
    got = willow(WEIGHTS_CARD, "--from", weights, "--to", card, root=root)
    sys.stdout.write(got.stdout)
    sys.stderr.write(got.stderr)
    if got.returncode != ALIVE:
        return got.returncode
    more = (f"runs: {o['--runs']}\n" if "--runs" in o else "") + (
        f"serves: {name}\n" if name else ""
    )
    text = card.read_text(encoding="utf-8")
    head = text.split("-->", 1)[0]
    if name:
        # an Ollama tag's card goes by the tag: two tags of one model (a q4 and
        # a q8) share the header's name, and model-card keeps one row a name
        text = (
            re.sub(r"^name: .*\n", "", text, count=1, flags=re.M)
            if re.search(r"^name: ", head, re.M)
            else text
        )
        more += f"name: {name}\n"
    if more:
        card.write_text(text.replace("-->", f"{more}-->", 1), encoding="utf-8")
    got = willow(MODEL_CARD, "add", "--box", box, "--from", card, root=root)
    sys.stdout.write(got.stdout)
    sys.stderr.write(got.stderr)
    if got.returncode != ALIVE:  # a card not on the record is no card: none is kept
        card.unlink()
    return got.returncode


def again(box: Path, weights: Path) -> int:
    """A card you changed, on your record again (model-card's new row,
    replacing the last), so what it now says is what runs."""
    card = card_of(box, weights)
    if not card.is_file():
        return refuse(f"{weights.name} has no card: model add makes one")
    try:
        root = pinned_root()
    except ValueError as e:
        return refuse(f"the Willow pin doesn't hold, so nothing was added: {e}")
    got = willow(MODEL_CARD, "add", "--box", box, "--from", card, root=root)
    sys.stdout.write(got.stdout)
    sys.stderr.write(got.stderr)
    return got.returncode


def models(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] != "--box":
        return refuse("models --box BOX")
    at = models_of(Path(argv[1]).resolve())
    cards = sorted(at.glob("*.md")) if at.is_dir() else []
    for c in cards:
        head = dict(
            line.split(": ", 1)
            for line in c.read_text(encoding="utf-8").split("-->", 1)[0].splitlines()
            if ": " in line
        )
        print(f"{head.get('file', c.stem)}  sha256={head.get('sha256', '?')[:12]}…  "
              f"{head.get('bytes', '?')} bytes  {head.get('licence', 'licence unknown')}")  # fmt: skip
    if not cards:
        print("no model added: model add --box BOX --weights FILE")
    return ALIVE if cards else ESCALATE


def questions_of(box: Path, o: dict) -> Path:
    return (
        Path(o["--questions"]).resolve()
        if "--questions" in o
        else beside(box) / "questions.txt"
    )


def same_way(argv: list[str]) -> int:
    o = options(
        argv, {"--box", "--url", "--model", "--questions", "--times", "--reasoning"}
    )
    if o is None or not {"--box", "--url", "--model"} <= set(o):
        return refuse("same-way --box BOX --url URL --model NAME [--questions FILE] "
                      "[--times N] [--reasoning EFFORT]")  # fmt: skip
    box = Path(o["--box"]).resolve()
    asked = questions_of(box, o)
    if not asked.is_file():
        return refuse(f"no questions at {asked}: write yours there, one a line")
    more = [x for k in ("--times", "--reasoning") if k in o for x in (k, o[k])]
    return passed("same-way", SAME_WAY, "--box", [str(box), "--url", o["--url"], "--model",
                  o["--model"], "--questions", str(asked), *more])  # fmt: skip


def drift(argv: list[str]) -> int:
    verb = argv[0] if argv else ""
    takes = {"--box", "--url", "--model", "--weights"}
    o = options(
        argv[1:],
        takes | ({"--questions", "--reasoning"} if verb == "freeze" else set()),
    )
    if (
        verb not in ("freeze", "again")
        or o is None
        or not {"--box", "--url", "--model"} <= set(o)
    ):
        return refuse("drift freeze|again --box BOX --url URL --model NAME [--weights FILE] "
                      "[--questions FILE] [--reasoning EFFORT]")  # fmt: skip
    box = Path(o["--box"]).resolve()
    if not (box / "kernel.json").is_file():
        return refuse(f"{box} is not a box: start makes one")
    card = []
    if "--weights" in o:
        c = card_of(box, Path(o["--weights"]).resolve())
        if not c.is_file():
            return refuse(
                f"{Path(o['--weights']).name} isn't a model added to this box"
            )
        card = ["--card", str(c)]
    frozen = (
        beside(box)
        / "drift"
        / (re.sub(r"[^A-Za-z0-9._-]", "_", o["--model"]) + ".json")
    )
    try:
        root = pinned_root()
    except ValueError as e:
        return refuse(f"the Willow pin doesn't hold, so nothing was asked: {e}")
    if verb == "again":
        if not frozen.is_file():
            return refuse(f"nothing frozen for {o['--model']}: drift freeze first")
        got = willow(MODEL_DRIFT, "again", "--box", box, "--url", o["--url"], "--frozen",
                     frozen, *card, root=root)  # fmt: skip
        out, err = scrubbed(root, got.stdout, got.stderr)
        sys.stdout.write(out)
        sys.stderr.write(err)
        return got.returncode
    if frozen.exists():
        return refuse(f"{frozen} is there already: answers are frozen once; move it aside "
                      "to freeze anew")  # fmt: skip
    asked = questions_of(box, o)
    if not asked.is_file():
        return refuse(f"no questions at {asked}: write yours there, one a line")
    more = ["--reasoning", o["--reasoning"]] if "--reasoning" in o else []
    got = willow(MODEL_DRIFT, "freeze", "--box", box, "--url", o["--url"], "--model",
                 o["--model"], "--questions", asked, *card, *more, root=root)  # fmt: skip
    if got.returncode != ALIVE:
        out, err = scrubbed(root, got.stdout, got.stderr)
        sys.stdout.write(out)
        sys.stderr.write(err)
        return got.returncode
    frozen.parent.mkdir(exist_ok=True)
    os.chmod(frozen.parent, 0o700)  # your questions' answers, kept for you alone
    frozen.write_text(got.stdout, encoding="utf-8")
    n = len(json.loads(got.stdout).get("asked", []))
    print(f"froze {n} answer{'s' if n != 1 else ''} from {o['--model']} at {frozen}")
    sys.stderr.write(got.stderr)
    return ALIVE


def tier(root: Path, name: str, got: subprocess.CompletedProcess) -> int:
    """Say what a tier said, through privacy; its exit code."""
    out, err = scrubbed(root, got.stdout, got.stderr)
    print(f"## {name}")
    sys.stdout.write(out)
    sys.stderr.write(err)
    return got.returncode


def suggest(argv: list[str]) -> int:
    """The tiers, in turn: in this program on pinned weights, then a server."""
    argv = ["--checked", *[a for a in argv if a != "--checked"]]
    if "--weights" not in argv:
        return passed("suggest", LOCAL_MODEL, "ask", argv)
    at = argv.index("--weights")
    if at + 1 >= len(argv):
        return refuse("suggest --weights FILE")
    weights = Path(argv[at + 1]).resolve()
    rest = argv[:at] + argv[at + 2 :]
    box = (
        Path(rest[rest.index("--box") + 1]).resolve() if "--box" in rest[:-1] else None
    )
    if box is None or not (box / "kernel.json").is_file():
        return refuse("suggest --box BOX: a box start made")
    try:
        root = pinned_root()
    except ValueError as e:
        return refuse(f"the Willow pin doesn't hold, so nothing ran: {e}")
    card = card_of(box, weights)
    if not weights.is_file():
        return refuse(f"{weights} is not a file")
    if not card.is_file():
        return refuse(f"{weights.name} isn't a model added to this box: "
                      f"model add --box {box} --weights {weights}")  # fmt: skip
    held = willow(WEIGHTS_PIN, "--card", card, "--from", weights, root=root)
    if held.returncode != ALIVE:
        sys.stdout.write(held.stdout)
        return refuse(f"{weights.name} isn't the file its card describes, so it "
                      "wasn't loaded")  # fmt: skip
    # in-process takes --checked, the box, the voice and the question; the
    # ladder's own options are the server tier's
    mine, server = [rest[0]], [rest[0]]
    it = iter(rest[1:-1])  # rest[0] is --checked
    for a in it:
        v = next(it, "")
        server += [a, v]
        if a in ("--box", "--system", "--now"):
            mine += [a, v]
    got = willow(IN_PROCESS, "ask", *mine, "--model", weights, rest[-1], root=root,
                 python=os.environ.get("RAT_PYTHON", ""))  # fmt: skip
    code = tier(root, "in this program", got)
    if code != ESCALATE:
        return code
    got = willow(LOCAL_MODEL, "ask", *server, rest[-1], root=root)
    return tier(root, "a model server on this machine", got)


def passed(verb: str, script: str, theirs: str, argv: list[str]) -> int:
    """VERB run as SCRIPT's THEIRS, whole, what it prints through privacy."""
    try:
        root = pinned_root()
    except ValueError as e:
        print(
            f"refused: the Willow pin doesn't hold, so nothing ran: {e}",
            file=sys.stderr,
        )
        return PIN_FAILED
    got = willow(script, theirs, *argv, root=root)
    out, err = scrubbed(root, got.stdout, got.stderr)
    sys.stdout.write(out)
    sys.stderr.write(err.replace(Path(script).name, f"{ME.split()[-1]} {verb}"))
    return got.returncode


#: what `servers` prints of a server running: NAME URL MODEL, MODEL, ...
RUNNING = re.compile(r"^(\S+)\s+(\S+)\s+(.+)$")


def first(argv: list[str]) -> int:
    """A stranger's first answer: the box made once over FOLDER, the servers
    running here, and the QUESTION asked of the first model, or of the box
    alone when none runs."""
    flags = {"--model": "", "--url": ""}
    rest = argv[1:]
    while rest[:1] and rest[0] in flags:  # FOLDER, then its flags, then the question
        if len(rest) < 2 or flags[rest[0]]:
            return refuse("first FOLDER [--url URL] [--model NAME] [QUESTION]")
        flags[rest[0]], rest = rest[1], rest[2:]
    if not argv or argv[0] in flags:
        return refuse("first FOLDER [--url URL] [--model NAME] [QUESTION]")
    model, argv = flags["--model"], argv[:1] + rest
    folder, question = Path(argv[0]).expanduser().resolve(), " ".join(argv[1:]).strip()
    if not folder.is_dir():
        return refuse(f"{folder} is not a folder")
    home = Path(os.environ.get("RAT_HOME", Path.home() / ".rat")).expanduser()
    tag = hashlib.sha256(str(folder).encode()).hexdigest()[:8]
    at = home / f"{folder.name or 'files'}-{tag}"
    box, key = at / "box", at / "key"
    if (box / "kernel.json").is_file():
        print(f"box    {box}, over {folder}, made before")
    else:
        at.mkdir(parents=True, exist_ok=True)
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = start(["--box", str(box), "--key", str(key), "--pile", str(folder)])
        if code != ALIVE:
            return code
        print(f"box    {box}, over {folder}, read where it is")
        print(
            f"key    {key}: your seal key, written by Willow's kernel; nothing here reads it"
        )
    got = willow(
        LOCAL_MODEL, "servers", *(["--url", flags["--url"]] if flags["--url"] else [])
    )
    running = [m.groups() for m in map(RUNNING.match, got.stdout.splitlines())
               if m and m.group(3) not in ("not running", "offers no model")]  # fmt: skip
    if running:
        for name, url, offers in running:
            print(f"server {name} at {url}: {offers}")
    else:
        print("server none running here: start one (Ollama, llama.cpp's llama-server, "
              f"LM Studio, ...), or `{ME} serve MODEL.gguf`, "
              "for a model's answer")  # fmt: skip
    url = running[0][1] if running else ""
    if not model and running:
        model = running[0][2].split(", ")[0]
    if not question:
        print(f"next   {ME} first {folder} your question")
        return ALIVE
    if not running:
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            code = ask(["--box", str(box), question])
        try:
            served = json.loads(said.getvalue()).get("served", [])
        except ValueError:
            sys.stdout.write(said.getvalue())
            return code
        if not served:
            print(
                "answer your box holds nothing for it, so no model would be asked either"
            )
            return code
        print("answer the passages your box holds for it, with no model:")
        for p in served:
            print(
                f"  {p.get('where', '')}  {' '.join(str(p.get('text', '')).split())[:300]}"
            )
        return code
    print(
        f"answer {model} suggests, from the passages your box holds; it waits on your seal:"
    )
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        code = suggest(["--box", str(box), "--url", url, "--model", model, question])
    sys.stdout.write(said.getvalue())
    cited(box, question, said.getvalue())
    return code


CITE = re.compile(r"\[(\d+)\]")


def cited(box: Path, question: str, out: str) -> None:
    """Under the answer, each passage it cites, whole, where it is from: what
    you judge it by before you seal, since a passage's own words can answer
    another question. The kernel serves the same passages for the same words,
    so these are the ones the model was given."""
    nums = list(dict.fromkeys(int(n) for n in CITE.findall(out)))
    if not nums:
        return
    # through privacy, as ask's; numbered as openai-compatible numbers them, echoes left out
    served = [s for s in read(box, question).get("served", []) if not s.get("echo")]
    for n in nums:
        if 1 <= n <= len(served):
            p = served[n - 1]
            text = " ".join(str(p.get("text", "")).split())
            print(f"cites  [{n}] {p.get('where', '')}  {text}")
        else:
            print(f"cites  [{n}] no passage: {len(served)} were served")


def serve(argv: list[str]) -> int:
    """llama-cpp-python's server on WEIGHTS, on this machine only, the
    weights read into memory once (not mapped), in the foreground."""
    usage = "serve WEIGHTS [--port N] [--ctx N] [--threads N] [--python PY]"
    flags = {"--port": "8080", "--ctx": "8192", "--threads": "", "--python": ""}
    weights, rest = None, list(argv)
    while rest:
        if rest[0] in flags and len(rest) > 1:
            flags[rest[0]], rest = rest[1], rest[2:]
        elif weights is None and not rest[0].startswith("--"):
            weights, rest = Path(rest[0]).expanduser().resolve(), rest[1:]
        else:
            return refuse(usage)
    if weights is None:
        return refuse(usage)
    if not weights.is_file() or weights.suffix != ".gguf":
        return refuse(f"{weights} is not a .gguf file")
    numbers = ("--port", "--ctx") + (("--threads",) if flags["--threads"] else ())
    if not all(flags[f].isdigit() and int(flags[f]) > 0 for f in numbers):
        return refuse(f"{', '.join(numbers)} are whole numbers above 0")
    py = flags["--python"] or sys.executable
    has = subprocess.run(
        [py, "-c", "import llama_cpp.server"], capture_output=True, check=False
    )
    if has.returncode != 0:
        return refuse(
            f"{py} hasn't llama-cpp-python's server: pip install 'llama-cpp-python[server]'"
        )
    ctx, meta = int(flags["--ctx"]), gguf_meta(weights)
    if meta is None:
        return refuse(f"{weights} doesn't read as GGUF")
    arch = meta.get("general.architecture", "")
    trained = meta.get(f"{arch}.context_length")
    if isinstance(trained, int) and ctx > trained:
        return refuse(
            f"--ctx {ctx} is past the {trained} {weights.name} was trained for"
        )
    need, free = serving_bytes(weights, meta, ctx), memory_free()
    if free is not None and need > free:
        return refuse(f"{weights.name} at window {ctx} needs about {need / 1024**3:.1f} GB "
                      f"and this machine has {free / 1024**3:.1f} GB free; nothing was started")  # fmt: skip
    name = weights.stem
    print(f"serve  {name} at http://127.0.0.1:{flags['--port']}/v1, window {flags['--ctx']}, "
          "the weights read into memory once; Ctrl-C stops it", flush=True)  # fmt: skip
    # the server keeps every token's score by default, for logprobs rat never
    # asks for: 4 GB more by a long prompt (2026-12-29), the replies the same
    cmd = [py, "-m", "llama_cpp.server", "--model", str(weights), "--model_alias", name,
           "--host", "127.0.0.1", "--port", flags["--port"], "--n_ctx", flags["--ctx"],
           "--use_mmap", "false", "--logits_all", "false",
           *(["--n_threads", flags["--threads"]] if flags["--threads"] else [])]  # fmt: skip
    for again in range(RESTARTS + 1):
        try:
            code = subprocess.run(cmd, check=False).returncode
        except KeyboardInterrupt:
            return ALIVE
        if code == -signal.SIGILL:
            # a build for another CPU: starting it again ends the same way
            # (2026-12-27: a container moved to another machine)
            print(f"serve  the server stopped at an instruction this CPU hasn't (signal "
                  f"{-code}): its llama-cpp-python was built for another machine; build it "
                  f"for this one with `{py} -m pip install --force-reinstall --no-deps "
                  "--no-binary llama-cpp-python llama-cpp-python`", flush=True)  # fmt: skip
            return 128 - code
        if code >= 0 or again == RESTARTS:  # it ended itself, or the restarts ran out
            break
        print(f"serve  the server was killed (signal {-code}; out of memory, most likely); "
              f"starting it again, {again + 1} of {RESTARTS}", flush=True)  # fmt: skip
    if code < 0:
        print(f"serve  killed {RESTARTS + 1} times; not started again", flush=True)
    return code if code >= 0 else 128 - code


#: how many times serve starts again a server the machine killed
RESTARTS = 3
#: what a server holds beside the weights and the window's cache: Python,
#: llama.cpp's buffers (the 7B coder at 8192: 6.6 GiB held, 4.8 of it the two)
SERVING = 2 * 1024**3
_GGUF = {0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i", 6: "<f", 7: "<?",
         10: "<Q", 11: "<q", 12: "<d"}  # fmt: skip


def gguf_meta(path: Path) -> dict | None:
    """A GGUF file's key-value header (arrays skipped), or None when the
    file isn't GGUF or is cut short."""
    import struct

    out: dict = {}
    try:
        with open(path, "rb") as f:

            def take(fmt):
                n = struct.calcsize(fmt)
                b = f.read(n)
                if len(b) != n:
                    raise ValueError("cut short")
                return struct.unpack(fmt, b)

            def text():
                (n,) = take("<Q")
                return f.read(n).decode("utf-8", "replace")

            def value(t):
                if t == 8:
                    return text()
                if t == 9:
                    item, n = take("<IQ")
                    if item in _GGUF:
                        f.seek(struct.calcsize(_GGUF[item]) * n, 1)
                    else:
                        for _ in range(n):
                            value(item)
                    return None
                if t not in _GGUF:
                    raise ValueError(f"type {t}")
                return take(_GGUF[t])[0]

            if f.read(4) != b"GGUF":
                return None
            take("<I")
            _, pairs = take("<QQ")
            for _ in range(pairs):
                key = text()
                (t,) = take("<I")
                out[key] = value(t)
    except (OSError, ValueError, struct.error):
        return None
    return out


def serving_bytes(weights: Path, meta: dict, ctx: int) -> int:
    """About what a server holds for WEIGHTS at window CTX: the weights,
    the window's cache (keys and values, 16-bit, every layer) and SERVING."""
    a = meta.get("general.architecture", "")
    layers, heads = meta.get(f"{a}.block_count"), meta.get(f"{a}.attention.head_count")
    kv, width = (
        meta.get(f"{a}.attention.head_count_kv", heads),
        meta.get(f"{a}.embedding_length"),
    )
    head = meta.get(f"{a}.attention.key_length") or (
        width // heads if width and heads else 0
    )
    cache = 2 * layers * ctx * kv * head * 2 if layers and kv and head else 0
    return weights.stat().st_size + cache + SERVING


def memory_free() -> int | None:
    """The bytes this machine has free for a new program (MemAvailable), or
    None where it can't be read."""
    try:
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        return None
    return None


def main(argv: list[str]) -> int:
    if argv == ["check"]:
        return willow_pin.main(["check"])
    if argv[:1] == ["first"]:
        return first(argv[1:])
    if argv[:1] == ["start"]:
        return start(argv[1:])
    if argv[:1] == ["serve"]:
        return serve(argv[1:])
    if argv[:1] == ["ask"]:
        return ask(argv[1:])
    if argv[:1] == ["suggest"]:
        return suggest(argv[1:])
    if argv[:1] == ["model"]:
        return model(argv[1:])
    if argv[:1] == ["models"]:
        return models(argv[1:])
    if argv[:1] == ["same-way"]:
        return same_way(argv[1:])
    if argv[:1] == ["drift"]:
        return drift(argv[1:])
    if argv[:1] == ["pin-hooks"]:
        return pin_hooks(argv[1:])
    if argv[:1] == ["code"]:
        import seat

        return seat.main(argv[1:])
    if argv[:1] == ["fix"]:
        import fix

        return fix.main(argv[1:])
    if not argv or argv[0] not in VERBS:
        print(
            __doc__.split("\n\n")[1].replace("python runtime.py", ME), file=sys.stderr
        )
        return REFUSED
    script, verb = VERBS[argv[0]]
    return passed(argv[0], script, verb, argv[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
