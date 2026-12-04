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
or where `WILLOW` says. rat runs four of Willow's files, and only as that
commit has them: it copies them out of Willow's git into `~/.cache/rat`
(`RAT_CACHE` for elsewhere), and nothing runs when they differ.

    python runtime.py check

Make your box with Willow (its UI, or `kernel.py init`), and run a model
server: Ollama, llama.cpp's `llama-server`, LM Studio or any of the others
Willow's local-model knows.

## Use it

    python runtime.py servers
    python runtime.py window --url http://127.0.0.1:11434/v1 --model gemma3:4b
    python runtime.py ask --box ~/willow-box --model qwen3:8b --model gemma3:4b \
        "what goes in biscochitos"

`--model` more than once is a ladder: a model that is overloaded, rate
limited, too small for the request, timed out or gone steps to the next.
Each verb is a Willow add-on's own: `servers` and `ask` are local-model's,
`window` is model-window's, and their cards say the rest.

## Check a change

    python check.py

The pin, ruff, and the tests. A test that needs a real model runs when
`RAT_MODEL_URL` and `RAT_MODEL` name one, and says it skipped when not.
