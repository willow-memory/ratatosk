# SWE-bench Lite, sympy: the 7B alone against the full seat

What is run, how and what counts is in [FROZEN.json](FROZEN.json), set
before any task was checked or any model asked; the harness is
[swe_lite.py](../../swe_lite.py). `tasks.jsonl` holds SWE-bench Lite's
sympy rows (SWE-bench, MIT; the code is sympy's, BSD), shuffled by seed 0.

Not SWE-bench as its leaderboard runs it: both arms are shown the task's
own failing tests. One run each, on one CPU.

## Result (2026-12-21)

Both arms resolved **0 of 20**; no task was resolved by one arm only, so
there is nothing for a sign test to weigh. `summary.txt` has each task's
ending both ways.

What the sittings show, which the score does not:

- **5 of 20 never reached the model, in both arms** (12481, 13480, 13647,
  13915, 14774): the first message was already longer than the server's
  8192-token window, which llama-cpp-python refuses with
  `context_length_exceeded`. rat's own count of the chat (model-window's
  weight) came out under the server's here. That is a fault in rat, not
  the model.
- **The full arm timed out on 11 of 20** at 2400 s. In each, the model said
  done within a few steps; the rest of the sitting went to the checks after
  it, which run every test file a change reaches (20 or more in sympy's
  core), again on each try.
- **The model most often tried to edit ISSUE.md or the test files**, which
  the task forbids; the seat refused each time, as it should.
- A sitting stopped at its time limit leaves its pytest running for about a
  minute into the next one (only rat's own process is killed). Both arms
  share this; it is the harness's fault.

Limits: sympy only; both arms are shown the failing tests, so this is not
the leaderboard's setting; one run each, on 4 CPU threads.
