"""A model's reply, read as it is written: whole, cut short, refused, and
past its time."""

from __future__ import annotations

import json
import threading
import time
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
import seat

DONE = b"data: [DONE]\n\n"


def piece(text: str = "", end: str | None = None) -> bytes:
    delta = {"content": text} if text else {}
    doc = {"choices": [{"index": 0, "delta": delta, "finish_reason": end}]}
    return b"data: " + json.dumps(doc).encode() + b"\n\n"


class Writer:
    """A server that writes PIECES, EVERY seconds apart, to whoever asks for
    a stream, and refuses with a 400 whoever asks for the whole at once."""

    def __init__(self, pieces, every=0.0):
        self.written, self.closed, self.streamed = 0, threading.Event(), []
        me = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                asked = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                me.streamed.append(asked["stream"])
                if not asked["stream"]:
                    self.send_response(400)
                    self.end_headers()
                    self.wfile.write(b"the prompt is past the window")
                    return
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.end_headers()
                try:
                    for p in pieces:
                        self.wfile.write(p)
                        self.wfile.flush()
                        me.written += 1
                        time.sleep(every)
                except OSError:
                    me.closed.set()

            def log_message(self, *a):
                pass

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.http.server_port}/v1"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()


@pytest.fixture
def writer():
    made = []

    def make(*a, **k):
        made.append(Writer(*a, **k))
        return made[-1]

    yield make
    for w in made:
        w.http.shutdown()


def test_the_pieces_make_the_reply(writer):
    w = writer([b": ping\n\n", piece("def f"), piece("():"), piece(end="stop"), DONE])
    assert seat.replied(w.url, {}, 5) == "def f():"
    assert w.streamed == [True]


def test_past_its_time_the_line_is_closed_and_the_server_stops(writer):
    w = writer([piece("word ")] * 400, every=0.05)
    began = time.monotonic()
    with pytest.raises(TimeoutError):
        seat.replied(w.url, {}, 0.5)
    assert time.monotonic() - began < 3
    assert w.closed.wait(5), "the server never saw the line close"
    assert w.written < 100


def test_a_server_gone_silent_is_left_at_the_same_time(writer):
    w = writer([piece("word"), DONE], every=4)
    began = time.monotonic()
    with pytest.raises(TimeoutError):
        seat.replied(w.url, {}, 1.5)
    assert time.monotonic() - began < 3


def test_a_reply_cut_in_the_middle_is_no_reply(writer):
    with pytest.raises(ConnectionError):
        seat.replied(writer([piece("def f")]).url, {}, 5)


def test_a_stream_with_nothing_in_it_is_asked_whole_for_the_reason(writer):
    """llama-cpp-python's server, given a prompt past its window: 200 and an
    empty stream; asked whole, a 400 that says so."""
    w = writer([b": ping\n\n"])
    with pytest.raises(urllib.error.HTTPError) as e:
        seat.replied(w.url, {}, 5)
    assert e.value.code == 400
    assert w.streamed == [True, False]


def test_an_error_in_the_stream_is_told(writer):
    w = writer([b'data: {"error": {"message": "out of slots"}}\n\n'])
    with pytest.raises(OSError, match="out of slots"):
        seat.replied(w.url, {}, 5)
