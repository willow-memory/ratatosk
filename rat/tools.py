"""tools.py: what the seat's actions do to a repository. Python 3.9+.

The bodies are ratatosk's (ratatosk/tools.py): a read is numbered and cut
loudly, never silently; an edit's old text must occur exactly once; a
command is one program and its arguments with no shell, and a timeout ends
everything it started. What is new here is the fence: every path is the
repository's, and one outside it is refused before anything is touched.

Each function returns what the model is told, as prose: what went wrong and
what to do next, in one or two lines (ratatosk's `problem`).
"""

from __future__ import annotations

import os
import shlex
import signal
import subprocess
from pathlib import Path

#: the most of a read, or of a command's output, the model is shown
MOST = 6000
#: the most lines one Read shows
LINES = 300
#: how long a command may run
TIMEOUT = 120
#: the most file names one Glob lists
NAMES = 200

#: programs that are a shell in disguise: `sh -c` would make "no shell" false
DISGUISED = {
    "sh": ("-c",), "bash": ("-c",), "zsh": ("-c",), "dash": ("-c",), "ksh": ("-c",),
    "python": ("-c",), "python3": ("-c",), "perl": ("-e",), "ruby": ("-e",),
    "node": ("-e", "--eval"),
}  # fmt: skip


def problem(fault: str, remedy: str = "") -> str:
    return f"{fault}\n{remedy}" if remedy else fault


def clip(text: str, most: int = MOST) -> str:
    """Cut loudly: silence would read as a short file."""
    if len(text) <= most:
        return text
    return (f"{text[:most]}\n[cut: the first {most:,} of {len(text):,} characters; "
            f"{len(text) - most:,} not shown]")  # fmt: skip


def inside(repo: Path, path: str) -> Path | None:
    """PATH as a file of REPO (relative to it, or absolute within it); None
    when it is outside, or in .git."""
    if not isinstance(path, str) or not path.strip():
        return None
    p = Path(path.strip())
    p = (p if p.is_absolute() else repo / p).resolve()
    try:
        rel = p.relative_to(repo.resolve())
    except ValueError:
        return None
    return None if rel.parts[:1] == (".git",) else p


#: the most files a missing path's reply names
BESIDE = 12


def missing(repo: Path, p: Path, path: str, remedy: str) -> str:
    """PATH doesn't exist: name the files of its kind in the nearest folder
    of it that does, below the repository's top, so a guessed name is
    answered with the real ones and not with a new file; else REMEDY."""
    top = repo.resolve()
    d = p.parent
    while d != top and not d.is_dir():
        d = d.parent
    names = [] if d == top else sorted(
        f.relative_to(top).as_posix() for f in d.iterdir()
        if f.is_file() and f.suffix == p.suffix
    )  # fmt: skip
    if not names:
        return problem(f"{path} does not exist.", remedy)
    more = len(names) - BESIDE
    shown = ", ".join(names[:BESIDE]) + (f", and {more} more" if more > 0 else "")
    return problem(f"{path} does not exist. Beside it: {shown}.",
                   "Read the one that holds what the task names.")  # fmt: skip


def read(repo: Path, path: str, start: int = 1, lines_most: int = LINES,
         most: int = MOST) -> str:  # fmt: skip
    p = inside(repo, path)
    if p is None:
        return problem(f"{path!r} is not a file of this repository.",
                       "Give a path relative to the repository; Glob finds one.")  # fmt: skip
    if not p.exists():
        return missing(repo, p, path, "Glob or Search finds the file.")
    if p.is_dir():
        return problem(f"{path} is a folder.", f"Glob {path}/* lists it.")
    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    start = max(
        1, start if isinstance(start, int) and not isinstance(start, bool) else 1
    )
    shown = lines[start - 1 : start - 1 + lines_most]
    width = len(str(start + len(shown)))
    out = "\n".join(f"{n:>{width}}\t{s}" for n, s in enumerate(shown, start))
    if start - 1 + len(shown) < len(lines):
        out += (f"\n[lines {start} to {start - 1 + len(shown)} of {len(lines)}; "
                f"Read with from {start + len(shown)} for more]")  # fmt: skip
    return clip(out or "(empty file)", most)


def glob(repo: Path, pattern: str) -> str:
    if (
        not isinstance(pattern, str)
        or not pattern.strip()
        or ".." in Path(pattern).parts
    ):
        return problem(
            "That isn't a pattern inside the repository.", "Try src/**/*.py."
        )
    if Path(pattern).is_absolute():
        return problem(
            "Give the pattern relative to the repository.", "Try src/**/*.py."
        )
    try:
        found = list(repo.glob(pattern))
    except (ValueError, NotImplementedError) as e:
        return problem(f"That pattern didn't read: {e}.", "Try src/**/*.py.")
    names = sorted(
        str(f.relative_to(repo)) for f in found
        if f.is_file() and f.relative_to(repo).parts[:1] != (".git",)
    )  # fmt: skip
    if not names:
        return "(no file matches)"
    more = f"\n[{len(names) - NAMES} more not shown]" if len(names) > NAMES else ""
    return "\n".join(names[:NAMES]) + more


