# Open

What rat doesn't do yet, and what someone else needs before they can run
with it. Each is a question for the owner before it is built.

## Detaching from the Willow checkout

- **rat needs a Willow git checkout beside it.** The pin names 71 files
  (kernel.py, 26 add-ons, 2 deps add-ons), each by SHA-256 at one commit,
  and nothing else in Willow matters to it. A `WILLOW` that isn't a git
  checkout already runs where it is, held to the pin; what's missing is a
  way to get those files onto a machine without all of Willow.
- **`willow_pin.py bundle` (2026-12-08)** is the build step: it writes the
  pin's files at the pinned commit, each held to its hash, with Willow's
  LICENSE and the pin, into `willow/`; with no `WILLOW` set, rat runs it.
  From a folder with no Willow anywhere near, `ask` and `fix --code-only`
  ran from it. It is meant for the provider and osier too, whose
  willow_pin.py is the same file.
- **A pin can miss what an add-on reaches.** The first bundle failed:
  batch-ask's scan.py puts its sibling `todo` on its path, and the pin
  didn't name `todo`, which a full copy of Willow had hidden. It is pinned
  now. Since 2026-12-11 repin refuses a pin whose files reach, by their own
  place (`Path(__file__)...parents[N] / "NAME"`), a file of the commit the
  pin doesn't hold, and names it (`reaches`); without `todo` it names
  batch-ask's scan.py. The provider's (127 files) and osier's (32) pins
  miss none. A reach by any other spelling isn't seen. Their
  willow_pin.py, the same file, doesn't have this yet.
- **The plan (2026-12-08): rat becomes willow-ratatosk on PyPI.** The
  owner's word: archive what is on ratatosk's head now, move rat into it,
  and release. No one but the owner uses the old package, so nothing needs
  keeping for others. The pieces:
  - at build, `bundle`, and the wheel (2026-12-29): rat's own
    pyproject.toml, built from `rat/`. Installed with no Willow, no git and
    nothing else, on 3.9 and 3.13, `check`, `first`, `start` and `fix
    --code-only` ran; an edited file stopped it; over willow-ratatosk
    1.17.1 it left nothing of the old package. Willow has a LICENSE
    (Apache 2.0) but no NOTICE at the pinned commit;
  - left for the owner: the archive, moving rat into ratatosk's place, the
    version (2.0.0.dev0 is a placeholder), and the release. The pin is one
    commit past Willow's main (ce2041f8, suspects: a suite's own skip is no
    failure), so that commit should reach main first. Windows isn't tried;
  - the hashes are still checked before anything runs, since files in
    site-packages can be edited too; seals on hook hashes carry over;
  - `repin` and `follow` become the maintainer's: a user moves Willow by
    upgrading rat;
  - in-process (llama-cpp-python) and layered (AirLLM) as extras; the base
    install is the standard library;
  - the console command `ratatosk` is rat's; `ratatosk-listen` has nothing
    in rat to run, and goes; release-please is already set up there.
- **Run from read-only files: it runs (2026-12-11).** rat at its head and
  a fresh `bundle`, on a read-only mount with no `__pycache__` and no
  `WILLOW`: `check` found the bundle, `start`, `ask` and `fix --code-only`
  (which mended a planted `+ 1`) ran, the box and repository elsewhere;
  and rat's whole test suite passed from the mount (218, with `WILLOW` at a
  checkout, since the tests need one). From a wheel in a real
  site-packages since 2026-12-29.

## `code`, the seat

- **The repository is `--to` (2026-12-08)**, the owner's choice for a rat
  card in Willow: rat writes it, so it is never a box's pile, and the box
  reads a mirror of it kept beside the box. It is walked once a task, not
  a search, and a file rat writes goes to it alone; on 30,000 files the
  first mirror took 4.5 s, each task's walk 1.3 s, one file half a
  millisecond. It still costs the repository's text again on disk (119 MB
  for 119 MB); hard links would cost none, but a write to the repository
  would then change the box's pile under it.

