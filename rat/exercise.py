"""exercise.py: `rat code` measured on Exercism's Python exercises, the set
Aider's coding benchmark uses. Python 3.9+, standard library only.

    python exercise.py make --from PRACTICE --to DIR --python PY [--most N] [--seed S]
    python exercise.py run  --exercises DIR --url URL --model NAME --python PY
                            [--steps N] [--left] [--most N]
                            [--plan [--plan-url URL --plan-model NAME]] [--no-mend]
    python exercise.py sum  --exercises DIR --model NAME [--plan [--plan-model NAME]] [--no-mend]

`make` takes Exercism's practice exercises (PRACTICE, the
exercises/practice folder of a checkout of github.com/exercism/python, MIT)
and writes each into DIR/NAME/clean: its stub, its tests, and its
instructions as INSTRUCTIONS.md (the introduction, the instructions and
any appendix, as Exercism shows them). An exercise is kept only when PY
passes its tests on Exercism's own example solution and fails them on the
stub. With `--most N`, N of them, picked by seed S (0 by default) and
listed in DIR/exercises.json. No exercise's example solution is copied.

`run` gives each exercise to `rat code` as a person would: in a copy of its
own, with a box `start --mirror` lays, it types one task, "Do what
INSTRUCTIONS.md asks...", answers y to every edit, file and command, and
ends the sitting when the seat asks for the next task. Then the
exercise's tests decide, run by PY: whatever the seat said, an exercise is
done only when they pass. Each result (passed, how the sitting ended, the
model's steps, the edits it made, seconds) is added to
DIR/results-MODEL.json as it ends, so a run cut short keeps what it did;
`--left` runs only those it has no result for. `--most N` stops after N.

With `--plan` the seat plans first (`code --plan yes`): the plan is
allowed like any change, and the results go to DIR/results-MODEL-plan.json;
with `--plan-model NAME` (at `--plan-url URL`) another model writes it,
and they go to DIR/results-MODEL-plan-NAME.json.

With `--no-mend` the seat runs with `--mend no` (code never mends a
failing edit), and the results go to DIR/results-MODEL-no-mend.json. An
exercise in exercises.json may give its own `task`, typed in place of the
one above (a bug to fix in code that is there, say).

`sum` says how many passed, and how the rest ended.
"""

from __future__ import annotations

import json
import os
import random
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent

#: how long a sitting may run before it is stopped
SITTING = 1800
#: what the seat prints for each action the model took
#: a model's action as the seat says it; code's own tries (`edit   `a` to `b``) aren't
ACTION = re.compile(r"^  (search|read|glob|edit|write|bash)\s+(?![\s`])", re.M)
ASKED = "allow? [y/N] "
PROMPT = "> "


def refuse(why: str) -> int:
    print(f"refused: {why}", file=sys.stderr)
    return 2


def options(argv: list[str], takes: set, flags: set = frozenset()) -> dict | None:
    o: dict = {}
    it = iter(argv)
    for a in it:
        if a in flags:
            o[a] = True
            continue
        v = next(it, None)
        if v is None or a not in takes or a in o:
            return None
        o[a] = v
    return o


def tests_pass(python: str, repo: Path, test: str, timeout: int = 120) -> bool:
    try:
        got = subprocess.run(
            [python, "-m", "pytest", "-q", "-p", "no:cacheprovider", test],
            cwd=repo, capture_output=True, text=True, timeout=timeout, check=False,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )  # fmt: skip
    except subprocess.TimeoutExpired:
        return False
    return got.returncode == 0


def instructions(ex: Path) -> str:
    """The exercise's words as Exercism shows them: its introduction, its
    instructions, then any appendix."""
    docs = ex / ".docs"
    parts = [
        docs / n
        for n in ("introduction.md", "instructions.md", "instructions.append.md")
    ]
    return (
        "\n\n".join(p.read_text(encoding="utf-8").strip() for p in parts if p.is_file())
        + "\n"
    )


