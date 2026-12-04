"""FastAPI chatbot backend that streams Claude responses to the browser over SSE."""

import json
import logging
import os
from pathlib import Path
from typing import Literal

import anthropic
from fastapi import FastAPI
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("chatbot")

MODEL = os.getenv("CLAUDE_MODEL", "claude-opus-5-5")
EFFORT = os.getenv("CLAUDE_EFFORT", "medium")  # low | medium | high | xhigh | max
MAX_TOKENS = int(os.getenv("CLAUDE_MAX_TOKENS", "64000"))
SYSTEM_PROMPT = os.getenv(
    "SYSTEM_PROMPT",
    "You are a helpful, friendly assistant. Answer clearly and concisely, "
    "and use Markdown formatting when it helps readability.",
)
MAX_HISTORY_MESSAGES = int(os.getenv("MAX_HISTORY_MESSAGES", "100"))

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(title="Claude Chatbot")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# Credentials come from the environment (ANTHROPIC_API_KEY in production).
client = anthropic.AsyncAnthropic()


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=100_000)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1)


def sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


async def stream_reply(messages: list[dict]):
    """Yield SSE events: {"type": "text"|"done"|"error", ...}."""
    try:
        async with client.beta.messages.stream(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            system=SYSTEM_PROMPT,
            messages=messages,
            thinking={"type": "adaptive"},
            output_config={"effort": EFFORT},
            # If a safety classifier declines, the API retries on a fallback
            # model inside the same stream.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        ) as stream:
            async for text in stream.text_stream:
                yield sse({"type": "text", "text": text})
            final = await stream.get_final_message()

        if final.stop_reason == "refusal":
            yield sse({"type": "error", "message": "The model declined to answer this request."})
        else:
            yield sse({"type": "done", "stop_reason": final.stop_reason, "model": final.model})
    except anthropic.AuthenticationError:
        log.exception("Authentication failed")
        yield sse({"type": "error", "message": "Server is missing a valid ANTHROPIC_API_KEY."})
    except anthropic.RateLimitError:
        yield sse({"type": "error", "message": "Rate limited. Please wait a moment and retry."})
    except anthropic.APIStatusError as e:
        log.error("API error %s: %s", e.status_code, e.message)
        yield sse({"type": "error", "message": f"API error ({e.status_code}). Please retry."})
    except anthropic.APIConnectionError:
        log.exception("Connection error")
        yield sse({"type": "error", "message": "Could not reach the Claude API."})


@app.post("/api/chat")
async def chat(req: ChatRequest):
    # The browser keeps the conversation (text only) and sends it each turn,
    # so the server is stateless and scales horizontally.
    messages = [m.model_dump() for m in req.messages][-MAX_HISTORY_MESSAGES:]
    while messages and messages[0]["role"] != "user":
        messages.pop(0)
    if not messages or messages[-1]["role"] != "user":
        return StreamingResponse(
            iter([sse({"type": "error", "message": "Last message must be from the user."})]),
            media_type="text/event-stream",
        )
    return StreamingResponse(
        stream_reply(messages),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/healthz")
async def healthz():
    return {"status": "ok", "model": MODEL}


@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")
