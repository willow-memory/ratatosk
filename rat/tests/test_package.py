"""rat as a package: what the wheel carries, and what an installed rat says."""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
import venv
import zipfile

import pytest
from conftest import ROOT, rat

import willow_pin

TOML = (ROOT / "pyproject.toml").read_text(encoding="utf-8")


def carried(target: str) -> set[str]:
    m = re.search(rf"targets\.{target}\]\nonly-include = \[(.*?)\]", TOML, re.S)
    return set(re.findall(r'"([^"]+)"', m.group(1)))


def test_the_wheel_carries_every_module_the_command_reaches():
    ours = {p.stem for p in ROOT.glob("*.py")}
    todo, seen = ["__main__", "layered_chat"], set()
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        for n in ast.walk(ast.parse((ROOT / f"{name}.py").read_text(encoding="utf-8"))):
            got = [a.name for a in n.names] if isinstance(n, ast.Import) else (
                [n.module or ""] if isinstance(n, ast.ImportFrom) else [])  # fmt: skip
            todo += [g for g in got if g in ours]
    assert {f"{n}.py" for n in seen} | {"willow.pin.json"} <= carried("wheel")
    assert carried("wheel") <= carried("sdist")


def test_it_names_itself_as_it_was_run():
    said = subprocess.run([sys.executable, str(ROOT / "__main__.py")],
                          capture_output=True, text=True, check=False)  # fmt: skip
    assert said.returncode == 2 and "    ratatosk check" in said.stderr
    assert "runtime.py" not in said.stderr
    assert "    python runtime.py check" in rat().stderr


@pytest.mark.parametrize("verb", ["fix", "code"])
def test_a_python_without_pytest_is_refused_before_anything_runs(tmp_path, verb):
    """Installed as a tool, rat's Python has no pytest: fix said '1 test
    fails' and that it landed in no function."""
    venv.create(tmp_path / "bare", with_pip=False)
    py = tmp_path / "bare" / ("Scripts" if os.name == "nt" else "bin") / "python"
    r = tmp_path / "repo"
    r.mkdir()
    (r / "test_a.py").write_text("def test_a():\n    assert True\n")
    assert rat("start", "--box", tmp_path / "box", "--key", tmp_path / "key",
               "--mirror", r).returncode == 0  # fmt: skip
    how = ["--code-only"] if verb == "fix" else ["--url", "http://127.0.0.1:9/v1", "--model", "m"]  # fmt: skip
    got = rat(verb, "--box", tmp_path / "box", "--to", r, "--python", py, *how)
    assert got.returncode == 2, got.stdout + got.stderr
    assert "pytest isn't installed for" in got.stderr and "--python" in got.stderr


def test_the_built_wheel_holds_the_pinned_willow(tmp_path):
    builder = pytest.importorskip("hatchling.builders.wheel")
    if (ROOT / "willow").exists():
        pytest.skip("a bundle is beside rat already; the build would use it")
    try:
        made = list(builder.WheelBuilder(str(ROOT)).build(directory=str(tmp_path)))
    finally:
        if willow_pin.bundled_commit(ROOT / "willow"):
            import shutil

            shutil.rmtree(ROOT / "willow")
    with zipfile.ZipFile(made[0]) as z:
        z.extractall(tmp_path / "in")
    assert willow_pin.problems(tmp_path / "in" / "ratatosk" / "willow") == []
