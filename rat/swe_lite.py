"""swe_lite.py: `rat code` on SWE-bench Lite's sympy tasks, the model alone
against the full seat, on the same model. Python 3.9+, standard library only.

    python swe_lite.py pick  --rows ROWS --to DIR
    python swe_lite.py check --to DIR --repo SYMPY --python PY [--most N]
    python swe_lite.py run   --to DIR --repo SYMPY --python PY --url URL --model NAME
                             --arm alone|full [--left]
    python swe_lite.py sum   --to DIR --model NAME

The owner's choices (2026-12-21): both arms get the issue and SWE-bench's own
failing tests (the task's test_patch applied), so this is not SWE-bench as
its leaderboard runs it, where no test is shown; 20 tasks from a repository
whose environment builds here. With no Docker and 5 GB of disk, that is
sympy: pure Python, run by pytest on Python 3.9.

`pick` writes DIR/tasks.jsonl: every sympy row of Lite (ROWS, SWE-bench
Lite as JSON rows), in the order seed 0 shuffles them. That order, the
rule, the arms and the pass rule are frozen (FROZEN.json) before `check`
runs and before any model is asked.

`check` walks that order and keeps a task only when, with its test_patch
applied at its base commit, every FAIL_TO_PASS test fails and SWE-bench's
own fix (its gold patch) makes every FAIL_TO_PASS and PASS_TO_PASS test
pass, as PY's pytest runs them. It stops at 20 kept (DIR/kept.json). No
model is asked; the gold patch is never in a sitting's repository.

`run` gives each kept task to `rat code` as exercise.py does: a copy of the
repository at its base commit with the test_patch applied and the issue as
ISSUE.md, a box `start --mirror` lays, the task typed once, y to every
allow. `--arm alone` runs the seat with `--mend no --hand no` (code never
mends a failing edit and never hands the tests to fix); `--arm full` runs
it as it is. Then the task's tests decide: resolved only when every
FAIL_TO_PASS and PASS_TO_PASS test passes and no test file was changed.
Each result goes to DIR/results-MODEL-ARM.json as it ends.

`sum` sets the two arms side by side, task by task.
"""

from __future__ import annotations

import json
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import exercise  # noqa: E402  (its sitting: the task typed, y to each allow)

REPO = "sympy/sympy"
SEED = 0
KEEP = 20
#: how long a sitting may run, and the task's tests
SITTING = 2400
TESTS = 900
STEPS = "25"
ISSUE = "ISSUE.md"
#: the most characters of an issue put in the task
ISSUE_MOST = 2000
#: a pytest -rA summary line: PASSED path::name, FAILED path::name - why
SAID = re.compile(r"^(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS) (\S+)", re.M)


def refuse(why: str) -> int:
    print(f"refused: {why}", file=sys.stderr)
    return 2


def rows_of(path: Path) -> list[dict]:
    out = []
    for f in sorted(path.glob("swe-bench-lite-*.json")) if path.is_dir() else [path]:
        d = json.loads(f.read_text(encoding="utf-8"))
        for r in d["rows"] if isinstance(d, dict) else d:
            out.append(r.get("row", r))
    return out


def tests_of(row: dict) -> list[str]:
    """The test files the task's test_patch touches: the ones SWE-bench runs."""
    return sorted(set(re.findall(r"^\+\+\+ b/(\S+)", row["test_patch"], re.M)))


def names(row: dict, key: str) -> list[str]:
    v = row[key]
    return json.loads(v) if isinstance(v, str) else list(v)


def task_text(row: dict) -> str:
    files = ", ".join(tests_of(row))
    # the issue's words in the task itself: told to "fix the issue ISSUE.md
    # describes", the 7B edited ISSUE.md first in most sittings (2026-12-21)
    issue = " ".join(row["problem_statement"].split())[:ISSUE_MOST]
    return (f"Change the code so the tests in {files} pass; some of them fail now. "
            f"Don't change {files} or {ISSUE}. The issue they test: {issue}")  # fmt: skip


def git(repo: Path, *args, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                          text=True, check=False, **kw)  # fmt: skip


