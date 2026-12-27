# Results: `rat fix` on bugs no one has seen

What `plant.py` measured, on this repo's own commits. Each run gives every
plant to `rat fix`, blind, in a copy of its own with a new box, on a CPU (4
cores), the model served by llama.cpp's OpenAI-compatible server.

## The plants

27 bugs in 9 modules of CPython 3.9.25's standard library (base64, calendar,
colorsys, fractions, getopt, graphlib, netrc, quopri, sched), 3 a module,
each a fix people make most, undone, and caught by the module's own tests,
run by Python 3.9.25:

    python plant.py make --lib Python-3.9.25/Lib --to DIR --python python3.9 --each 3

[plants.json](plants.json) lists them: the module, the function and line,
the fix undone, and how many human fixes it stands for. The lines of code
themselves are left out, as `plant.py` keeps all CPython code out of rat.

## The numbers

| model | rat | model alone | the full pipeline |
|---|---|---|---|
| Qwen2.5-Coder 3B (Q4) | 77ca044, before the suspects | 5 of 27, 63 model calls | 7 of 27 (4 starter shapes, 3 model), 51 calls |
| Qwen2.5-Coder 3B (Q4) | fe7bed0 to c427d06 | **9 of 27** (8 as they were), 186 calls | **17 of 27** (13 starter shapes, 4 model), 114 calls |
| Qwen2.5-Coder 7B (Q4) | c427d06 | **18 of 27** (13 as they were), 153 calls | **20 of 27** (12 starter shapes, 8 model), 105 calls |

"As they were": the line came back as people wrote it; the rest pass the
module's tests another way. The model alone (`--model-only`) leaves out the
book, code's own fix and the starter shapes, so a plant a shape undoes
counts for the model only if the model undoes it.

What moved the 3B from 7 to 17: the suspects (Willow's `suspects`, which
ranks functions by the failing and passing tests that ran them) placed 7 of
the 8 plants no trail placed, and are asked again when no try fixes what the
trail points at; and privacy 0.1.4 stopped reading netrc.py's own code as a
typed password, which had made hook-leaks refuse two passing fixes.

The 7B fixes twice what the 3B does alone, with fewer calls, since it more
often gets a fix in its first runs; with the full pipeline, 20 against 17.
It fixed four the 3B never did (fractions-1, getopt-2, quopri-2, sched-3),
and missed one the 3B fixed (quopri-1). Six neither fixed: base64-1,
calendar-3, colorsys-1, graphlib-1, netrc-2 and quopri-3.

Still missed: base64-1 is never placed (its test runs the module in a
subprocess, where the suspects can't see); the rest are placed, and the
model's tries fail.

## The files

- [3b-before/](3b-before/): the run at 77ca044, in one go.
- [3b/](3b/): `results-coder3b-model-only.json` and `results-coder3b.json`,
  the parts added up by `plant.py sum`; `parts/`, each part's results and
  what it printed. The full pipeline's JSON says 15 of 27: netrc-1 and
  netrc-3 were run again after the privacy fix, in
  [netrc-again.txt](3b/netrc-again.txt), and both were fixed, which makes 17.
- [7b/](7b/): the 7B's two halves added up, and its parts. In the third part
  (`left19`), the server was killed for memory partway through (by a test
  run beside it, not by the benchmark), so getopt-3 and netrc-2 got no
  answer; their rows were taken out of that part's JSON, so `--left` runs them
  again with the rest.

Times are of this machine with nothing else on it, so compare counts, not
seconds: the suspects made a 3B plant about three times slower than before.
