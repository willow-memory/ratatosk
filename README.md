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

## Set it up

You need Python 3.9 or newer and a Willow git checkout that has the commit
[willow.pin.json](willow.pin.json) names, on any branch, beside this folder
or where `WILLOW` says. rat runs Willow's kernel and the add-ons the pin names, and only as that
commit has them: a copy of it is made from Willow's git and kept there,
and nothing runs when a pinned file differs. `python willow_pin.py follow`
moves the pin to Willow's newest, keeping it only when `check.py` passes.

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

## Check a change

    python check.py

The pin, ruff, and the tests. A test that needs a real model runs when
`RAT_MODEL_URL` and `RAT_MODEL` name one, and says it skipped when not.