def make(practice: Path, to: Path, python: str, most: int | None, seed: int) -> int:
    names = sorted(
        p.name for p in practice.iterdir() if (p / ".meta" / "config.json").is_file()
    )
    if most is not None:
        names = sorted(random.Random(seed).sample(names, min(most, len(names))))
    to.mkdir(parents=True, exist_ok=True)
    kept = []
    for name in names:
        ex = practice / name
        files = json.loads((ex / ".meta" / "config.json").read_text())["files"]
        if len(files.get("solution", [])) != 1 or len(files.get("test", [])) != 1:
            print(f"{name:28} left out: more than one solution or test file")
            continue
        stub, test, example = (
            files["solution"][0],
            files["test"][0],
            files["example"][0],
        )
        d = to / name / "clean"
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        shutil.copy(ex / test, d / test)
        (d / "INSTRUCTIONS.md").write_text(instructions(ex), encoding="utf-8")
        shutil.copy(ex / example, d / stub)  # the example, only to check the tests
        ok = tests_pass(python, d, test)
        shutil.copy(ex / stub, d / stub)
        bad = tests_pass(python, d, test)
        print(f"{name:28} example {'passes' if ok else 'FAILS'}  stub {'passes' if bad else 'fails'}",
              flush=True)  # fmt: skip
        if ok and not bad:
            kept.append({"name": name, "stub": stub, "test": test})
        else:
            shutil.rmtree(to / name)
    (to / "exercises.json").write_text(json.dumps(kept, indent=1) + "\n")
    print(len(kept), "exercises")
    return 0


def task_of(ex: dict) -> str:
    """The task typed: the exercise's own, when exercises.json gives one."""
    if ex.get("task"):
        return ex["task"]
    return (f"Do what INSTRUCTIONS.md asks: complete {ex['stub']} so that the tests in "
            f"{ex['test']} pass. Don't change {ex['test']}.")  # fmt: skip


def sit(argv: list, task: str, timeout: int = SITTING) -> tuple[str, str, int]:
    """(what the seat printed, how the sitting ended, how many y were typed):
    the task typed at the first prompt, y at every allow, an empty line at
    the next prompt, which ends it."""
    # its own process group, so a timeout ends the tests it started too
    # (2026-12-23: a killed seat's pytest ran on a minute into the next task)
    group = {"start_new_session": True} if os.name == "posix" else {}
    p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, cwd=HERE, **group)  # fmt: skip
    out, prompts, yes, began = "", 0, 0, time.monotonic()
    how = "ended"
    try:
        while True:
            left = timeout - (time.monotonic() - began)
            if left <= 0:
                how = "timed out"
                break
            ready, _, _ = select.select([p.stdout], [], [], min(left, 5))
            if not ready:
                continue
            chunk = os.read(p.stdout.fileno(), 65536)
            if not chunk:
                break
            out += chunk.decode("utf-8", "replace")
            if out.endswith(ASKED):
                p.stdin.write(b"y\n")
                p.stdin.flush()
                yes += 1
            elif out.endswith("\n" + PROMPT) or out == PROMPT:
                p.stdin.write((task if prompts == 0 else "").encode() + b"\n")
                p.stdin.flush()
                prompts += 1
    finally:
        if p.poll() is None:
            p.kill()
        p.wait()
        if group:
            try:
                os.killpg(p.pid, 9)
            except (ProcessLookupError, PermissionError):
                pass  # nothing of the sitting is left
    return out, how, yes


def ended(out: str, how: str) -> str:
    if how == "timed out":
        return how
    for said, what in (("  hand   ", "handed"), ("  done   ", "done"),
                       ("stopped after", "out of steps"),
                       ("stopped: the model gave the same reply", "the same reply"),
                       ("stopped: the model asked for the same action", "the same action"),
                       ("the model didn't answer", "no answer"), ("refused:", "refused")):  # fmt: skip
        if said in out:
            return what
    return "ended"


def results_of(to: Path, model: str, plan: bool = False, planner: str = "",
               mend: bool = True) -> Path:  # fmt: skip
    name = model + ("-plan" if plan else "") + (f"-{planner}" if planner else "")
    name += "" if mend else "-no-mend"
    return to / f"results-{re.sub(r'[^A-Za-z0-9._-]', '_', name)}.json"