def dedented(old: str, new: str, indent: str) -> str:
    """NEW as it goes at INDENT: a model that copied OLD's lines without
    their leading INDENT wrote NEW the same way, every line short of it
    (2026-12-23: a 7B's new body for a method landed at the class's depth,
    and the file no longer compiled). Its lines after the first gain INDENT
    then; a NEW whose later lines already hold it is left as it is."""
    later = [s for s in new.splitlines()[1:] if s.strip()]
    olds = [s for s in old.splitlines()[1:] if s.strip()]
    if not later or any(s.startswith(indent) for s in olds):
        return new
    if all(s.startswith(indent) for s in later):
        return new
    lines = new.split("\n")
    return "\n".join(lines[:1] + [indent + s if s.strip() else s for s in lines[1:]])


def edited(repo: Path, path: str, old: str, new: str) -> tuple[str | None, str]:
    """(the file's text after the edit, "") or (None, why it can't be made)."""
    p = inside(repo, path)
    if p is None:
        return None, problem(f"{path!r} is not a file of this repository.")
    if not p.is_file():
        return None, missing(repo, p, path, "Write makes a new file.")
    if not isinstance(old, str):
        return None, problem("old is not text.", "Copy the text to replace from Read.")
    if not old:
        # nothing to replace: a model sending an empty old means "add this"
        # (seen 2026-12-19, three times running); it goes at the end, shown
        # to the person as any edit is
        if not new.strip():
            return None, problem("That edit changes nothing: old and new are empty.",
                                 "If the task is done, say Done.")  # fmt: skip
        text = p.read_text(encoding="utf-8")
        sep = "" if not text or text.endswith("\n") else "\n"
        return text + sep + new + ("" if new.endswith("\n") else "\n"), ""
    if old == new:
        return None, problem("That edit changes nothing: old and new are the same.",
                             "If the task is done, say Done.")  # fmt: skip
    text = p.read_text(encoding="utf-8")
    count = text.count(old)
    if count == 0:
        return None, problem(f"old was not found in {path}.",
                             "Read the file again and copy the text exactly, spaces too.")  # fmt: skip
    if count > 1:
        return None, problem(f"old occurs {count} times in {path}; it must be once.",
                             "Take in more of the lines around it.")  # fmt: skip
    at = text.index(old)
    end = at + len(old)
    ends = end == len(text) or text[end] == "\n" or old.endswith("\n")
    # whole lines but the first's indent: a model that copies a line without
    # its leading spaces means the line, and its new first line goes there
    start = text.rfind("\n", 0, at) + 1
    indent = text[start:at]
    if ends and indent and not indent.strip() and not old[:1].isspace():
        lead = "" if new[:1].isspace() or not new else indent
        return text[:start] + lead + dedented(old, new, indent) + text[end:], ""
    whole = (at == 0 or text[at - 1] == "\n") and ends
    if not whole:
        return None, problem("old must be whole lines: it starts or ends inside a line.",
                             "Copy each line whole from Read, without its number.")  # fmt: skip
    return text.replace(old, new, 1), ""


def argv_of(command: str) -> tuple[list[str] | None, str]:
    """(the program and its arguments, "") or (None, why it won't run)."""
    try:
        argv = shlex.split(command or "", posix=True)
    except ValueError as e:
        return None, problem(f"The command didn't split: {e}.", "Check its quotes.")
    if not argv:
        return None, problem(
            "The command was empty.", "Give a program and its arguments."
        )
    flags = DISGUISED.get(Path(argv[0]).name)
    if flags and any(a in flags for a in argv[1:]):
        return None, problem(
            f"{argv[0]} {flags[0]} runs a shell, and there is none here.",
            "Run the program itself, or Write a script file and run that.",
        )
    return argv, ""


def run(
    repo: Path, argv: list[str], most: int = MOST, cap: dict | None = None
) -> tuple[int, str]:
    """(exit code, what it printed), in REPO; a timeout kills its whole group.
    CAP: Popen's arguments that hold its memory (runtime.capped)."""
    try:
        proc = subprocess.Popen(argv, cwd=repo, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                text=True, errors="replace", start_new_session=True, **(cap or {}))  # fmt: skip
    except OSError as e:
        return 127, problem(f"{argv[0]} didn't start: {e.strerror}.")
    try:
        out, _ = proc.communicate(timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        kill(proc)
        proc.communicate()
        return 124, problem(f"It ran past {TIMEOUT} seconds and was stopped.",
                            "Run something shorter.")  # fmt: skip
    return proc.returncode, clip(out.strip() or "(no output)", most)


def kill(proc: subprocess.Popen) -> None:
    if os.name != "posix":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       capture_output=True, check=False)  # fmt: skip
        proc.kill()
        return
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except OSError:
        proc.kill()