def lay(src: Path, row: dict, at: Path, gold: bool = False) -> bool:
    """AT as the task's repository: SRC's tree at the base commit, the
    test_patch applied, the issue as ISSUE.md; with GOLD, the gold patch too."""
    if at.exists():
        shutil.rmtree(at)
    got = git(src, "worktree", "add", "--detach", "-f", str(at), row["base_commit"])
    if got.returncode != 0:
        print(got.stderr, file=sys.stderr)
        return False
    for patch in [row["test_patch"]] + ([row["patch"]] if gold else []):
        got = subprocess.run(["git", "apply", "-"], input=patch, cwd=at, text=True,
                             capture_output=True, check=False)  # fmt: skip
        if got.returncode != 0:
            print(got.stderr, file=sys.stderr)
            return False
    (at / ISSUE).write_text(row["problem_statement"], encoding="utf-8")
    shutil.rmtree(at / ".git", ignore_errors=True)  # a plain folder: no history to read
    (at / ".git").unlink(missing_ok=True)
    return True


def unlay(src: Path, at: Path) -> None:
    shutil.rmtree(at, ignore_errors=True)
    git(src, "worktree", "prune")


def statuses(python: str, repo: Path, files: list[str]) -> dict[str, str]:
    """Each test's status as pytest -rA ends: by its name alone (sympy's
    FAIL_TO_PASS names a test function) and by its path::name."""
    try:
        got = subprocess.run([python, "-m", "pytest", "-rA", "-q", "-p", "no:cacheprovider",
                              "-o", "addopts=", *files], cwd=repo, capture_output=True,
                             text=True, timeout=TESTS, check=False)  # fmt: skip
    except subprocess.TimeoutExpired:
        return {}
    out: dict[str, str] = {}
    for status, node in SAID.findall(got.stdout):
        out[node] = status
        out.setdefault(node.split("::")[-1].split("[")[0], status)
    return out


def holds(row: dict, st: dict[str, str]) -> tuple[bool, list[str]]:
    """(resolved, the tests that didn't pass): every FAIL_TO_PASS and
    PASS_TO_PASS test passed."""
    short = [t for t in names(row, "FAIL_TO_PASS") + names(row, "PASS_TO_PASS")
             if st.get(t) != "PASSED"]  # fmt: skip
    return not short, short