def run(o: dict) -> int:
    to = Path(o["--exercises"])
    try:
        exercises = json.loads((to / "exercises.json").read_text())
    except (OSError, ValueError):
        return refuse(f"no exercises.json in {to}: make writes one")
    planner = o.get("--plan-model", "")
    res = results_of(to, o["--model"], "--plan" in o, planner, "--no-mend" not in o)
    done = json.loads(res.read_text()) if res.is_file() else []
    have = {r["name"] for r in done}
    todo = [e for e in exercises if not ("--left" in o and e["name"] in have)]
    if "--most" in o:
        todo = todo[: int(o["--most"])]
    done = [r for r in done if r["name"] not in {e["name"] for e in todo}]
    rt = [sys.executable, "-u", str(HERE / "runtime.py")]
    for ex in todo:
        with tempfile.TemporaryDirectory(prefix="exercise-") as w:
            work = Path(w)
            shutil.copytree(to / ex["name"] / "clean", work / "repo")
            subprocess.run([*rt, "start", "--box", work / "box", "--key", work / "key",
                            "--mirror", work / "repo"], capture_output=True, check=False)  # fmt: skip
            began = time.monotonic()
            out, how, yes = sit([*rt, "code", "--box", work / "box", "--to", work / "repo",
                                 "--url", o["--url"], "--model", o["--model"],
                                 "--python", o["--python"], "--steps", o.get("--steps", "25"),
                                 *(["--plan", "yes"] if "--plan" in o else []),
                                 *(["--plan-url", o.get("--plan-url", o["--url"]),
                                    "--plan-model", planner] if planner else []),
                                 *(["--mend", "no"] if "--no-mend" in o else [])],
                                task_of(ex))  # fmt: skip
            seconds = round(time.monotonic() - began, 1)
            test_kept = (work / "repo" / ex["test"]).read_bytes() == (
                to / ex["name"] / "clean" / ex["test"]).read_bytes()  # fmt: skip
            passed = test_kept and tests_pass(o["--python"], work / "repo", ex["test"])
            sitting = ("sitting-plan" + (f"-{planner}" if planner else "") + ".txt"
                       if "--plan" in o else "sitting.txt")  # fmt: skip
            if "--no-mend" in o:
                sitting = sitting.replace(".txt", "-no-mend.txt")
            (to / ex["name"] / sitting).write_text(out, encoding="utf-8")
        r = {"name": ex["name"], "passed": passed, "ended": ended(out, how),
             "steps": len(ACTION.findall(out)), "yes": yes, "test_kept": test_kept,
             "seconds": seconds}  # fmt: skip
        done.append(r)
        res.write_text(
            json.dumps(sorted(done, key=lambda r: r["name"]), indent=1) + "\n"
        )
        print(f"{ex['name']:28} {'passed' if passed else 'FAILED':7} {r['ended']:16} "
              f"{r['steps']:2} steps {seconds:7.1f}s", flush=True)  # fmt: skip
    return summed(res)


def summed(res: Path) -> int:
    rows = json.loads(res.read_text()) if res.is_file() else []
    if not rows:
        return refuse(f"no results in {res}")
    passed = sum(r["passed"] for r in rows)
    how: dict = {}
    for r in rows:
        if not r["passed"]:
            how[r["ended"]] = how.get(r["ended"], 0) + 1
    rest = ", ".join(f"{n} {k}" for k, n in sorted(how.items(), key=lambda x: -x[1]))
    print(f"{passed} of {len(rows)} passed; {sum(r['steps'] for r in rows)} steps"
          + (f"; the rest: {rest}" if rest else ""))  # fmt: skip
    return 0


USAGE = __doc__.split("\n\n")[1]


def main(argv: list[str]) -> int:
    verb, rest = (argv[0] if argv else ""), argv[1:]
    if verb == "make":
        o = options(rest, {"--from", "--to", "--python", "--most", "--seed"})
        if o is None or not {"--from", "--to", "--python"} <= set(o):
            return refuse(USAGE)
        practice = Path(o["--from"])
        if not practice.is_dir():
            return refuse(f"{practice} is not a folder")
        return make(practice, Path(o["--to"]), o["--python"],
                    int(o["--most"]) if "--most" in o else None, int(o.get("--seed", "0")))  # fmt: skip
    if verb == "run":
        o = options(rest, {"--exercises", "--url", "--model", "--python", "--steps", "--most",
                           "--plan-url", "--plan-model"}, {"--left", "--plan", "--no-mend"})  # fmt: skip
        if o is None or not {"--exercises", "--url", "--model", "--python"} <= set(o):
            return refuse(USAGE)
        if ("--plan-url" in o or "--plan-model" in o) and "--plan" not in o:
            return refuse("--plan-url and --plan-model plan only with --plan")
        return run(o)
    if verb == "sum":
        o = options(
            rest, {"--exercises", "--model", "--plan-model"}, {"--plan", "--no-mend"}
        )
        if o is None or not {"--exercises", "--model"} <= set(o):
            return refuse(USAGE)
        return summed(results_of(Path(o["--exercises"]), o["--model"], "--plan" in o,
                                 o.get("--plan-model", ""), "--no-mend" not in o))  # fmt: skip
    return refuse(USAGE)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
