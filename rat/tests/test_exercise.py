"""The exercise driver: what it does to a sitting it ends."""

import os
import sys
import time

import pytest

import exercise


@pytest.mark.skipif(os.name != "posix", reason="process groups are POSIX's")
def test_a_timed_out_sitting_ends_what_it_started(tmp_path):
    """A seat killed at its timeout takes the tests it started with it: no
    child runs on into the next task."""
    pid = tmp_path / "child.pid"
    started = (
        "import subprocess, sys, time\n"
        "c = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        f"open({str(pid)!r}, 'w').write(str(c.pid))\n"
        "time.sleep(60)\n"
    )
    _, how, _ = exercise.sit([sys.executable, "-c", started], "", timeout=3)
    assert how == "timed out"
    child = int(pid.read_text())
    for _ in range(50):
        try:
            os.kill(child, 0)
        except ProcessLookupError:
            return
        time.sleep(0.1)
    pytest.fail("the sitting's child outlived it")
