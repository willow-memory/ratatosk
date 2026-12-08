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
  now, and since 2026-12-08 `repin` refuses a pin missing an add-on a
  pinned file reaches by `parents[1] / "NAME"` (or `parent.parent`),
  naming each to `--add`. That found two more: osier's pin missed
  `privacy` (share and openai-compatible load it) and the provider's
  missed `renewals` (coming-up loads it); both are pinned now, on their
  own branches. A reach written any other way (a name built at run time,
  a card's command) still isn't followed; Willow's cards saying what an
  add-on needs would be the whole answer.
- **The plan (2026-12-08): rat becomes willow-ratatosk on PyPI.** The
  owner's word: archive what is on ratatosk's head now, move rat into it,
  and release. No one but the owner uses the old package, so nothing needs
  keeping for others. The pieces:
  - at build, `bundle` (done); Willow has a LICENSE (Apache 2.0) but no
    NOTICE at the pinned commit; what is left is the packaging itself,
    putting rat and its `willow/` into the wheel;
  - the hashes are still checked before anything runs, since files in
    site-packages can be edited too; seals on hook hashes carry over;
  - `repin` and `follow` become the maintainer's: a user moves Willow by
    upgrading rat;
  - in-process (llama-cpp-python) and layered (AirLLM) as extras; the base
    install is the standard library;
  - the console commands (`ratatosk`, `ratatosk-listen` today) become
    rat's; release-please is already set up there.
- **Run from a read-only site-packages: untried.** A search found no
  pinned file that writes beside itself (`__file__`), but only an install
  test shows it.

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
- **It doesn't use fix's stages.** A test that fails after an edit goes
  straight back to the model. The book, code's own fix, the shapes, the
  one-token and one-statement changes, and the trim could all come first.

## `fix`

- **Python only.** Trails, `edits`, `swaps` and the tests are Python's.
- **Passing isn't right on weak tests.** With no model, 3 of the 12
  QuixBugs it fixed passed the tests without being right
  (depth_first_search, minimum_spanning_tree, next_permutation). A change
  that passes and changes behaviour the failing test never reached could be
  said so, or ranked after one that doesn't.
- **A loop still costs minutes.** After the first try ends, a try's limit
  is ten times the slowest (at least 5 seconds), but the first run of a
  test that loops waits 120 seconds, and suspects runs the looping tests
  again with a 300-second limit of its own: bitcount and sqrt each took
  about ten minutes, most of it there.
- **The trim undoes whole pieces.** A model's rewrite the tests need all of
  (get_factors, lcs_length) stays a rewrite. Cutting at blank lines
  (2026-12-08) is tested, but not yet seen on a real model's fix: the 3B's
  shortest_paths kept its added negative-cycle check before it.
- **Two QuixBugs results not looked into.** depth_first_search was fixed
  with no model alone, yet the full run's log says the model fixed it; and
  shortest_path_lengths was fixed by a one-statement change in the full
  run but not in the code-only one.

## `suggest`

- **The model loaded inside rat isn't shaped.** A server's answer is asked
  for as an answer and its cited passages and held to them by
  sentence-check; Willow's in-process asks its own way.

## Benchmarks

- **They are small.** 40 QuixBugs bugs and plants rat made itself. Real
  bugs in real projects (SWE-bench Lite or the like) would be the honest
  next measure.
- **QuixBugs' builder isn't in rat.** It turns the Hugging Face copy
  (Muennighoff/quixbugs) into a plants dir plant.py runs, and lived only in
  a session's scratch folder. Its files have no final newline and rat
  writes one, so no fix reads "as they were".

## Someone else's first run

- **Nothing yet takes a stranger from install to a first answer.** One
  command, one model, one folder, something working in five minutes.
