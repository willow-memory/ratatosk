# SWE-bench Lite, sympy: the 7B alone against the full seat

What is run, how and what counts is in [FROZEN.json](FROZEN.json), set
before any task was checked or any model asked; the harness is
[swe_lite.py](../../swe_lite.py). `tasks.jsonl` holds SWE-bench Lite's
sympy rows (SWE-bench, MIT; the code is sympy's, BSD), shuffled by seed 0.

Not SWE-bench as its leaderboard runs it: both arms are shown the task's
own failing tests. One run each, on one CPU.
