"""FastAPI chatbot backend: LangChain + Claude, streamed to the browser over SSE."""

import json
import logging
import os
from collections import OrderedDict
from pathlib import Path

import anthropic
from fastapi import FastAPI, Path as PathParam
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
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
MAX_SESSIONS = int(os.getenv("MAX_SESSIONS", "1000"))
SESSION_ID = r"^[A-Za-z0-9-]{8,64}$"

STATIC_DIR = Path(__file__).parent / "static"

app = FastAPI(title="Claude Chatbot")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# --- LangChain pipeline: prompt template -> Claude -------------------------
llm = ChatAnthropic(
    model=MODEL,
    max_tokens=MAX_TOKENS,
    streaming=True,
    thinking={"type": "adaptive"},
    output_config={"effort": EFFORT},
    # If a safety classifier declines, the API retries on a fallback model
    # inside the same stream.
    betas=["server-side-fallback-2026-07-01"],
    model_kwargs={"fallbacks": "default"},
    # API key is read from ANTHROPIC_API_KEY.
)

prompt = ChatPromptTemplate.from_messages(
    [
        SystemMessage(content=SYSTEM_PROMPT),  # literal, so braces in it are safe
        MessagesPlaceholder("history"),
        MessagesPlaceholder("input"),
    ]
)

chain = prompt | llm

# --- Conversation memory ---------------------------------------------------
# One list of LangChain messages per browser session, kept in this process.
# Run a single replica (or swap in a Redis/Postgres history) to keep memory
# consistent across restarts and replicas.
_sessions: "OrderedDict[str, list[BaseMessage]]" = OrderedDict()


def get_history(session_id: str) -> list[BaseMessage]:
    history = _sessions.get(session_id)
    if history is None:
        history = []
        _sessions[session_id] = history
        while len(_sessions) > MAX_SESSIONS:
            _sessions.popitem(last=False)  # evict least recently used
    _sessions.move_to_end(session_id)
    return history


# --- API -------------------------------------------------------------------
class ChatRequest(BaseModel):
    session_id: str = Field(pattern=SESSION_ID)
    message: str = Field(min_length=1, max_length=100_000)


def sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


async def stream_reply(session_id: str, message: str):
    """Yield SSE events: {"type": "text"|"done"|"error", ...}."""
    history = get_history(session_id)
    past = history[-MAX_HISTORY_MESSAGES:]
    user_msg = HumanMessage(content=message)

    reply = ""
    final = None
    try:
        async for chunk in chain.astream({"history": past, "input": [user_msg]}):
            final = chunk if final is None else final + chunk
            if chunk.text:
                reply += chunk.text
                yield sse({"type": "text", "text": chunk.text})

        stop_reason = (final.response_metadata or {}).get("stop_reason") if final else None
        if stop_reason == "refusal":
            yield sse({"type": "error", "message": "The model declined to answer this request."})
            return
        if not reply:
            yield sse({"type": "error", "message": "The model returned an empty reply."})
            return

        # Store text only: a clean, valid history to send on the next turn.
        history.extend([user_msg, AIMessage(content=reply)])
        yield sse({"type": "done", "stop_reason": stop_reason})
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
    except Exception:
        log.exception("Unexpected error")
        yield sse({"type": "error", "message": "Unexpected server error."})


@app.post("/api/chat")
async def chat(req: ChatRequest):
    return StreamingResponse(
        stream_reply(req.session_id, req.message),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/history/{session_id}")
async def read_history(session_id: str = PathParam(pattern=SESSION_ID)):
    history = _sessions.get(session_id)
    if history is None:
        return []
    return [
        {"role": "user" if m.type == "human" else "assistant", "content": m.text}
        for m in history
    ]


@app.delete("/api/history/{session_id}")
async def clear_history(session_id: str = PathParam(pattern=SESSION_ID)):
    _sessions.pop(session_id, None)
    return {"cleared": True}


@app.get("/healthz")
async def healthz():
    return {"status": "ok", "model": MODEL}


@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")
