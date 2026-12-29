"""How `rat code` looks at a terminal: a coding CLI's view of the seat's own
lines. The seat says what happens in plain lines ("  read   src/x.py",
"  checks ...", "  result ..."), which tests and logs read; at a terminal
`Cli` draws each as a step: the model's words as `⏺` text, each action as
`⏺ Tool(target)` with what came of it under `⎿`, rat's own work (looking
first, the checks, the mend, the undo) as steps of its own, diffs with line
numbers, and each question in a box with numbered choices. It decides
nothing: every line it draws is one the seat said."""

from __future__ import annotations

import os
import re
import shutil
import sys


def terminal_keys():
    """The keys pressed at the terminal, one at a time, as names (up, down,
    enter, esc, ctrl-c) or the character: the terminal raw while each is read,
    put back as it was after."""
    import select
    import termios
    import tty

    fd = sys.stdin.fileno()
    was = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        while True:
            c = os.read(fd, 1)
            if c == b"\x1b":
                seq = b""
                while select.select([fd], [], [], 0.05)[0] and len(seq) < 2:
                    seq += os.read(fd, 1)
                yield {b"[A": "up", b"[B": "down", b"OA": "up", b"OB": "down"}.get(seq, "esc" if not seq else "")  # fmt: skip
            elif c in (b"\r", b"\n"):
                yield "enter"
            elif c == b"\x03":
                yield "ctrl-c"
            else:
                yield c.decode("utf-8", "replace")
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, was)


#: the seat's step lines, by their label, as the tool they draw
TOOL = {"read": "Read", "edit": "Update", "write": "Write", "glob": "Glob",
        "search": "Search", "bash": "Bash", "ask": "Ask"}  # fmt: skip
#: fix's lines, each a try or a stage: drawn small, under the step they're in
TRY = ("task", "shape", "swap", "book", "code", "trail", "sweep", "again", "run",
       "climb", "kept", "now", "loose", "least", "trim", "suspects", "down",
       "limit", "no", "every", "the", "what", "blocked", "not", "edit")  # fmt: skip
HUNK = re.compile(r"@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")


