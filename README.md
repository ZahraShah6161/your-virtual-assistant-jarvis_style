# Assistant

Voice-first assistant for professionals. This repository is the PR 1 skeleton: a Next.js web app and a FastAPI service with a health check.

## Prerequisites

- Node.js 22
- Python 3.12
- [uv](https://docs.astral.sh/uv/getting-started/installation/)

## Run the API

From `api/`:

```bash
uv sync
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Health check: http://127.0.0.1:8000/health

`api/.env.example` lists optional settings. Export them in the shell before starting uvicorn. With no overrides, the API allows the local web app at `http://localhost:3000` and `http://127.0.0.1:3000`.

## Run the web app

In a second terminal, from `web/`:

```bash
npm ci
npm run dev
```

Open http://localhost:3000. The page polls `GET /health` and shows whether the API is connected.

Copy `web/.env.example` to `web/.env.local` to point the page at a different API origin. Only `.env.example` files are committed.

## Checks

API, from `api/`:

```bash
uv run ruff check .
uv run mypy
uv run pytest
```

Web, from `web/`:

```bash
npm run lint
npm run typecheck
npm test
```

GitHub Actions runs these checks on pull requests.
