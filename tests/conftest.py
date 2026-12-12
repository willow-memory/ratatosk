"""What every test of rat shares: Willow's git, a cache of its own, a stand-in
model server on this machine, and a box made by the pinned kernel."""

from __future__ import annotations

import json
import socket
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import willow_pin  # noqa: E402

NOW = ["--now", "2026-12-04T00:00:00Z"]


@pytest.fixture(autouse=True)
def has_willow():
    if not (willow_pin.source() / ".git").exists():
        pytest.skip(f"no Willow git at {willow_pin.source()} (set WILLOW)")


class Server:
    """A stand-in model server on 127.0.0.1: lists `offered`, says `reply`
    (or each of `replies` in turn, while there are any); a model in `fail`
    answers with that HTTP status instead, or "drop" closes the connection
    unanswered. With `schema_refused`, a json_schema response_format is
    refused by name, as llama-cpp-python's server does."""

    def __init__(self, offered=("gemma3:4b", "qwen3:8b")):
        self.reply, self.sent, self.fail = "Lard, not butter [1].", [], {}
        self.replies: list[str] = []
        self.schema_refused = False
        self.n_ctx = 4096  # the window llama.cpp's /props says
        server = self

        class Handler(BaseHTTPRequestHandler):
            def send(self, code: int, body: bytes):
                self.send_response(code)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                if self.path == "/v1/models":
                    doc = {"data": [{"id": m} for m in offered]}
                    return self.send(200, json.dumps(doc).encode())
                if self.path == "/props":
                    doc = {"default_generation_settings": {"n_ctx": server.n_ctx}}
                    return self.send(200, json.dumps(doc).encode())
                self.send(404, b"")

            def do_POST(self):
                n = int(self.headers["Content-Length"])
                asked = json.loads(self.rfile.read(n))
                if self.path != "/v1/chat/completions":
                    return self.send(404, b"")
                server.sent.append(asked)
                fail = server.fail.get(asked.get("model"))
                if fail == "drop":
                    self.close_connection = True
                    self.connection.shutdown(socket.SHUT_RDWR)
                    return
                if fail is not None:
                    return self.send(fail, b"{}")
                fmt = asked.get("response_format") or {}
                if server.schema_refused and fmt.get("type") == "json_schema":
                    return self.send(
                        400,
                        b'{"detail": "response_format: json_schema is not supported"}',
                    )
                said = server.replies.pop(0) if server.replies else server.reply
                doc = {"choices": [{"message": {"content": said}}]}
                self.send(200, json.dumps(doc).encode())

            def log_message(self, *a):
                pass

        self.http = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.http.server_port}/v1"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()


@pytest.fixture
def server():
    s = Server()
    yield s
    s.http.shutdown()


@pytest.fixture
def box(tmp_path):
    """A box over one recipe, made by the pinned kernel, with a key that is
    the test's own, never the person's."""
    pile = tmp_path / "pile"
    pile.mkdir()
    (pile / "recipes.txt").write_text(
        "Biscochitos: lard, not butter, and anise seed.\n"
    )
    b = tmp_path / "box"
    kernel = willow_pin.default_root() / "kernel.py"
    subprocess.run([sys.executable, str(kernel), "init", "--box", str(b), "--pile", str(pile),
                    "--key", str(tmp_path / "key"), *NOW],
                   check=True, capture_output=True)  # fmt: skip
    return b


def rat(*argv) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(ROOT / "runtime.py"), *map(str, argv)],
                          capture_output=True, text=True, encoding="utf-8", cwd=ROOT, check=False)  # fmt: skip


def rows(box: Path) -> list[dict]:
    return [json.loads(x) for x in (box / "record.jsonl").read_text().splitlines()]


def claims(box: Path) -> list[str]:
    subjects = [
        r["subject"] for r in rows(box) if r["kind"] == "proposal" and "subject" in r
    ]
    return [json.loads((box / "proposals" / f"{s[9:]}.json").read_text())["claim"]
            for s in subjects]  # fmt: skip


def gguf(at: Path, name: str | None = "tiny") -> Path:
    """A GGUF file's header and nothing more (version 3, no tensors, the
    architecture and name): what weights-card reads, never a model that
    loads."""
    import struct

    def text(s: str) -> bytes:
        b = s.encode()
        return struct.pack("<Q", len(b)) + b

    kv = [("general.architecture", "llama")] + (
        [("general.name", name)] if name else []
    )
    body = b"GGUF" + struct.pack("<IQQ", 3, 0, len(kv))
    for k, v in kv:
        body += text(k) + struct.pack("<I", 8) + text(v)
    at.write_bytes(body)
    return at