- **A small benchmark (2026-12-08).** exercise.py gives Exercism's Python
  exercises (the set Aider's benchmark uses) to the seat, y to everything,
  and lets each exercise's unchanged tests decide. On five, the 3B coder
  passed 1. A plan first passed 0, written by the coder (a plan of
  process, not of code) or by a 3B instruct model (neater, but wrong:
  "return None" where the tests want False). Every miss ended in the model
  repeating itself: first reading a file it had, which the next reply's
  grammar now turns away from, then editing with a test's line as `old`,
  which the seat now answers with where that text is and the file itself.
- **fix's stages come first (2026-12-09).** A test that fails after an
  edit goes to the book, code's own fix, the shapes and the one-token and
  one-statement changes, on the function the failure lands in, before the
  model is told; one that passes waits on the person's `y`. Not yet: the
  trim (it undoes a model's added pieces the tests don't need, which here
  is the model's own edit), and a failure that lands in no function (a
  module's constant) still goes straight back.
  On the Exercism five (2026-12-09, the 3B coder) it ran 13 times and
  fixed nothing: 0 of 5 passed, against 1 of 5 the run before (whose
  prompts differed, so not the same run). The model writes whole functions
  from a stub, wrong in their logic, which no one-token or one-statement
  change mends, and each mend tries up to 120 changes (230 tries on
  matching-brackets). It may still pay on an edit that nearly works; held
  to edits of a few lines, it would cost nothing on the rest.
  Held to edits of three lines or fewer (`SMALL`; `--mend no` turns it
  off), on 13 QuixBugs where the model edits a planted bug (2026-12-09,
  the 3B coder, each run once): 4 of 13 passed with the mend, 2 of 13
  without. It ran 6 times on 4 exercises and mended 2, both with no model
  asked: knapsack (`<` to `<=`, the planted bug) and levenshtein (a shape,
  1 to 0); the model alone failed both. Steps were the same or fewer on
  every exercise but reverse_linked_list (7 against 6). One run each, so
  the 2 could be luck; the mends themselves are not.
  On all 38 QuixBugs exercise.py can build (2026-12-10, the same 3B and
  server): 6 of 38 passed with the mend, 3 without. Of the 5 that passed
  one way only, 4 went the mend's way, and each was the mend's own fix with
  no model asked (knapsack `<` to `<=`, levenshtein 1 to 0,
  find_first_in_sorted `<=` to `<`, rpn_eval's arguments swapped); the
  1 the other way, flatten, had no mend fire in it: the server's answers
  drifted and the model went on to edit the test. Steps: 203 with the
  mend, 213 without. Run again, knapsack, levenshtein and sieve came out
  the same both ways. A sign test on 4 against 1 says p = 0.375, so the
  count alone doesn't settle it; what does is that each of the 4 is a fix
  the mend made itself, and nothing it did lost one.
  The 3B's numbers are low: in 29 of its 76 sittings no edit applied,
  because it sends `old` without the line's indent and the whole-lines
  rule refused it (both ways alike). tools.py now takes such an `old` as
  the line it names (2026-12-10); the 3B wasn't run again.
  The 7B coder on the same 38 (2026-12-10, after that change, each run
  once): 3 killed the model server, each way (shunting_yard,
  topological_ordering, wrap), and are left out. Of the other 35, 15
  passed with the mend, 11 without; the 4 that passed one way only all
  went the mend's way (bucketsort, knapsack, quicksort, rpn_eval), none
  the other. Steps: 193 with the mend, 210 without. 4 against 0 is p =
  0.125 on a sign test: the same direction as the 3B, still one run.
  With the hand-off (2026-12-11, the same 7B and server, each run once): a
  sitting that stalls (a loop, out of steps, or done with tests failing)
  hands its failing tests to fix. The same 3 killed the server three times
  and are left out again. Of the other 35, 27 passed with the hand-off,
  against 15 with the mend alone; 12 passed with the hand-off only
  (detect_cycle, find_in_sorted, kheapsort, lcs_length,
  longest_common_subsequence, mergesort, minimum_spanning_tree, pascal,
  reverse_linked_list, shortest_path_length, shortest_paths,
  subsequences), none the other way. 21 sittings were handed and 13 of
  those passed. 12 against 0 is p = 0.0005 on a sign test. It cost more
  time: 305 minutes against 239. Without the mend, run a second time, 11
  passed again, the same 11 (35 of 35 agree), so the runs repeat. The 13
  fixes after a hand-off, rebuilt from their sittings' diffs (each passes
  its tests again), are right, not only passing: 8 are QuixBugs' correct
  program line for line, pascal differs only in `range(0, r + 1)` against
  `range(r + 1)`, shortest_paths writes the same `min` as an `if`, and
  kheapsort (a heap one wider), lcs_length (a table in place of a
  Counter) and minimum_spanning_tree (`list()` round a set it changes)
  are other code that gives the correct program's answer on 3000 random
  inputs each (2026-12-11).
- **The tests are held to a memory limit, and `serve` halves the server (2026-12-12).**
  A model's bad edit can make a test eat memory, and the kernel then kills
  the biggest process, which is the model server, not the test: bucketsort
  did this on the 7B until its tests ran under `ulimit -v` (2 GB, set
  outside rat). Now every test rat runs (hook-checks after an edit, fix's
  tries and its stuck run, plant.py's) and every command the model runs is
  held to the card's `test memory` (half this machine's with no card, less
  when less is free since 2026-12-31;
  plant.py's the same half): past it the test gets MemoryError and
  fails, which the model is told. Not on Windows (no `resource`). The
  7B's own server still grew past 12 GB on three long sittings and was
  killed; rat saw "no answer". That wasn't a leak (2026-12-12): its
  memory held steady over requests, but it was 11.2 GB from the start,
  the weights held twice, mapped from the file and again as this CPU's
  repacked copy (AMX). Not mapped (`--use_mmap false`) it holds 6.9 GB,
  at the same speed (the same 1335-token prompt: read at 68 and 70 tokens
  a second, answered at 3.9 to 4.4 and 4.2 to 4.6). `serve` starts
  llama-cpp-python's server that way, on 127.0.0.1, and refuses what this
  machine can't hold: about the weights, the window's cache (from the
  file's header: layers, key-value heads, head width) and 2 GB, which for
  the 7B at 8192 is 6.8 GiB against 6.6 held; and a window past the one
  the model was trained for. `first` names it when no server runs. A
  server the machine kills anyway, serve starts again (3 times at most),
  and a sitting or fix whose question it was waits up to 300 seconds for
  it to list its models again and asks once more, where before rat saw
  "no answer" and the task ended. A server
  rat didn't start is as it was started.

- **The owner's first sitting (2026-12-19).** `code` by hand for the first
  time, qwen2.5-coder:7b on Ollama, a throwaway repository of three
  functions and their tests, two tasks. Not a measure: what a first user
  meets.
  - An Enter typed before `allow?` answered it: pressed while the model
    thought, or left by the pasted task, it sat in the terminal and was
    read as no before the diff was read. What was typed before the question
    is now dropped (`typed_ahead`, termios; not on Windows).
  - "done   The task is done." came after the only edit was said no to,
    the model's own word. Code's `result` line now follows it: what the
    task changed, or that nothing did, and since 2026-12-29 a `tests` line
    ends it: all pass, how many still fail, or that there are none.
  - "add a function smallest(items)...": twice the model renamed `largest`
    to `smallest`, body and docstring unchanged. Said no, it was Done at
    once, though it is told "Done, or another way".
  - "add a test for by_category with an empty list": `look` found no place,
    though `by_category` is in both files: the kernel serves a passage
    holding `HOLD` of the bite's words, and the task's prose words aren't
    in the code. A search that finds nothing is now asked again by the
    task's code names alone (`code_names`: snake_case, a call, a dotted
    name, camelCase). The model globbed `src/` alone,
    never `tests/`, and put `return {}` above the docstring. Allowed, the
    tests failed; the mend tried 21 one-token and one-statement changes,
    none on the line just added, though the edit just allowed is the
    plainest suspect. Now the mend tries the lines an edit just wrote first
    (`near`), and when no mend passes and the tests passed on the file as
    it was, putting the edit back is asked as its own question (`undo`);
    after the mends, since a near miss is a mend's to keep. An `edit` then
    ended with no diff and no `allow?`, and nothing said why; an action
    turned away before you are asked is now said to you (`not`), not to the
    model alone. Which refusal it was isn't known: a sitting kept no record
    of what the model was told. Since 2026-12-29 it does, `code`'s and
    `fix`'s, in `told/` beside the box: each ask as it was sent, after
    privacy, and the reply; the newest 20 sittings. The model's Done said the function "now correctly
    returns an empty dictionary for an empty list"; it returned one for
    every list. Handed to fix, 3 of 3 runs passed by taking out
    `return {}` and the docstring with it (the tests don't see a
    docstring), allowed, and kept as fix row 8. The sitting ended "every
    test asked for passes": no test was added, and the only change left
    was the lost docstring.
  - The hooks line ("not sealed by you: hook-guard, ...") is the first thing
    a new user reads after `read`, and reads like an error. It now says the
    checks are on, and that sealing them is yours to do if you like.
  - Seen in the first sittings kept so (2026-12-29, the 7B coder): a task
    whose only edit was said no to was carried to the next sitting as "The
    smallest function was not added as requested." Given the same task again
    there, the model gave it up at its first reply. A turn that asked for a
    change and made none is no longer carried (`undone`; you are still told
    of it when you ask). Three tasks said no to, then asked again in a new
    sitting: 1 of 3 made before, 3 of 3 after. In the empty-list
    task the model had been told its own false "The largest function now returns None".
  - A Done that only says what it will do ("I will now proceed with ...") is
    sent back once, the next reply not Done. It came in none of those
    three. On the sitting it was first seen in, told alone the 7B said the
    same again; kept from Done it tried a Write, was blocked for not having
    read the file, read it, and was Done with nothing made. So it doesn't
    rescue the 7B, but the turn ends as "nothing in the repository
    changed", not as an answer. Not caught: a first reply that says a change
    was made when none was asked for.

## `fix`

- **Why SWE-bench Lite came to 0, measured (2026-12-28).** The 40 sympy tasks
  of the studies, taken apart. These are tasks rat was already mended
  against, so they say where it fails, not how good it is.
  - Where: 31 of the 40 real fixes change a function that is there (9 add
    code outside any, which fix can't write). Of the 31, the right function
    came first, in the first 3 and in the first 8 for: the trail 9, 9, 10;
    suspects' order 2, 4, 6 (one failing test ties hundreds of functions);
    the issue's words over the functions the failing tests ran, 9, 11, 16.
  - Asked: in the second and third studies fix reached the right function in
    8 tasks and asked the model of it in 1; code's own tries came first and
    the 40 minutes ran out.
  - Whether the 7B can: handed the right function, the failure and the issue,
    three tries each, it fixed 5 of the 31, all at the first try. One of
    the 5 is nearly word for word sympy's own fix, which it may have seen;
    one passes the tests by a check after, not the fix. 31 of 82
    replies gave the code back as it was.
  So with words to go by, fix now asks the model first, once, of the eight
  functions they fit best (`worded`).
- **Whether a bigger model can (2026-12-29).** 49 sympy tasks (the 31 above,
  18 rat hadn't seen), the model handed the right function, the failure and
  the issue, three tries each (the first greedy), on two T4s; each reply put
  in place and held to the task's own tests.

  | model | first try | any of three | of the 31 | of the 18 |
  |---|---|---|---|---|
  | qwen2.5-coder 7B | 4 | 4 | 3 | 1 |
  | qwen2.5-coder 14B | 7 | 11 | 7 | 4 |
  | qwen3-coder 30B (a3b) | 8 | 9 | 8 | 1 |
  | qwen2.5-coder 32B | 7 | 11 | 7 | 4 |

  The 14B fixed all 4 the 7B did and 7 more; the 32B no more than the 14B.
  34 of the 49 were fixed by none. Passing the tests is all that is
  counted: some may be sympy's fix remembered, and this is with the right
  function given, which fix finds in about half. The 7B had 5 of the 31 on
  a CPU before and 3 here, so a task or two either way is noise. Not
  measured: the 14B on a laptop (its speed, its memory), nor inside rat.
- **The 14B on a machine like the owner's laptop (2026-12-29).** 4 cores, 16
  GB, no GPU, window 8192. llama-cpp-python's server keeps every token's
  score by default (`logits_all`): with it a 22,000-character prompt had the
  14B killed for memory, and the 7B held 9.9 GB. `serve` now turns it off;
  six replies, greedy and not, were the same with and without.

  | | held | first word, 4,600 / 22,000 characters | then |
  |---|---|---|---|
  | 7B | 5.5 GB | 25 s / 187 s | 3.3 tokens/s |
  | 14B | 10.9 GB | 50 s / 390 s | 1.6 tokens/s |

  Then inside `rat fix`, handed only the issue and the tests, on the four
  unseen sympy bugs it had fixed on Kaggle in at least one of three tries
  (picked for that, so the easy end for it), 80 minutes a bug, fix as of
  9025ece, the one the 7B's numbers below are from. It fixed 0 of 4; the 7B,
  with 40 minutes, had fixed 1 (13971).
  - 13971: asked first of the right function, wrong answer. The same question
    without what the function uses, with the issue's own line breaks, and as
    Kaggle worded it: 14 asks, 14 wrong here. On Kaggle 1 of 3 was right, the
    greedy one, from the same model file: that fix was luck.
  - 15609 (right in 3 of 3 on Kaggle): never asked of the right function.
    Time went to the parser, whose own tests this Python breaks.
  - 18189: asked of the right function, no answer in fix's 15 minutes. It is
    about 2,458 tokens to write out, 25 minutes at this speed.
  - 22714: asked of the right function three times. This said "three wrong
    answers"; the first, asked again and judged on 2026-12-30, passes the
    task's tests: rat had turned it down (the next item). So the 0 of 4 is
    rat's as much as the 14B's.
  - Run again on 2026-12-30 with the two items below in, 80 minutes a bug: 1
    of 4. 15609 is fixed (46 minutes, 6 asks), and in the same run the parser
    this Python breaks. 13971 and 18189 aren't. 22714 ran out at 80 minutes
    with the right answer found, three times of three, and not yet shown;
    put in by hand, it passes the task's tests. An answer given up on (the
    item after this) had taken 30 of its minutes. The 7B, 40 minutes a bug,
    has 1 of these 4 (13971); its 15609 wasn't run again after the slow-test
    fix. The server wasn't killed for memory this time.
  - Memory: the server was killed once, while tests ran: it held 10.6 GB, rat
    1.6 GB and the tests 1.1 GB. `serve`'s kind of restart carried the run
    on. Why rat grows to 1.6 GB isn't known; it held 70 MB after one ask.
  - What a function uses is looked up by bare name, so 13971's prompt had a
    pretty-printer's `join` for a string's `.join`, and a quantum circuit's
    `s` for an attribute. Leaving the section out changed no answer there,
    and an ask took 56 to 68 s rather than 79 to 107.
- **An answer given up on is no longer written on (2026-12-31).** After 15
  minutes fix stopped waiting, but llama-cpp-python's server, asked for the
  whole reply at once, doesn't notice and writes on, and the next question
  waits behind it. In the 14B's run the server spent 34 minutes on 18189's
  `diophantine` (2,416 tokens) after that run was over, and the first two
  questions of 22714 got no answer in their 15 minutes each. `code` and `fix`
  now read a reply as it is written and close the line when the time is up,
  or when rat itself ends. On the real server with the 7B, a long answer left
  at 12 seconds: the next, of one word, came after 54.5 s before and 1.2 s
  now. One greedy reply was the same both ways, and a prompt past the window
  is still refused with its reason.
  - The seven sympy bugs again with the 7B, 40 minutes each (2026-12-31): the
    same 4 of 7. 14774 in 631 s (was 1,075), 13480 in 312 (was 1,084, 15
    minutes of it an answer that never came), 24152 in 256 (was 419), 13971
    fixed again. Other work ran beside some of the older runs, so not all of
    the gain is this. No answer ran out its 15 minutes. 15609, 22714 and
    18189 aren't fixed; on the first two the 7B was asked of the function
    the fix changes and answered wrong.
  - A server that doesn't stream answers as before. `ask` goes through
    Willow's openai-compatible, which asks for the whole reply, so an `ask`
    given up on still holds the next question up.
- **The limit on a test's memory counts the server beside it
  (2026-12-31).** It was half the machine's: 8 GB of 16. In 22714 one
  of code's tries made a loop that never ends, and its test held 5.3 GB
  beside the 7B's 5.5. The bug's time was up by then, and the machine killed
  the server only when the benchmark's own scoring, which has no limit, ran
  the same loop too. Beside the 14B's 10.9 GB one such test would be enough.
  With no card to set it, the limit is now half the machine's or what is
  free less 2 GiB, the lower, and never under 2 GiB. It is taken when the
  sitting starts and once more at the model's first reply, for a server
  that loads its model when asked; the second time it can only go down.
  Beside the real 14B server, a test that eats memory without end: at the
  old limit (7.9 GiB) the server was killed, at the new (3.1) it lived. A
  test that needs more than that beside a big model fails for memory, edit
  or no edit: `test memory` in the model's card sets another limit.
- **Right fixes were turned down for tests that never end in time
  (2026-12-30).** After the failing test passes, the test files that reach
  the changed file run too, under ten times as long as the tests asked for
  took. In a big project some of those files don't end in that, with the fix
  or without it, and running out of time was counted as failing.
  - Measured with sympy's own fix put in place, 77 tasks: `fix` kept 46 and
    turned down 31, every one for time (6 of the 31 run again alone, the
    same). It now keeps 77 of 77. No model is in this: it says what fix would
    have done with a perfect answer.
  - So every count of what fix fixes in sympy from before this is too low by
    an unknown amount, the "of 9 asked, 1 fixed: the model is the limit"
    below included.
  - The price: once a file, each test file that reaches it is run alone. The
    check of the 77 took 6,940 s, was 4,324; for a file at sympy's core, 9
    minutes for one fix.
  - A test file left out judges nothing, so a fix that breaks only it is
    kept. It is named when that happens.
  - `code`'s check after an edit had the same fault, and a `fix` killed in
    the middle of a try left the try in the file; both mended the same day.
- **Which failing test, and where to look from it (2026-12-30).** With several
  tests failing, the one whose code fits the report best is the right one in
  12 of 14 mixed cases; the first to fail, in 8. Ranking the functions by that
  test's code and failure, after the report's own first pick, the first round
  asks of a function the real fix changes in 31 of 50 sympy tasks, was 22 (10
  gained, 1 lost). The order was chosen on 30 of them (19, was 13) and
  checked on the other 20 (12, was 9); none is truly unseen.
  With the 7B, 40 minutes a bug, it has fixed nothing more yet: 13971 and
  14774 are fixed before and after, 15609, 18189 and 22714 neither time.
  The item above did: with it 24152 (the 7B's answer, 7 minutes) and 13480
  (code's own, once asked there) are fixed, and neither was without. That
  is 4 of these 7, chosen as ones a model had fixed when handed the function
  or tried here before, so not a rate to expect.
- **Asking by the words first, measured (2026-12-28).** The same 7B, 40
  minutes a task, every fix allowed.
  - 20 sympy tasks rat hadn't seen. Two were used to mend fix on the way and
    aren't counted (neither was fixed). Of the other 18 it fixed 1, with
    sympy's own change, at the first ask.
  - Where: the model was asked of a function the real fix changes in 9 of
    the 18. In 7 the words put it in the first eight; in 2 more they did, but
    it was too long for the first ask and the time ran out before its turn;
    in 2 the full pass came to it. So of 9 asked, 1 fixed: the model is the
    limit now, more than the aim. A bigger one hasn't been tried.
  - QuixBugs' 40, with words and without: 36 and 35 fixed (powerset gained,
    none lost), 62 and 97 model calls, 71 and 99 minutes. The run without
    is of an earlier commit that day.
  - In 3 of the 18 an edit no model made was kept that fixed nothing asked
    about: `if` to `if not` in sympy_parser's visit_BinOp. This Python breaks
    that parser's own tests, the edit let them pass, and fewer failing was
    enough. Now one of the tests asked for must begin to pass, and the edit
    is refused in all 3. When no tests are named, all that fail are asked
    for, and an edit that quiets any of them can still be kept.

- **Python only.** Trails, `edits`, `swaps` and the tests are Python's.
- **Passing isn't right on weak tests.** With no model, 12 of the 40
  QuixBugs pass; 3 were counted not right. Looked at again (2026-12-09),
  one is wrong: depth_first_search's `search_from(goalnode) for nextnode in
  ...` says yes whenever the start has a successor. minimum_spanning_tree's
  differs from QuixBugs' fix but gave Kruskal's weight on 3000 random
  graphs; next_permutation's `not a < b` differs from `a > b` only on equal
  elements, which a permutation hasn't.
  Now a fix no model was needed for is held to two more looks, and what
  they find is said before your `y` (`loose`): the other one-token and
  one-statement changes to the lines it changed that pass too (the tests
  don't decide those lines), and a name it stops reading but still sets.
  On the 40, the 12 fixed are the same; `loose` spoke on 3: the wrong one
  (`nextnode` set and never read), and two right ones whose other passing
  change is the same on every input the tests could give
  (next_permutation's `<=`, levenshtein's arguments swapped, which it is
  symmetric in). It says the tests are weak, not that the fix is wrong.
  Ranked by (2026-12-09): among passing fixes, one that leaves a name set
  and never read goes after one that doesn't, the no-model stages' and the
  model's runs alike, before how many runs agree. Only that half ranks:
  the other passing changes to a line take up to LOOSE test runs a fix, so
  they are looked for in the fix shown alone.
  A model's fix is looked at too, after the trim, and a name a fix adds
  and never reads is said as well. On the 15 QuixBugs the 3B fixed by model
  before (2026-12-09, all 15 fixed again, 2 as they were): `loose` spoke on
  3 (find_in_sorted, get_factors, lcs_length), each an edge the tests don't
  reach (`start + 1` for `mid + 1` still finds it, slower; `n >= 1` for
  `n > 1`; a table one row larger).
- **A try that failed isn't run again (2026-12-11).** The 7B's sittings
  re-ran the same code fixes on the same code: a model that flips a line
  back and forth (lis between `ends = [0]` and `ends = [-1]`, detect_cycle
  between two `if` lines) puts the file back as it was, and each mend then
  tried every fix again. Of the 1216 code tries in those sittings' mends,
  644 were a try list the sitting had already run. fix now keeps, on the
  seat, each try that failed by what decides it (the file with the try in
  place, the rest of the repository's Python files, the tests asked and
  what failed before) and says `again N that failed before...` in place of
  running them; a model's run that gives code tried before isn't run
  either. Not kept while the tests hang.
- **A model flipping a line is caught (2026-12-11).** An edit that puts a
  file back as an earlier edit in the task left it, with tests failing, is
  said to the model the first time (`back`, "don't go back to either") and
  ends the task the second, the tests handed to fix. Read from the 7B's
  sittings by their diffs (an edit the reverse of an earlier failing one),
  11 of 38 flipped; 7 flipped twice or more and would now end sooner (lis
  at its 4th edit of 7, hanoi its 5th of 8, detect_cycle, kheapsort,
  pascal, reverse_linked_list and topological_ordering their 3rd); 6 of
  those were handed to fix anyway, and topological_ordering killed the
  server. Run on the model (2026-12-12, the 7B, those 7 again): being
  told mostly ends it sooner, it doesn't turn it. 3 flipped this time
  (kheapsort, lis, topological_ordering) and were told; lis and
  topological_ordering put the file back again at the very next edit,
  kheapsort made five new edits first and then went back. All three were
  handed to fix, which fixed none. hanoi passed in 5 steps without
  flipping, pascal was fixed by fix, and topological_ordering no longer
  killed the server. Two others (detect_cycle, reverse_linked_list)
  edited the test file the task says not to change. Since then the seat
  refuses an edit or write to a file the task says not to change.
- **A loop still costs minutes.** After the first try ends, a try's limit
  is ten times the slowest (at least 5 seconds), but the first run of a
  test that loops waits 120 seconds, and suspects runs the looping tests
  again with a 300-second limit of its own: bitcount and sqrt each took
  about ten minutes, most of it there. Since 2026-12-11 suspects isn't
  asked once the tests hang (its run waits for every test to end, so it
  could only time out): code-only, bitcount 607s to 282s, sqrt 595s to
  294s. What is left is the first run's 120 seconds, hook-checks' own
  limit, and the 30 of the run that finds where it is stuck.
- **The trim undoes whole pieces.** A model's rewrite the tests need all of
  (get_factors, lcs_length) stays a rewrite. Seen on real fixes
  (2026-12-09, the 3B, 15 QuixBugs): it took something out of 11, and the
  3B's shortest_paths came down to QuixBugs' own one-line fix, its
  negative-cycle check undone. A line that only sets a name nothing reads
  is now taken out too: lcs_length's rewrite lost its `end_index`, twice
  set and never read, but is still a rewrite.
  A fix that, trimmed, still changes more than three lines is asked for
  once more as the least change to the code as it was (`least`), and shown
  in its place when it changes fewer and passes. On the 3B's 15 (the same
  15 fixed, 2 as they were): asked 3 times; lcs_length came from 11 lines
  to 9, still a rewrite, and get_factors' and shortest_paths' answers
  weren't smaller. A small model given its own passing rewrite mostly
  writes it again; QuixBugs' one-line fix to lcs_length (`dp[i - 1, j -
  1]`) wasn't found. A fix-book shape learned from a fix you allowed may
  do better; it isn't measured.
  The 7B coder on the same 15 (2026-12-10): 14 fixed (1 back to the code
  as it was), wrap not; 49 model calls. The trim took something out of 7 (4 of 5
  changes from breadth_first_search, 2 of 3 from detect_cycle and to_base,
  a comment from kheapsort). `least` was asked 4 times and made 1 smaller:
  lcs_length from 6 lines to 3, which passes; depth_first_search (5),
  get_factors (8) and shortest_paths (4) stayed rewrites. `loose` spoke on
  3, the 3B's edges again but shortest_paths' `<` for `<=` in place of
  lcs_length's.
- **Two QuixBugs results, looked into (2026-12-11).** depth_first_search:
  both runs try search_from first and no one-statement change fixes it;
  code-only then goes up to depth_first_search and keeps the wrong
  `search_from(goalnode)`, while the full run asks the model on
  search_from before going up, and the 3B's `nodesvisited.add(node)` is
  QuixBugs' own fix. So the model's is the right one, not a mislabel.
  shortest_path_lengths: both runs keep the same row first, a one-statement
  change that writes `length_by_edge[i, j]` in place of
  `length_by_path[i, j]`, passing one test and leaving 3 failing. It is
  wrong: it writes into the caller's own dict, and passes that one test
  only because the test reads it back. Code-only stops there, not fixed;
  the full run's model then rewrites the loop (the right Floyd step, `[k,
  j]`), and plant.py called it a statement change because it credited the
  first row kept. It now credits the last (`credit`). Open: a row that
  leaves tests failing is kept on the strength of one passing, and this
  one was wrong.

## `suggest`

- **Shaped in both tiers (2026-12-09).** The model loaded inside rat is
  asked as a server's is, for an answer and the passages it cites, by
  llama.cpp's grammar, and held to them by sentence-check (`--checked`,
  always). On a box holding a recipe, qwen0.5b and coder1.5b each answered
  "lard [1]" and "40 minutes [1]"; the second was struck until
  sentence-check read "forty" in the passage as 40 (Willow 935251fd).
- **Two questions, two models.** That's a check that it runs, not a
  measure; the describe-read study is where the small models are measured.

## Benchmarks

- **They are small.** 40 QuixBugs bugs and plants rat made itself. Real
  bugs in real projects (SWE-bench Lite or the like) would be the honest
  next measure.
- **QuixBugs' builder is in rat (2026-12-11): `quixbugs.py`.** It makes
  the same 40 plants, modules and tests as the scratch-folder one did (the
  rows' own `test1()` calls at the top left out, as before), each module
  passing its tests and each plant failing them, but a module now ends in
  a newline, so a fix can read "as they were". The runs above were made
  before that, so none of them reads as it was.

## Someone else's first run

- **`first` (2026-12-11): one command from a folder to a first answer.**
  It lays a box over the folder once (under `RAT_HOME`, `~/.rat`, key
  beside it), lists the servers running here, and asks the first model the
  first running server offers (or `--model`), or shows the passages when
  none runs. From a folder of one note to a cited answer waiting on the
  seal: 9 seconds with Qwen2.5 3B Instruct on llama-cpp-python. Still before
  it: getting rat and Willow (the packaging) and a model server running,
  which rat doesn't do. llama-cpp-python's server says no window, and the
  answer came with a line about `--ctx`; since Willow's model-window 0.1.0
  (2026-12-11, pinned) it is read from the server's own refusal of a chat
  longer than any window here (131072 words, refused in about half a second,
  naming the window), sent only to a server whose /openapi.json says it is
  llama-cpp-python, and the line is gone.
- **The owner's own notes, asked as a user would (2026-12-19).** `first`
  on Ollama, over the owner's real folder of notes, two questions. Not a
  measure: what a first user meets.
  - "when did the key move into an account of its own": gemma3:4b came back
    "unreachable (HTTPError)", though the server was up. Ollama had said
    500, "prediction aborted, token repeat limit reached", under the
    answer's JSON schema; openai-compatible read any HTTP error as
    unreachable. Willow #464 says it as refused, with the status and the
    server's own reason; rat gets it at its next pin. qwen3:4b answered
    "during setup [1] [1]", struck. Neither could have answered: none of
    the 3 passages served held the date, asked either way it was worded.
    Three is the kernel's `TOP`, the owner's to change, after the privacy
    batch.
  - "what does the seal page button say now": qwen2.5-coder:7b answered
    "switch it [3]" in 48.6 seconds (574 prompt tokens), and the check
    passed it. Every word is in passage 3, which is about another page's
    button; the page asked about says "Sign", which wasn't served. The
    check strikes a word no passage holds; it can't see a passage's own
    words answering another question. `first` now prints each passage an
    answer cites under it, whole, where it is from, so the person sees it
    before they seal. Open, the owner's question: what should happen when
    an answer comes from the wrong passage. A rule on the words the
    question and the passage share is ruled out: it would strike "Sign" too.
  - "switch it" was asked twice, before and after the cited passages, and
    each filed a proposal; both wait in rat's own box under `RAT_HOME`,
    not the owner's record. Declining them is the owner's.
