"""Tests run the real LangChain -> Anthropic SDK path against a local fake
Claude API server, so no API key or network access is needed."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient
from langchain_anthropic import ChatAnthropic

from app import main

SESSION = "test-session-0001"


def sse_events(text_chunks, stop_reason="end_turn"):
    ev = [
        ("message_start", {"type": "message_start", "message": {
            "id": "msg_1", "type": "message", "role": "assistant", "model": main.MODEL,
            "content": [], "stop_reason": None, "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 1}}}),
        # thinking block (empty text, as with the default display: "omitted")
        ("content_block_start", {"type": "content_block_start", "index": 0,
                                 "content_block": {"type": "thinking", "thinking": "", "signature": ""}}),
        ("content_block_delta", {"type": "content_block_delta", "index": 0,
                                 "delta": {"type": "signature_delta", "signature": "sig"}}),
        ("content_block_stop", {"type": "content_block_stop", "index": 0}),
        # a server-side fallback boundary block
        ("content_block_start", {"type": "content_block_start", "index": 1, "content_block": {
            "type": "fallback", "from": {"model": main.MODEL}, "to": {"model": "claude-opus-4-8"}}}),
        ("content_block_stop", {"type": "content_block_stop", "index": 1}),
        ("content_block_start", {"type": "content_block_start", "index": 2,
                                 "content_block": {"type": "text", "text": ""}}),
    ]
    for t in text_chunks:
        ev.append(("content_block_delta", {"type": "content_block_delta", "index": 2,
                                           "delta": {"type": "text_delta", "text": t}}))
    ev += [
        ("content_block_stop", {"type": "content_block_stop", "index": 2}),
        ("message_delta", {"type": "message_delta",
                           "delta": {"stop_reason": stop_reason, "stop_sequence": None},
                           "usage": {"output_tokens": 5}}),
        ("message_stop", {"type": "message_stop"}),
    ]
    return "".join(f"event: {n}\ndata: {json.dumps(d)}\n\n" for n, d in ev).encode()


class FakeClaude:
    def __init__(self):
        self.requests, self.reply, self.stop_reason, self.status = [], ["Hi"], "end_turn", 200
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.requests.append({"body": body, "headers": dict(self.headers)})
                if fake.status != 200:
                    payload = json.dumps({"type": "error", "error": {"type": "authentication_error", "message": "bad key"}}).encode()
                    self.send_response(fake.status)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(payload)))
                    self.end_headers()
                    self.wfile.write(payload)
                    return
                data = sse_events(fake.reply, fake.stop_reason)
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"


@pytest.fixture
def fake(monkeypatch):
    f = FakeClaude()
    llm = ChatAnthropic(**{**main.llm.model_dump(include={
        "model", "max_tokens", "streaming", "thinking", "output_config", "betas", "model_kwargs"}),
        "anthropic_api_url": f.url, "api_key": "test-key", "max_retries": 0})
    monkeypatch.setattr(main, "chain", main.prompt | llm)
    main._sessions.clear()
    yield f
    f.server.shutdown()


def events(resp):
    return [json.loads(line[6:]) for line in resp.text.split("\n\n") if line.startswith("data: ")]


def chat(client, message):
    return events(client.post("/api/chat", json={"session_id": SESSION, "message": message}))


def test_streams_text_and_remembers(fake):
    c = TestClient(main.app)
    fake.reply = ["Hel", "lo!"]
    evts = chat(c, "hi")
    assert "".join(e["text"] for e in evts if e["type"] == "text") == "Hello!"
    assert evts[-1] == {"type": "done", "stop_reason": "end_turn"}

    req = fake.requests[0]
    assert req["body"]["model"] == "claude-opus-5-5"
    assert req["body"]["fallbacks"] == "default"
    assert req["body"]["thinking"] == {"type": "adaptive"}
    assert "server-side-fallback-2026-07-01" in req["headers"].get("anthropic-beta", "")
    assert req["body"]["system"]  # system prompt sent

    # second turn carries the first exchange as text-only memory
    fake.reply = ["Sure"]
    chat(c, "again")
    msgs = fake.requests[1]["body"]["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"]
    assert msgs[1]["content"] in ("Hello!", [{"type": "text", "text": "Hello!"}])

    assert c.get(f"/api/history/{SESSION}").json() == [
        {"role": "user", "content": "hi"}, {"role": "assistant", "content": "Hello!"},
        {"role": "user", "content": "again"}, {"role": "assistant", "content": "Sure"},
    ]
    c.delete(f"/api/history/{SESSION}")
    assert c.get(f"/api/history/{SESSION}").json() == []


def test_refusal_not_stored(fake):
    c = TestClient(main.app)
    fake.reply, fake.stop_reason = [], "refusal"
    assert chat(c, "x")[-1]["type"] == "error"
    assert c.get(f"/api/history/{SESSION}").json() == []


def test_auth_error_reported(fake):
    fake.status = 401
    evts = chat(TestClient(main.app), "hi")
    assert evts[-1]["type"] == "error" and "API_KEY" in evts[-1]["message"]


def test_validation_and_pages():
    c = TestClient(main.app)
    assert c.post("/api/chat", json={"session_id": "bad id!", "message": "x"}).status_code == 422
    assert c.post("/api/chat", json={"session_id": SESSION, "message": ""}).status_code == 422
    assert c.get("/healthz").json()["status"] == "ok"
    assert "Claude Chatbot" in c.get("/").text
