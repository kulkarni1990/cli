import json
from contextlib import asynccontextmanager
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app import main


class FakeStream:
    def __init__(self, chunks, stop_reason="end_turn"):
        self.chunks, self.stop_reason = chunks, stop_reason

    @property
    async def text_stream(self):
        for c in self.chunks:
            yield c

    async def get_final_message(self):
        return SimpleNamespace(stop_reason=self.stop_reason, model=main.MODEL)


def patch_stream(monkeypatch, fake, captured):
    @asynccontextmanager
    async def stream(**kwargs):
        captured.update(kwargs)
        yield fake

    monkeypatch.setattr(main.client.beta.messages, "stream", stream)


def events(resp):
    return [json.loads(line[6:]) for line in resp.text.split("\n\n") if line.startswith("data: ")]


def test_streams_text(monkeypatch):
    captured = {}
    patch_stream(monkeypatch, FakeStream(["Hel", "lo!"]), captured)
    resp = TestClient(main.app).post("/api/chat", json={"messages": [{"role": "user", "content": "hi"}]})
    evts = events(resp)
    assert "".join(e["text"] for e in evts if e["type"] == "text") == "Hello!"
    assert evts[-1]["type"] == "done"
    assert captured["model"] == "claude-opus-5-5"
    assert captured["messages"] == [{"role": "user", "content": "hi"}]


def test_refusal_reports_error(monkeypatch):
    patch_stream(monkeypatch, FakeStream([], stop_reason="refusal"), {})
    resp = TestClient(main.app).post("/api/chat", json={"messages": [{"role": "user", "content": "x"}]})
    assert events(resp)[-1]["type"] == "error"


def test_rejects_trailing_assistant():
    resp = TestClient(main.app).post(
        "/api/chat",
        json={"messages": [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]},
    )
    assert events(resp)[0]["type"] == "error"


def test_validation_and_pages():
    c = TestClient(main.app)
    assert c.post("/api/chat", json={"messages": []}).status_code == 422
    assert c.get("/healthz").json()["status"] == "ok"
    assert "Claude Chatbot" in c.get("/").text