class Cli:
    """SAY(line) draws the seat's lines; ASK(show, answer) puts a question
    in a box and reads 1, 2 or 3 (y and n too): 3, where offered, is no with
    a word for the model, kept as `note`."""

    def __init__(self, out=print, color: bool | None = None):
        self.out = out
        self.color = color if color is not None else not os.environ.get("NO_COLOR")
        self.note = ""
        self.mending = False  # inside a mend or a fix: tries drawn small
        self.answering = False  # inside a reply in words: its lines as they are

    # ── paint ────────────────────────────────────────────────────────────

    def paint(self, code: str, text: str) -> str:
        return f"\x1b[{code}m{text}\x1b[0m" if self.color and text else text

    def dim(self, t: str) -> str:
        return self.paint("2", t)

    def step(self, name: str, target: str = "") -> None:
        dot = self.paint("32", "⏺")
        self.out(f"\n{dot} {self.paint('1', name)}" + (f"({target})" if target else ""))

    def under(self, text: str, code: str = "") -> None:
        self.out(f"  ⎿  {self.paint(code, text) if code else text}")

    # ── a line the seat said ─────────────────────────────────────────────

    def __call__(self, text: str = "") -> None:
        for line in str(text).split("\n"):
            self.line(line)

    def line(self, s: str) -> None:
        if not s.strip():
            return
        if not s.startswith("  "):  # the sitting's own lines: who, where
            if s.startswith("rat fix in "):
                self.mending = True
                self.step("Fix", s[len("rat fix in ") :])
            else:
                self.out(self.dim(s) if s.startswith("A task a line") else s)
            return
        label, rest = s[2:9].strip(), s[9:].strip()
        if self.answering and s.startswith(" " * 9):  # the answer's next line
            self.out(f"  {s[9:]}")
            return
        self.answering = label == "answer"
        if label == "answer":  # a reply in words: as text, as a person reads it
            self.mending = False
            self.out(f"\n{self.paint('37', '⏺')} {rest}")
        elif label in ("served", "record"):
            self.under(rest)
        elif label == "struck":
            self.mending = False
            self.step("Struck", "")
            self.under(rest, "31")
        elif s.strip().startswith("/"):  # /help's list, as it is
            self.out(s)
        elif label in ("model", "card") and not self.mending:  # /model's list
            here = rest.endswith("← now")
            mark = self.paint("32", "❯") if here else " "
            self.out(f"  {mark} {self.paint('1', rest) if here else rest}")
        elif s.startswith("  hooks  "):
            self.out(self.dim("  ⎿  " + rest))
        elif label == "thinks":  # the model's next step: a mend before it is over
            self.mending = False
            self.out(f"\n{self.paint('37', '⏺')} {rest[:1].upper()}{rest[1:]}")
        elif label == "look":
            self.step("Look", "the task's words")
            self.under(rest)
        elif label == "mirror":
            self.out(self.dim("  ⎿  " + rest))
        elif label in TOOL and not self.mending:
            self.step(TOOL[label], rest)
        elif label == "checks":
            path, _, what = rest.partition(" compiles; ")
            self.step("Checks", path)
            ok = what.endswith("passed.") and "failed" not in what
            m = re.match(
                r"\d+ test files? reach(?:es)? it \(([^)]*)\)[,:]?\s*(.*)", what
            )
            if m:  # "1 test file reaches it (t.py): 3 passed." as "3 passed · t.py"
                tail = m.group(2).rstrip(".:").replace("and failed", "failed")
                what = f"{tail or 'ran'} · {m.group(1)}"
            self.under(what or rest, "32" if ok else "31")
        elif label == "why":
            self.under(rest, "31")
        elif label == "mend":
            self.mending = True
            self.step("Mend", rest.split(" on ", 1)[-1])
        elif label == "undone":
            self.step("Undo", rest.split(" is as it was")[0])
            self.under("as it was; its tests pass", "32")
        elif label == "done":
            self.mending = False
            self.out(f"\n{self.paint('37', '⏺')} {rest}")
        elif label == "result":
            self.mending = False
            self.under(self.paint("1", rest))
        elif label in ("stopped", "stopped:"):
            self.mending = False
            self.step("Stopped", "")
            self.under(rest.lstrip(": "), "33")
        elif label == "tests" and not rest.startswith(("all pass", "none", "not run")) and "still fail" not in rest:  # fmt: skip
            self.under(s.strip())  # the look's: the tests before any change
        elif label == "tests":  # the task's last word
            self.mending = False
            self.under("tests " + rest, "32" if rest.startswith("all") else "33")
        elif label in ("left", "hand"):
            self.under(rest, "33")
        elif label in ("not", "blocked"):
            self.under(rest, "31")
        elif label == "next":
            self.out(self.dim("  ⎿  " + rest))
        elif self.mending and label and label.split()[0] in TRY:
            self.out(self.dim("     · " + s.strip()))
        else:
            self.under(s.strip())

    # ── a question ───────────────────────────────────────────────────────

    def ask(self, show: str, answer) -> bool:
        """SHOW as the seat would print it before `allow?`; True on yes."""
        lines = show.split("\n")
        note_of_test = lines and lines[0].strip() == "(this changes a test)"
        if note_of_test:
            lines = lines[1:]
        body = "\n".join(lines)
        if body.startswith("  undo   "):
            title = body.split("\n", 1)[0][9:].strip()
            title = title[0].upper() + title[1:]
            rest, tell = body.split("\n", 1)[1] if "\n" in body else "", False
        elif body.lstrip().startswith("$ "):
            title, rest, tell = "Run this command?", body, True
        elif body.lstrip().startswith("plan"):
            title, rest, tell = "Work to this plan?", body, True
        else:
            m = re.search(r"--- a/(\S+)", body)
            title = f"Make this edit to {m.group(1)}?" if m else "Allow this?"
            rest, tell = body, True
        if note_of_test:
            self.under(self.paint("33", "This changes a test"))
        self.draw(rest)
        choices = ["Yes", "No"] + (
            ["No, and tell the model what to do instead"] if tell else []
        )
        self.box(title, choices)
        self.note = ""
        try:
            got = answer("  ❯ ").strip().lower()
        except EOFError:
            return False
        if got in ("1", "y", "yes"):
            return True
        if tell and got == "3":
            try:
                self.note = " ".join(answer("  tell the model: ").split())
            except EOFError:
                self.note = ""
        return False

    def welcome(self, rows: list[tuple[str, str]]) -> None:
        """The sitting's first screen: where it is, what it runs, what it has,
        each row the seat read, then how to use it and how to leave."""
        w = min(100, max(50, shutil.get_terminal_size((80, 24)).columns - 2))
        inner = w - 4
        lines = [self.paint("1", "✻ rat code"), ""]
        for label, text in rows:
            first, rest = True, text
            while rest:  # a long row wraps under its own text, not its label
                room = inner - 9
                cut = (
                    rest
                    if len(rest) <= room
                    else rest[: rest.rfind(" ", 0, room) or room]
                )
                head = self.dim(f"{label:<7}") if first else " " * 7
                lines.append(f"  {head}{cut}")
                rest, first = rest[len(cut) :].lstrip(), False
        self.out(" " + self.paint("36", "╭" + "─" * (w - 2) + "╮"))
        for r in lines:
            plain = re.sub(r"\x1b\[[0-9;]*m", "", r)
            pad = " " * max(0, inner - len(plain))
            self.out(
                " " + self.paint("36", "│") + f" {r}{pad} " + self.paint("36", "│")
            )
        self.out(" " + self.paint("36", "╰" + "─" * (w - 2) + "╯"))
        self.out(
            "\n  Ask a question or give a task, then Enter. Each change waits on your yes."
        )
        self.out(
            self.dim(
                "  /model to switch models · /status · /help · Ctrl-C or an empty line leaves\n"
            )
        )

    def pick(self, title: str, rows: list[str], at: int = 0, keys=None, write=None):
        """ROWS to choose from with ↑ ↓ (or k j) and Enter: the index chosen,
        or None on Esc, q or Ctrl-C. KEYS, when given, are the keys pressed
        (for a test); else they are read from the terminal, one at a time."""
        write = write or (lambda t: (sys.stdout.write(t), sys.stdout.flush()))
        keys = iter(keys) if keys is not None else terminal_keys()
        try:
            return self.choose(title, rows, at, keys, write)
        finally:
            getattr(keys, "close", lambda: None)()  # the terminal as it was

    def choose(self, title, rows, at, keys, write):
        tall = max(1, min(len(rows), shutil.get_terminal_size((80, 24)).lines - 6))
        drawn = 0
        while True:
            top = min(max(0, at - tall // 2), max(0, len(rows) - tall))
            lines = [self.paint("1", title)]
            for i in range(top, top + tall):
                mark = self.paint("32", "❯") if i == at else " "
                lines.append(
                    f"  {mark} {self.paint('1', rows[i]) if i == at else rows[i]}"
                )
            more = f" · {at + 1} of {len(rows)}" if len(rows) > tall else ""
            lines.append(
                self.dim(f"  ↑↓ to move · Enter to choose · Esc to leave{more}")
            )
            back = f"\x1b[{drawn}F" if drawn else ""  # to the list's first line
            write(back + "".join(f"\x1b[2K{x}\r\n" for x in lines))  # raw: \r too
            drawn = len(lines)
            key = next(keys, "esc")
            if key in ("up", "k"):
                at = (at - 1) % len(rows)
            elif key in ("down", "j"):
                at = (at + 1) % len(rows)
            elif key == "enter":
                return at
            elif key in ("esc", "q", "ctrl-c"):
                return None

    def box(self, title: str, choices: list[str]) -> None:
        w = min(76, max(40, shutil.get_terminal_size((80, 24)).columns - 4))
        rows = [title, *(f"{i}. {c}" for i, c in enumerate(choices, 1))]
        rows.append(self.dim("Enter alone is No"))
        edge = self.paint("36", "╭" + "─" * (w - 2) + "╮")
        self.out("\n " + edge)
        for r in rows:
            plain = re.sub(r"\x1b\[[0-9;]*m", "", r)
            pad = " " * max(0, w - 4 - len(plain))
            self.out(
                " " + self.paint("36", "│") + f" {r}{pad} " + self.paint("36", "│")
            )
        self.out(" " + self.paint("36", "╰" + "─" * (w - 2) + "╯"))

    def draw(self, body: str) -> None:
        """A diff with line numbers, added green and taken out red; a command
        or a plan as it is."""
        old = new = 0
        for raw in body.split("\n"):
            s = raw[2:] if raw.startswith("  ") else raw
            if s.startswith(("--- ", "+++ ")):
                continue
            m = HUNK.match(s)
            if m:
                old, new = int(m.group(1)), int(m.group(2))
                continue
            if not old and not new:
                self.out("      " + s)
                continue
            if s.startswith("+"):
                self.out(self.paint("32", f"  {new:>5} + {s[1:]}"))
                new += 1
            elif s.startswith("-"):
                self.out(self.paint("31", f"  {old:>5} - {s[1:]}"))
                old += 1
            else:
                self.out(f"  {new:>5}   {s[1:]}")
                old, new = old + 1, new + 1
