# rat

A model on your own machine answers from your own files, and the answer
waits for you. rat is the runtime that does that, over
[Willow](https://github.com/willow-memory/Willow): Willow's kernel decides
what is read, a local model only suggests, and only you seal.

It is ratatosk put together again from Willow's add-ons, with the standard
library and nothing else.

## The three lines

1. **Every model is on this machine.** A URL that isn't this machine's is
   refused before a word is sent, and nothing goes through a proxy.
2. **The kernel asks first.** Your question is a bite on your record; only
   the passages it served reach the model, and a question your files can't
   answer never reaches one.
3. **A reply is a suggestion.** It waits on your seal, naming the model that
   gave it. Nothing here seals, and nothing reads your key.

## First answer

    python runtime.py first ~/notes when does the first frost come

One command, one folder: it makes your box over `~/notes` where it is (once,
under `~/.rat`, its seal key beside it, which nothing here reads), finds a
model server running on this machine, and has its first model suggest an
answer from the passages your box holds, waiting on your seal. Under the
answer is each passage it cites, whole, where it is from: the check strikes
a word no passage holds, but a passage's own words can answer another
question, and that is for you to see before you seal. With no server
running, it shows the passages themselves. Run it again with another
question and the same box is used. `--model NAME` picks the model, `--url`
a server on a port of its own. It needs Willow beside rat, or rat's bundle
(below); everything after that is the sections that follow.

No server yet? With llama-cpp-python's server installed
(`pip install 'llama-cpp-python[server]'`) and a `.gguf`:

    python runtime.py serve ~/models/qwen2.5-3b-instruct.gguf

runs it on this machine only, at port 8080 where `first` looks, the weights
read into memory once rather than mapped from the file, which on a CPU that
repacks them halves what it holds (the 7B coder: 6.9 GB, not 11.2).

## Set it up

You need Python 3.9 or newer and a Willow git checkout that has the commit
[willow.pin.json](willow.pin.json) names, on any branch, beside this folder
or where `WILLOW` says. rat runs Willow's kernel and the add-ons the pin names, and only as that
commit has them: a copy of it is made from Willow's git and kept there,
and nothing runs when a pinned file differs. `python willow_pin.py follow`
moves the pin to Willow's newest, keeping it only when `check.py` passes.

Or carry Willow with rat: `python willow_pin.py bundle` writes the pinned
commit's 73 files, read from Willow's git and each held to its hash, with
Willow's LICENSE, into `willow/` beside rat. With no `WILLOW` set, rat runs
that bundle, still held to the pin file by file, and needs no Willow beside
it; `WILLOW`, set, still wins.

### As a package

`uv build` (or `python -m build`) in this folder makes a wheel that carries
that bundle, so what it installs needs no Willow and no git: Python 3.9 or
newer, and nothing else. It isn't on PyPI yet; from the file:

    pip install dist/willow_ratatosk-*.whl
    ratatosk first ~/notes when does the first frost come

`ratatosk VERB` is `python runtime.py VERB` everywhere below. A build with no
Willow git to read, or with a file that isn't the pin's, stops. `code` and
`fix` run your project's tests with the Python rat is installed in; when that
one has no pytest, they say so, and `--python` names your project's own.

From this folder instead:

    python runtime.py check

Then make your box, reading your folder where it is:

    python runtime.py start --box ~/rat-box --key ~/rat-key --pile ~/notes

Willow's kernel lays it, and writes your seal key at `--key`; nothing here
reads it. Willow's starter words are copied beside the box for you to add
your own to. A box, key or words list already there is never laid over.

And run a model server: Ollama, llama.cpp's `llama-server`, LM Studio or any
of the others Willow's local-model knows.

## Use it

    python runtime.py ask --box ~/rat-box when does the first frost come

`ask` is your box's answer with no model: the passages the kernel serves for
the question, from an index kept beside the box (Willow's indexed-bite,
brought current first, so a file you changed is read again). It is the
kernel's own bite, with the same passages and the same row on your record,
in a fraction of the time. Each passage says what it `lacks`, the question's
words it doesn't hold, and personal numbers and keys are withheld from what
prints (Willow's privacy) and counted.

    python runtime.py servers
    python runtime.py window --url http://127.0.0.1:11434/v1 --model gemma3:4b
    python runtime.py suggest --box ~/rat-box --model qwen3:8b --model gemma3:4b \
        "what goes in biscochitos"

`suggest` has a model on this machine suggest an answer from only the
passages served, and the suggestion waits on your seal, naming the model
that gave it. `--model` more than once is a ladder: a model that is
overloaded, rate limited, too small for the request, timed out or gone
steps to the next. `servers` and `suggest` are Willow's local-model, and
`window` is its model-window.

Before a model is sent anything, the chat is weighed against the window
that model runs with, as its own server says it, with room kept for the
answer. A model too small for it is stepped past unasked; when no model
named can hold it, nothing is sent, and you are told why. The chat is
refused whole, never cut. `--ctx N` says the window when a server won't
(llama-cpp-python's doesn't); without it, such a server is asked without
weighing, and rat says so.

A model can also run inside rat itself, with no server: add its weights
file once, and Willow's weights-card keeps its card beside the box (its
SHA-256, size, architecture and licence):

    python runtime.py model add --box ~/rat-box --weights ~/models/qwen2.5-1.5b.gguf
    RAT_PYTHON=~/llama/bin/python python runtime.py suggest --box ~/rat-box \
        --weights ~/models/qwen2.5-1.5b.gguf --model gemma3:4b "what goes in biscochitos"

That is the first tier: the file is held to its card (Willow's weights-pin)
before it loads, and a file that changed since is never loaded. It runs in
Willow's in-process, in the Python `RAT_PYTHON` names, which needs
llama-cpp-python. When it has nothing to propose, the server tier is asked.
There is no cloud tier.

Every answer from a server is asked for in a shape, an answer and the
passages it cites, and held to them by Willow's sentence-check: an answer
with a word or number no passage it cites holds, or one citing the wrong
passage, is printed and struck, and proposed to no one. That is what makes
a small model useful. Asked unshaped, Qwen2.5 0.5B never wrote the `[1]`
that cites a passage, so nothing it said was proposed; shaped, six of seven
answers were proposed, each citing the passage that held it, and the one
that cited the wrong passage was struck. (The model loaded inside rat is
not shaped yet: Willow's in-process asks its own way.)

## Code with it

    python runtime.py start --box ~/proj-box --key ~/rat-key --mirror ~/proj
    cd ~/proj
    python ~/rat/runtime.py code --box ~/proj-box \
        --url http://127.0.0.1:11434/v1 --model qwen2.5-coder:7b --python .venv/bin/python

`code` is a seat in your repository: you type a task, and a model on this
machine works it one action at a time, Search, Read, Glob, Edit, Write,
Bash or Done, until it says it is done. Each edit is shown to you as a
diff, each new file as one, and each command as it will run, and nothing
happens until you type `y`.

At a terminal it looks like a coding CLI: the model's word for each step,
each action as `⏺ Read(path)` with what came of it under `⎿`, rat's own
checks, mends and undo as steps of their own, diffs with line numbers, and
each question in a box: 1 yes, 2 no, 3 no with a word for the model. Piped,
or with `--view plain`, it prints the plain lines shown here.

The repository is what rat writes (`--to`, or the folder you are in), so it
is never a box's pile: Willow's rule is that nothing changes an original.
`start --mirror` lays the box on a mirror of the repository's text, kept
beside it (`~/proj-box.rat/mirror`; no `.git`, no binary, nothing over a
megabyte), brought current once a task, and each file rat writes at once
(a command, the whole of it), one writer at a time and each file whole
(osier's box lock and atomic write). `code` and `fix` refuse a
`--to` that is what a box reads, or holds it.

    > raise the retry limit to 5
      look   3 places hold its words
      read   src/net.py
      edit   src/net.py
      --- a/src/net.py
      +++ b/src/net.py
      @@ -1,4 +1,4 @@
      -RETRY_LIMIT = 3
      +RETRY_LIMIT = 5
      allow? [y/N] y
      checks src/net.py compiles; 1 test file reaches it (tests/test_net.py): 1 passed.
      done   Raised the retry limit to 5.

The work that doesn't need a model is done without one, so a smaller model
can sit here:

- **The kernel looks first.** The task's words are bitten from the box before
  the model's first step, and the places that hold them are what it reads
  first. `Search` is the same bite.
- **Each reply is one action, held by grammar.** The server is asked for one
  of seven JSON shapes, so a small model can't send a broken call.
- **Willow's hooks hold every call**, called as Claude Code calls them:
  hook-guard (never your key, never a write into the box), hook-leaks (no
  key or password written or run), hook-read-first (no edit to a file it
  hasn't read as it now is), hook-errors (the third same failure is blocked
  and named), and hook-impact (before an edit, the places in your files that
  name it). A block is said to you and to the model.
- **A hook runs only as pinned.** Before each hook, rat holds its Willow to
  the pin again: a file changed since it started (as when rat works on
  Willow itself), or a new module set beside a hook, and no hook runs. With
  Willow's hook-pin you pin each hook too, by your seal:
  `python runtime.py pin-hooks --box BOX` proposes the six, and
  `python kernel.py seal --box BOX SUBJECT` is yours. A hook changed since
  you sealed it never runs; one you haven't sealed still runs, and rat says
  so once a sitting. Nothing in rat seals.
- **What the model was told** is kept: each thing `code` and `fix` sent a
  model, after privacy, and what it replied, word for word, a file a
  sitting in `told/` beside the box (`BOX.rat/told/`), the newest 20. The
  sitting's last line says which file.
- **The last word on a task is code's:** what changed, then whether the
  tests pass, how many still fail, or that there are none.
- **Code compiles and tests, not the model.** After each edit you allow,
  Willow's hook-checks compiles the file and runs the tests that reach it
  (`--python PY` names the Python your tests need; rat's own by default),
  and hands the model only what failed. The model writes the small diff;
  code says whether it worked.
- **Privacy first**: what a file or a command shows the model goes through
  Willow's privacy, so personal numbers and keys are withheld.
- **No shell, no way out**: a command is one program and its arguments, and
  every path is the repository's.
- **A file read again unchanged** isn't shown again: the model is told it
  has those lines, and to edit or be done.
- **The same reply three times running, the same action a fourth time in
  a task** (the hooks have had their word on the third), **or a reply that
  isn't an action twice running** (told once, and still none), ends the
  task, said.
- **A task that ends with tests failing** hands them to fix, below. When
  its change left a test file unable to be loaded, where it loaded before,
  the code it changed is put back first, said, since a file lost at its
  import runs no test for fix to follow.

## Fix failing tests, one small task at a time

    python runtime.py fix --box BOX --url URL --model NAME [--to REPO] [--runs N] [--issue FILE] [TEST ...]
    python runtime.py fix --box BOX --code-only [--to REPO] [TEST ...]

A small model isn't given a job and left to plan it. It is given one task:
**THIS IS YOUR TASK. FIX THE BUG IN THIS CODE.**, the failure, and the one
function the failure lands in, in a new chat with no history. It answers with
the function, fixed. The rest is code:

- **Code finds the task.** Willow's hook-checks runs the tests. Each failure
  lands in the deepest function of the repository's own code in its trail,
  or, when the trail stops in the test, a function the failing line calls.
  What another target's file imports goes first.
- **When there are words to go by, they come first**: the task you typed to
  `code`, or a bug report in `--issue FILE`. When several tests fail, the one
  whose own code those words fit best is the one worked on, and its failure
  is the one the model reads: the others may fail for a reason of their own.
  Of the functions the failing tests ran, the one your words fit best comes
  first, then those that test's code and failure fit best. Eight are each
  given a fix you allowed before, code's own near name, and the model once,
  with the words in what it reads; one too long to write out in that round
  waits. When none of those fixes it, the rest goes on as without words, from
  the same test. The tests for one bug in a big project run hundreds of
  functions, and its trail often stops in the test; the report usually names
  what is wrong.
- **When no try fixes where it lands, or above it**, what that function
  calls is tried next, up to three, in the order it calls them, from
  Willow's call-graph: a function that handed it a wrong value has
  returned, so no traceback shows it. Only the repository's own code, and a
  call named only where the code says what it reaches.
- **When no trail places it**, as when a unittest assert names only the
  test's own line, Willow's suspects runs the tests once and ranks the
  functions the failing tests ran and the passing ones didn't (spectrum-based
  fault localization, by Ochiai). The first is the task; the next two are
  tried in turn when no try fixes it. Before a model is asked of any of
  them, the fixes no model is needed for (the book, code's own, the starter
  shapes) are tried on the first eight: they take seconds, and a bad value
  set in a constructor fails in many functions and ranks below them. Two
  functions of one name in a file, a constructor in each class, are two.
- **When the test runs a module in a process of its own** (`python -m
  NAME`, or `NAME.py`), and so no trail of the child's reaches the failure,
  the task is what the module's `if __name__ == "__main__":` calls (or a
  package's `__main__.py`). Only a call that starts a process counts.
- **A test that never ends fails.** hook-checks stops tests that run past
  its limit and names no failing test; that counts as a failure, and
  pytest's faulthandler, after 20 seconds, prints the stack it is stuck in,
  which is the trail: an `i = i + 0` loop lands in its own function, as a
  `TimeoutError`, a kind fix-book's shapes are tried on. Each try from then
  on is given 30 seconds, not hook-checks' 120, so the tries that hang as the
  bug did don't take the whole run; and once a try's tests end, ten times as
  long as the slowest that ended, at least 5 seconds: most tries of a loop
  loop too, and code tries up to a hundred and twenty a function. Tests that never hung give each try ten
  times as long as their first run took, at least 10 seconds and at most
  120: a try that makes them hang is stopped in about the time they take.
- **A test that doesn't end in time without a try judges none.** A file at
  the core of a big project is reached by test files that take minutes. When
  the tests run out of time, each file that reaches it is run by itself on
  the code as it is; those that don't end in half the limit are said and left
  out, and the ones you asked for never are. A test that ends without the
  try and hangs with it still turns the try down. `code` asks the same after
  an edit: when the tests run out of their 120 seconds together, each file
  that reaches it is run alone, 30 seconds each, and one that doesn't end
  without the edit either isn't the edit's failure.
- **A run stopped in the middle of a try puts your file back.** What it was is
  kept in `BOX.rat/trying.json` while a try is in it. Ctrl-C, a kill or a
  closed terminal puts it back at once; after a hard kill or a power cut, the
  next `fix` or `code` with that box does, and says so. A file you changed
  since is left alone, and you are told where its text is.
- **Code gives it what it needs to read.** With the function come the
  functions it calls from the repository, and the module-level names those
  read (a `load()` and the `DEFAULTS` it copies). When the failure names a key,
  name or attribute that isn't there, a line says which ones near it are
  (`There is no key 'retry'. The keys near it in this code: 'retries'.`).
- **The book first.** Each fix you allow is kept on the box's record by
  Willow's fix-book, by its shape: the kind of failure, and the edit with the
  missing key, the one near it, or a number scaled by what the assert wanted
  over what it got. The next failure of that kind gets the kept fixes
  replayed and tested before anything else; one that passes is shown, and no
  model is asked. A fix from the book isn't kept twice.
- **Then the starter shapes**, after code's own fix: the twenty-three one-token
  fixes human-written fixes in popular Python projects made most often
  (`True` to `False`, an off-by-one, `/` to `//`, `if not`), counted from
  PySStuBs (CC BY 4.0). One you allow is kept. Up to thirty-two are
  tried, each shape's first place before any shape's second and no shape at
  more than three; of a shape's places, those
  in the conditions that lead to the failing line first, then the nearest.
- **Then every one-token change** the shapes didn't make: an operator to
  its opposite (`-` to `+`, `*` to `/`), a comparison to its neighbour,
  `and` to `or`, `True` to `False`, a whole number one up or down; at most
  sixty a function, each tested, and no model asked. A fix too rare to be a
  shape (`-` to `+` was made 12 times) is still a token. A 3B model, given
  the same list to pick from by number, picked the first three every time.
- **Then a change of one statement**: two arguments of a call swapped back,
  a name for its look-alike (`min` for `max`, `startswith` for `endswith`),
  a `self` attribute for another the class sets, a local name for another of
  the function's; at most sixty a function, in that order, each compiled and
  tested, and no model asked. On 27 plants of these kinds a 3B model fixed
  the wrong name and seldom anything else, and never two swapped arguments.
- **A minute a function for all of these.** Each try is a run of the tests,
  and a big suite's run takes seconds: past a minute on one function, the
  rest aren't run, and the model is asked. On sympy, 2278 such tries across
  three studies and their check runs fixed no task, and one sweep ran out
  a sitting's 40 minutes before the model was asked once.
- **Its own test first.** Each try runs the task's own failing test alone
  first (hook-checks' `--first`), and the rest of the test file only when
  it passes: most tries fail, and each is known in that test's time. A
  suspect has no own test, so every test that failed before runs first: a
  try that leaves them all failing fails there. What fails before any try
  is run once a file, till a fix is written.
- **Fewest left failing.** A fix passes when no test fails that didn't
  before, fewer fail, and its own test passes, so another bug's test in the
  same file can still fail. For a suspect, one of the tests you asked for must
  pass: an edit that only quiets others isn't a fix. Of the fixes that pass at
  a step, the one that leaves fewest failing is shown, not the first.
- **Code fixes what it can by itself.** When the missing key, name or
  attribute has exactly one near it, code puts that one in its place and runs
  the tests. If they pass, that is the fix shown to you, and no model is asked.
- **Three runs of the same task** (`--runs N`): the first at temperature 0,
  the rest at 0.7 with seeds of their own. Each answer is put in place,
  compiled and tested, and the file put back.
- **Code picks.** Of the answers whose tests pass: one that no longer reads
  the missing key or name, then the one most runs agree on, then the one that
  changes least. One that passes only by a default (`conf.get("retry", 3)`)
  is said to be that. It is held by hook-guard
  and hook-leaks, then shown to you as a diff with how many runs passed and
  agreed. Your `y` writes it; the tests run again, and what still fails is
  the next task.
- **Only what the tests need.** Before you see it, a model's fix loses the
  comments it added, and each of its other changes (a second import, a
  docstring re-indented, a check no one asked for) is undone in turn and
  tested; one the tests pass without stays undone, up to twelve tests a fix.
  A 3B's fixes of QuixBugs carried such extras in five of fifteen.

**A model bigger than this machine.** `--layered MODEL --layers DIR
--layered-python PY` asks, in place of a server, a model run a layer at a
time from disk by Willow's layered add-on (AirLLM), in PY, the Python that
has AirLLM; `layered.py split` cuts the model once into DIR. A 15 GB
Qwen2.5-Coder 7B at full precision answered a one-function fix in at most
2.7 GB of memory on 4 CPU threads, at about a token every ten seconds. It
answers greedily, so it is asked once a task, not three times.

**A ladder.** Give both `--url --model` and `--layered`, and a task goes to
the server's small model first, three runs; only one that none of them
fixes climbs to the layered model, asked once. The small fast model takes
what it can, and the big slow one only the rest.

On a bug spread over two files (a wrong unit in one, a wrong key in the file
that uses it), a 7B coder fixed both, one task each, in about two minutes on
four CPU cores, where the same model as an agent in `rat code` didn't. Until
the task carried the near-key line, every run hid the wrong key behind a
default, and the tests passed it. With code making the near-key fix itself,
a 3B coder fixes the whole bug in under twenty seconds: the wrong unit by the
model (two runs of three), the wrong key by code. A 1.5B coder still can't
fix the wrong unit in nine runs. Once the 3B had fixed it and you had
allowed it, the same bug again took no model at all, and neither did a new
one of the same shape (`minutes * 6` where the test wanted `* 60`).

## Bugs no one has seen

    python plant.py make --lib LIB --to DIR --python PY [--each N]
    python plant.py run --plants DIR --url URL --model NAME --python PY [--model-only]
        [--part K/N [--left] [--past RESULTS.json ...]]
    python plant.py run --plants DIR --code-only --python PY [--part K/N ...]
    python plant.py sum --plants DIR --model NAME [--model-only]
    python plant.py sum --plants DIR --code-only
    python quixbugs.py make --rows quixbugs_python.jsonl --to DIR

`plant.py` measures `rat fix` on bugs no one has seen, in code people
wrote: modules of a Python 3.9 standard library (an extracted CPython
source's `Lib`, run by a 3.9 interpreter), each with its own tests. It
plants a bug by undoing a fix people make most (the starter shapes'
counts), keeps the plants the module's tests catch, and gives each to `rat
fix` blind, in a copy with a new box. `--model-only` measures the model
alone, since a starter shape would undo its own plant, and `--code-only`
the other half, with no model at all (`rat fix --code-only`). No CPython
code is in rat.

`quixbugs.py make` writes QuixBugs' 40 Python programs as a plants dir
`plant.py run` takes, from the Hugging Face copy's rows (Muennighoff/
quixbugs): each module the correct program, its plant the bug put back.
No QuixBugs code is in rat either.

Every plant is one token, so the one-token changes undo any plant whose
function `rat fix` reaches: since they came in, `--code-only` measures
finding the function more than fixing it. A bug that takes more than a
token is the model's, and these plants don't measure that. `make --set
statements` plants those: a fix of one statement undone, by PySStuBs'
patterns (an argument dropped, a look-alike name, another variable or
`self` attribute, a call taken off an expression, a method call or an `and`
dropped, two arguments swapped), so a token's change undoes none of them.
`rat fix` now tries four of those kinds itself (arguments swapped, a
look-alike name, another variable or attribute), so on them it measures
finding the function, as the token plants do; what it can't put back (a
dropped argument, call, method call or `and`) is still the model's.

A run of every plant takes hours. `--part K/N` runs one of N parts, so each
ends before a limit on how long a job may run; Willow's test-shards cuts
them by how long each plant took in an earlier run's results, so the parts
end about together, and `sum` adds the parts' results up. A part that ran
long is no loss: `--left` cuts only the plants no part has run yet.

Two steps of `rat fix` came from it: when no try fixes the function a
failure lands in, the next one up the trail, its caller, is the next task
(a wrong argument surfaces in the function it is passed to); and
`--model-only`, the model with the book, code's own fix and the shapes left
out.

## Whether a model is still the one you trusted

    python runtime.py model add --box ~/rat-box --weights ~/models/qwen.gguf \
        --runs http://127.0.0.1:11434/v1
    python runtime.py same-way --box ~/rat-box --url http://127.0.0.1:11434/v1 --model qwen
    python runtime.py drift freeze --box ~/rat-box --url http://127.0.0.1:11434/v1 \
        --model qwen --weights ~/models/qwen.gguf
    python runtime.py drift again ...

`model add` puts the hash of the model's card on your record (Willow's
model-card), with the server that runs it, so the model can't change
unseen. `same-way` asks your questions (`~/rat-box.rat/questions.txt`, one a
line) several times and says how often an answer flips. `drift freeze`
keeps a model's answers to them beside the box, and `drift again` asks
again and flags an answer that changed while the model's name and card
stayed the same: a model swapped or retuned behind the same name. Neither
puts a question on your record.

## Check a change

    python check.py

    python bench.py run --box BOX "question" --to before.json
    python bench.py compare before.json after.json

`bench.py` (osier's) times `ask` the way pyperformance does and says whether
a change made it faster or slower past the noise.

The pin, ruff, and the tests. A test that needs a real model runs when
`RAT_MODEL_URL` and `RAT_MODEL` name a server's, or `RAT_PYTHON` (with
llama-cpp-python) and `RAT_WEIGHTS` a GGUF file, and says it skipped when not.

What rat doesn't do yet is in [docs/OPEN.md](docs/OPEN.md).
