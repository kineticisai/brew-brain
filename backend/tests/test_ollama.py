"""The Ollama model adapter, against a stand-in for the Ollama server."""

import json
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient

from brewbrain.app import create_app
from composed import reply


@pytest.fixture
def ollama():
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            received.append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"response": reply().reply}).encode())

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", received
    server.shutdown()


def post(settings, **changes):
    app = create_app(replace(settings, model="ollama", **changes))
    return TestClient(app).post("/api/brew", json={"request": "a beer with pine"}).json()


def test_the_configured_model_receives_only_the_target_profile(settings, ollama):
    url, received = ollama

    body = post(settings, ollama_url=url, model_name="my-fine-tune")

    [(path, sent)] = received
    assert (path, sent["model"]) == ("/api/generate", "my-fine-tune")
    assert sent["prompt"] == body["target_profile"]
    assert "system" not in sent
    assert body["recipe"]["og"] == 1.050


def test_the_fine_tuned_model_is_the_default_and_stays_loaded(settings, ollama):
    url, received = ollama

    post(settings, ollama_url=url)

    [(_, sent)] = received
    assert sent["model"] == "brewbrain-qwen3-8b"
    assert sent["keep_alive"] == "30m"
    assert sent["options"]["temperature"] == 0


def test_a_missing_model_says_so(settings):
    class Missing(BaseHTTPRequestHandler):
        def do_POST(self):
            reply = b'{"error":"model not found"}'
            self.send_response(404)
            self.send_header("Content-Length", str(len(reply)))
            self.end_headers()
            self.wfile.write(reply)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Missing)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        body = post(settings, ollama_url=f"http://127.0.0.1:{server.server_port}")
    finally:
        server.shutdown()

    assert body["recipe"] is None
    assert "no model called brewbrain-qwen3-8b" in body["error"]
    assert "CLAUDE.md" in body["error"]


def test_an_unreachable_model_is_a_clear_error_with_the_candidates(settings):
    body = post(settings, ollama_url="http://127.0.0.1:1")

    assert body["recipe"] is None
    assert "Could not reach Ollama" in body["error"]
    assert body["candidates"]["styles"]
