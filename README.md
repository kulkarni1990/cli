# Claude Chatbot

A chat web app with streaming responses, built with **LangChain** and Claude (`claude-opus-5-5`), and deployed to your **local Docker** with **Terraform**.

- **Backend:** FastAPI + LangChain (`ChatAnthropic`, `ChatPromptTemplate`). `POST /api/chat` streams the reply as Server-Sent Events.
- **Memory:** the server keeps each conversation's history, so Claude remembers earlier messages. The browser stores only a session ID, and the chat comes back when you reload the page.
- **Frontend:** plain HTML/CSS/JS with Markdown rendering and dark mode.
- **Refusal fallback:** if a safety classifier declines a request, the API retries it on a fallback model (`fallbacks: "default"`). To turn this off, remove the `betas` and `model_kwargs` arguments in `app/main.py`.

## Before you start

- Docker Desktop (or Docker Engine), running
- An Anthropic API key from https://platform.claude.com
- For option B: Terraform 1.6 or newer (https://developer.hashicorp.com/terraform/install)

## Option A: Docker Compose (quickest)

```bash
cp .env.example .env   # then put your real key in .env
docker compose up --build
```

Open http://localhost:8000.

## Option B: Terraform on local Docker

Terraform builds the image from this repo, then creates a Docker network and the container.

```bash
cd terraform
export TF_VAR_anthropic_api_key=sk-ant-...   # PowerShell: $env:TF_VAR_anthropic_api_key="sk-ant-..."
terraform init
terraform apply
```

Open the `ui_url` it prints (http://localhost:8000 by default).

- **Update after a code change:** run `terraform apply` again. It notices the change, rebuilds the image and replaces the container.
- **Change settings:** `cp terraform.tfvars.example terraform.tfvars` and edit it, or pass `-var host_port=8080`.
- **Remove everything:** `terraform destroy`.
- **Windows:** set `docker_host = "npipe:////.//pipe//docker_engine"` in `terraform.tfvars`.
- **Mac, if Terraform can't find Docker:** set `docker_host = "unix://$HOME/.docker/run/docker.sock"`, with your real home path written out in full.

> **Security:** the Terraform state file (`terraform/terraform.tfstate`) stores the API key in plain text. Keep it on your machine. It's already in `.gitignore`.

### Terraform variables

| Variable | Default | Notes |
|---|---|---|
| `anthropic_api_key` | required | Set it with `TF_VAR_anthropic_api_key`. Don't put it in a file |
| `host_port` | `8000` | Port on your machine for the UI |
| `claude_model` | `claude-opus-5-5` | e.g. `claude-sonnet-5-5` or `claude-haiku-5-5` to cut cost |
| `claude_effort` | `medium` | `low` is faster and cheaper; `high` for harder questions |
| `claude_max_tokens` | `64000` | Maximum reply length |
| `system_prompt` | app default | The bot's persona and rules |
| `app_name` | `claude-chatbot` | Name for the image, container and network |
| `docker_host` | `unix:///var/run/docker.sock` | Address of the Docker daemon |

## Run without Docker (development)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
export ANTHROPIC_API_KEY=sk-ant-...
uvicorn app.main:app --reload
```

Run the tests. They use a fake Claude server, so they need no key or network:

```bash
ANTHROPIC_API_KEY=test pytest -q
```

## App settings (environment variables)

| Variable | Default |
|---|---|
| `ANTHROPIC_API_KEY` | required |
| `CLAUDE_MODEL` | `claude-opus-5-5` |
| `CLAUDE_EFFORT` | `medium` |
| `CLAUDE_MAX_TOKENS` | `64000` |
| `SYSTEM_PROMPT` | friendly assistant |
| `MAX_HISTORY_MESSAGES` | `100`: past messages sent to Claude each turn |
| `MAX_SESSIONS` | `1000`: conversations kept in memory |

## Good to know

- **Memory is stored inside the container.** Conversations are lost when the container restarts, and you should run only one copy. To keep them, store the message lists in Redis or Postgres instead of `_sessions` in `app/main.py`.
- **Before you share it publicly:** there's no login or rate limiting, so anyone who can reach the URL can spend your API credits. Add authentication and set a spend limit in the Claude Console first.
- **Moving to the cloud later:** the same image runs on Cloud Run, AWS ECS, Azure Container Apps, Render or Fly.io. Set `ANTHROPIC_API_KEY` as a secret there.

## Project layout

```
app/main.py              FastAPI + LangChain chain, SSE streaming, session memory
app/static/              index.html, app.js, style.css, vendor/ (marked, DOMPurify)
tests/test_app.py        Tests against a fake Claude API server
terraform/               Local Docker deployment (image, network, container)
Dockerfile               Production image (non-root, $PORT aware)
docker-compose.yml       Alternative: run with docker compose and .env
```
