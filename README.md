# Claude Chatbot

A chat web app with streaming responses, powered by Claude (`claude-opus-5-5`).

- **Backend:** FastAPI. `POST /api/chat` streams the reply as Server-Sent Events.
- **Frontend:** plain HTML/CSS/JS with Markdown rendering. Chat history is kept in the browser's localStorage.
- **Stateless:** the browser sends the conversation with each request, so you can run as many server copies as you like.
- **Refusal fallback:** if a safety classifier declines a request, the API retries it on a fallback model (`fallbacks: "default"`). Remove the `betas` and `fallbacks` arguments in `app/main.py` to turn this off.

## Run locally

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
export ANTHROPIC_API_KEY=sk-ant-...   # from https://platform.claude.com
uvicorn app.main:app --reload
```

Open http://localhost:8000.

Run the tests (they don't call the API):

```bash
pytest -q
```

## Run with Docker

```bash
cp .env.example .env   # then put your real key in .env
docker compose up --build
```

## Deploy

The image listens on `$PORT` (default 8000) and has a health check at `/healthz`. On every platform, set `ANTHROPIC_API_KEY` as a **secret**. Never commit it.

| Platform | How |
|---|---|
| **Google Cloud Run** | `gcloud run deploy claude-chatbot --source . --region us-central1 --allow-unauthenticated --set-secrets ANTHROPIC_API_KEY=anthropic-key:latest` |
| **Render** | New Web Service, connect the repo, pick runtime "Docker", add the env var |
| **Railway** | `railway up`, then add the variable in the dashboard |
| **Fly.io** | `fly launch` (it detects the Dockerfile), then `fly secrets set ANTHROPIC_API_KEY=...` and `fly deploy` |
| **Any VM** | `docker compose up -d --build` behind a reverse proxy (nginx/Caddy) for HTTPS |

Using a reverse proxy? Turn off response buffering for `/api/chat` so tokens stream as they arrive. The app already sends `X-Accel-Buffering: no` for nginx.

## Configuration (environment variables)

| Variable | Default | Notes |
|---|---|---|
| `ANTHROPIC_API_KEY` | required | Your API key |
| `CLAUDE_MODEL` | `claude-opus-5-5` | e.g. `claude-sonnet-5-5` or `claude-haiku-5-5` to cut cost |
| `CLAUDE_EFFORT` | `medium` | `low` is faster and cheaper for casual chat; `high` for harder questions |
| `CLAUDE_MAX_TOKENS` | `64000` | Maximum reply length |
| `SYSTEM_PROMPT` | friendly assistant | The bot's persona and rules |
| `MAX_HISTORY_MESSAGES` | `100` | How many past messages are sent each turn |

## Before going public

The app has no login or rate limiting, so anyone who has the URL can spend your API credits. Before sharing it, add authentication (for example Cloud Run IAM, or OAuth through a proxy) and per-user limits, and set a spend limit in the Claude Console.

## Project layout

```
app/main.py          FastAPI app: SSE streaming endpoint, health check
app/static/          index.html, app.js, style.css, vendor/ (marked, DOMPurify)
tests/test_app.py    Endpoint tests with the Claude client mocked
Dockerfile           Production image (non-root, $PORT aware)
docker-compose.yml   Local container run using .env
```
