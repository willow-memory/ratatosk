"""Willow's kernel, carried inside ratatosk (ratatosk/willow/).

The copy is held three ways: it hashes to its pin; it runs alone, with
nothing of Willow beside it (the kernel's own self-test, from a folder
holding only it); and it is Willow's kernel at the pinned commit, byte for
byte. That last needs Willow's git: ``WILLOW`` names it (CI checks Willow
out at the pinned commit and sets it). Locally, with no Willow beside, that
test skips and says so; in CI (``CI`` is set) it fails instead.

tools/willow_pin.py is the one way to move the copy, and is tested here
against a Willow git made in a temporary folder.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from ratatosk import willow
from tools import willow_pin

ROOT = Path(__file__).resolve().parent.parent


def _pin_problems(pin: dict, kernel: bytes) -> list[str]:
    """Every way a pin and the kernel's bytes fail to agree, or the pin fails
    to say what it must: a full commit, Willow's address, kernel.py alone."""
    found = []
    if not re.fullmatch(r"[0-9a-f]{40}", str(pin.get("commit"))):
        found.append(f"commit is not a full commit: {pin.get('commit')!r}")
    if pin.get("willow") != "https://github.com/willow-memory/Willow":
        found.append(f"willow is not Willow's address: {pin.get('willow')!r}")
    files = pin.get("files") or {}
    if list(files) != ["kernel.py"]:
        found.append(f"files pins more or less than kernel.py: {list(files)}")
    if hashlib.sha256(kernel).hexdigest() != files.get("kernel.py"):
        found.append("kernel.py does not hash to its pin")
    return found


def test_the_copy_hashes_to_its_pin():
    pin = json.loads(willow.PIN.read_text(encoding="utf-8"))
    assert _pin_problems(pin, willow.KERNEL.read_bytes()) == []
    assert willow_pin.problems() == []


def test_pin_problems_catches_a_planted_bad_pin():
    kernel = b"print('k')\n"
    good = {
        "commit": "a" * 40,
        "willow": "https://github.com/willow-memory/Willow",
        "files": {"kernel.py": hashlib.sha256(kernel).hexdigest()},
    }
    assert _pin_problems(good, kernel) == []
    assert _pin_problems(good, b"print('edited')\n") == [
        "kernel.py does not hash to its pin"
    ]
    short = {**good, "commit": "abc123"}
    assert any("full commit" in p for p in _pin_problems(short, kernel))
    more = {**good, "files": {**good["files"], "share.py": "0" * 64}}
    assert any("more or less" in p for p in _pin_problems(more, kernel))
    elsewhere = {**good, "willow": "https://example.invalid/Willow"}
    assert any("address" in p for p in _pin_problems(elsewhere, kernel))


def test_the_copy_runs_alone(tmp_path):
    """The kernel's own self-test, from a folder that holds only the kernel:
    it needs nothing of Willow but itself."""
    alone = tmp_path / "alone"
    alone.mkdir()
    shutil.copyfile(willow.KERNEL, alone / "kernel.py")
    run = subprocess.run(
        [sys.executable, "kernel.py", "test"],
        cwd=alone,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert run.returncode == 0, run.stdout + run.stderr
    assert "held" in run.stdout


def test_the_copy_is_willows_at_the_pinned_commit():
    where = os.environ.get("WILLOW")
    if not where or not (Path(where) / ".git").exists():
        if os.environ.get("CI"):
            pytest.fail(f"CI has no Willow git beside (WILLOW={where!r})")
        pytest.skip("no Willow git beside (set WILLOW to a Willow checkout)")
    assert willow_pin.problems(Path(where)) == []


_IMPORTS_KERNEL = re.compile(
    r"^\s*(from\s+\S*willow\s+import\s+kernel\b|import\s+\S*kernel\b)",
    re.MULTILINE,
)


def _kernel_importers(package: Path, kernel: Path) -> list[str]:
    """Every module under PACKAGE, but the kernel itself, that imports it."""
    return sorted(
        str(f.relative_to(package))
        for f in package.rglob("*.py")
        if f != kernel and _IMPORTS_KERNEL.search(f.read_text(encoding="utf-8"))
    )


def test_nothing_in_ratatosk_imports_the_kernel():
    """It is Willow's program, run by its command line: an import would make
    ratatosk lean on the kernel's insides, which Willow may change."""
    assert _kernel_importers(ROOT / "ratatosk", willow.KERNEL) == []


def test_kernel_importers_catches_a_planted_import(tmp_path):
    pkg = tmp_path / "ratatosk"
    (pkg / "willow").mkdir(parents=True)
    kernel = pkg / "willow" / "kernel.py"
    kernel.write_text("import kernel_helpers\n", encoding="utf-8")
    (pkg / "runs_it.py").write_text("KERNEL = 'kernel.py'\n", encoding="utf-8")
    (pkg / "leans.py").write_text(
        "from ratatosk.willow import kernel\n", encoding="utf-8"
    )
    (pkg / "bare.py").write_text("    import kernel\n", encoding="utf-8")
    assert _kernel_importers(pkg, kernel) == ["bare.py", "leans.py"]


# ── tools/willow_pin.py, against a Willow git of its own ─────────────────────


def _git(cwd, *args):
    return subprocess.run(
        ["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True
    ).stdout.strip()


@pytest.fixture
def made(tmp_path):
    """A Willow git with two commits of kernel.py, and an empty copy and pin."""
    if shutil.which("git") is None:
        pytest.skip("git is not on PATH")
    w = tmp_path / "Willow"
    w.mkdir()
    _git(w, "init", "-q")
    _git(w, "config", "user.email", "t@example.invalid")
    _git(w, "config", "user.name", "t")
    (w / "kernel.py").write_bytes(b"print('one')\n")
    _git(w, "add", "kernel.py")
    _git(w, "commit", "-qm", "one")
    first = _git(w, "rev-parse", "HEAD")
    (w / "kernel.py").write_bytes(b"print('two')\n")
    _git(w, "commit", "-qam", "two")
    out = tmp_path / "out"
    out.mkdir()
    return w, first, out / "kernel.py", out / "pin.json"


def test_repin_reads_git_not_the_checked_out_files(made):
    w, first, copy, pin = made
    (w / "kernel.py").write_bytes(b"print('not committed')\n")
    said = willow_pin.repin(w, first, copy=copy, pin=pin)
    assert said == f"pinned at {first}: the first pin"
    assert copy.read_bytes() == b"print('one')\n"
    assert json.loads(pin.read_text())["commit"] == first
    assert willow_pin.problems(w, copy=copy, pin=pin) == []


def test_repin_says_what_moved(made):
    w, first, copy, pin = made
    willow_pin.repin(w, first, copy=copy, pin=pin)
    assert willow_pin.repin(w, first, copy=copy, pin=pin).endswith("nothing moved")
    assert willow_pin.repin(w, "HEAD", copy=copy, pin=pin).endswith(
        "the kernel changed"
    )
    assert copy.read_bytes() == b"print('two')\n"


def test_check_names_a_changed_copy_and_a_missing_commit(made, tmp_path):
    w, first, copy, pin = made
    willow_pin.repin(w, first, copy=copy, pin=pin)
    copy.write_bytes(b"print('edited by hand')\n")
    found = willow_pin.problems(w, copy=copy, pin=pin)
    assert any("the pin says" in p for p in found)
    assert any("byte for byte" in p for p in found)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    _git(elsewhere, "init", "-q")
    assert any(
        "no git there holds commit" in p
        for p in willow_pin.problems(elsewhere, copy=copy, pin=pin)
    )