def pick(o: dict) -> int:
    rows = [r for r in rows_of(Path(o["--rows"])) if r["repo"] == REPO]
    rows.sort(key=lambda r: r["instance_id"])
    random.Random(SEED).shuffle(rows)
    to = Path(o["--to"])
    to.mkdir(parents=True, exist_ok=True)
    keep = ("instance_id", "repo", "base_commit", "version", "problem_statement",
            "test_patch", "patch", "FAIL_TO_PASS", "PASS_TO_PASS")  # fmt: skip
    with (to / "tasks.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({k: r[k] for k in keep}) + "\n")
    print(f"{len(rows)} {REPO} tasks, in seed {SEED}'s order, in {to / 'tasks.jsonl'}")
    return 0


def tasks(to: Path) -> list[dict]:
    return [json.loads(line) for line in (to / "tasks.jsonl").read_text().splitlines()]


def check(o: dict) -> int:
    to, src, py = Path(o["--to"]), Path(o["--repo"]), o["--python"]
    seen = json.loads((to / "checked.json").read_text()) if (to / "checked.json").is_file() else {}  # fmt: skip
    most = int(o.get("--most", KEEP))
    for row in tasks(to):
        kept = [i for i, v in seen.items() if v["kept"]]
        if len(kept) >= most:
            break
        i = row["instance_id"]
        if i in seen:
            continue
        files, why = tests_of(row), ""
        with tempfile.TemporaryDirectory(prefix="swe-") as w:
            at = Path(w) / "repo"
            if not lay(src, row, at):
                why = "its patches don't apply"
            else:
                before = statuses(py, at, files)  # the base, test_patch applied
                failing = [
                    t for t in names(row, "FAIL_TO_PASS") if before.get(t) == "PASSED"
                ]
                if failing:
                    why = f"{len(failing)} FAIL_TO_PASS pass before the fix"
                unlay(src, at)
                if not why and lay(src, row, at, gold=True):
                    ok, short = holds(row, statuses(py, at, files))
                    if not ok:
                        why = f"the gold fix leaves {len(short)} failing here: {', '.join(short[:3])}"
                unlay(src, at)
        seen[i] = {"kept": not why, "why": why}
        (to / "checked.json").write_text(json.dumps(seen, indent=1) + "\n")
        print(f"{i:28} {'kept' if not why else 'left out: ' + why}", flush=True)
    kept = [i for i, v in seen.items() if v["kept"]][:most]
    (to / "kept.json").write_text(json.dumps(kept, indent=1) + "\n")
    print(f"{len(kept)} kept of {len(seen)} checked")
    return 0


def results_of(to: Path, model: str, arm: str) -> Path:
    return to / f"results-{re.sub(r'[^A-Za-z0-9._-]', '_', model)}-{arm}.json"


def run(o: dict) -> int:
    to, src, py, arm = Path(o["--to"]), Path(o["--repo"]), o["--python"], o["--arm"]
    if arm not in ("alone", "full"):
        return refuse("--arm is alone or full")
    kept = json.loads((to / "kept.json").read_text())
    rows = {r["instance_id"]: r for r in tasks(to)}
    res = results_of(to, o["--model"], arm)
    done = json.loads(res.read_text()) if res.is_file() else []
    have = {r["name"] for r in done}
    rt = [sys.executable, "-u", str(HERE / "runtime.py")]
    for i in kept:
        if "--left" in o and i in have:
            continue
        row, files = rows[i], tests_of(rows[i])
        with tempfile.TemporaryDirectory(prefix="swe-") as w:
            work = Path(w)
            if not lay(src, row, work / "repo"):
                return refuse(f"{i} didn't lay")
            before = {f: (work / "repo" / f).read_bytes() for f in files}
            subprocess.run([*rt, "start", "--box", work / "box", "--key", work / "key",
                            "--mirror", work / "repo"], capture_output=True, check=False)  # fmt: skip
            began = time.monotonic()
            out, how, yes = exercise.sit(
                [*rt, "code", "--box", work / "box", "--to", work / "repo", "--url", o["--url"],
                 "--model", o["--model"], "--python", py, "--steps", STEPS,
                 *(["--mend", "no", "--hand", "no"] if arm == "alone" else [])],
                task_text(row), timeout=SITTING)  # fmt: skip
            seconds = round(time.monotonic() - began, 1)
            kept_tests = all(
                (work / "repo" / f).read_bytes() == b for f, b in before.items()
            )
            ok, short = holds(row, statuses(py, work / "repo", files))
            resolved = kept_tests and ok
            (to / "sittings").mkdir(exist_ok=True)
            (to / "sittings" / f"{i}-{arm}.txt").write_text(out, encoding="utf-8")
            unlay(src, work / "repo")
        r = {"name": i, "resolved": resolved, "ended": exercise.ended(out, how),
             "steps": len(exercise.ACTION.findall(out)), "yes": yes, "tests_kept": kept_tests,
             "short": short[:10], "handed": "  hand   " in out, "seconds": seconds}  # fmt: skip
        done = [d for d in done if d["name"] != i] + [r]
        res.write_text(
            json.dumps(sorted(done, key=lambda d: d["name"]), indent=1) + "\n"
        )
        print(f"{i:28} {arm:5} {'resolved' if resolved else 'not':8} {r['ended']:14} "
              f"{r['steps']:2} steps {seconds:7.1f}s", flush=True)  # fmt: skip
    return 0


def summed(o: dict) -> int:
    to, model = Path(o["--to"]), o["--model"]
    got = {}
    for arm in ("alone", "full"):
        p = results_of(to, model, arm)
        got[arm] = (
            {r["name"]: r for r in json.loads(p.read_text())} if p.is_file() else {}
        )
    both = sorted(set(got["alone"]) & set(got["full"]))
    a = sum(got["alone"][i]["resolved"] for i in both)
    f = sum(got["full"][i]["resolved"] for i in both)
    only_f = [
        i
        for i in both
        if got["full"][i]["resolved"] and not got["alone"][i]["resolved"]
    ]
    only_a = [
        i
        for i in both
        if got["alone"][i]["resolved"] and not got["full"][i]["resolved"]
    ]
    for i in both:
        x, y = got["alone"][i], got["full"][i]
        print(f"{i:28} alone {'resolved' if x['resolved'] else x['ended']:14} "
              f"full {'resolved' if y['resolved'] else y['ended']:14}"
              f"{' handed' if y.get('handed') else ''}")  # fmt: skip
    print(
        f"{len(both)} tasks run both ways: alone resolved {a}, full {f}; "
        f"full only {len(only_f)}, alone only {len(only_a)}"
    )
    return 0


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in ("pick", "check", "run", "sum"):
        return refuse(__doc__.split("\n\n")[1])
    o, it = {}, iter(argv[1:])
    for a in it:
        o[a] = True if a == "--left" else next(it, "")
    need = {"pick": {"--rows", "--to"}, "check": {"--to", "--repo", "--python"},
            "run": {"--to", "--repo", "--python", "--url", "--model", "--arm"},
            "sum": {"--to", "--model"}}[argv[0]]  # fmt: skip
    if not need <= set(o):
        return refuse(f"{argv[0]} needs {', '.join(sorted(need))}")
    return {"pick": pick, "check": check, "run": run, "sum": summed}[argv[0]](o)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
