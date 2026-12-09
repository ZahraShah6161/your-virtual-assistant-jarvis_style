# Assistant

Voice-first assistant for professionals. The web app signs in with a Supabase email link. The API checks that token, and the database keeps each person's profile private.

## Prerequisites

- Node.js 22
- Python 3.12
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- Docker
- [Supabase CLI](https://supabase.com/docs/guides/local-development/cli/getting-started) 3.5

## Run Supabase

From the repository root:

```bash
supabase start
supabase status
```

`supabase status` prints the local API URL and keys. Copy the API URL into `SUPABASE_URL` for the API, and the URL plus the publishable (anon) key into `web/.env.local`. See the `.env.example` files. Real project keys stay out of git. The local demo keys from `supabase status` are only for this stack.

Mailpit, the local inbox, is at http://127.0.0.1:54324. Open the sign-in message there and follow the link. Use http://localhost:3000 for the app so the link matches the site URL.

## Run the API

From `api/`:

```bash
uv sync
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Health check: http://127.0.0.1:8000/health

`GET /me` needs `Authorization: Bearer` with a Supabase user access token. Export the variables in `api/.env.example` before starting uvicorn. With no `CORS_ORIGINS` override, the API allows the local web app at `http://localhost:3000` and `http://127.0.0.1:3000`.

Set `SUPABASE_JWT_SECRET` only when `supabase status` prints a JWT secret and the access tokens use that shared secret. Tokens signed with the project's asymmetric key are checked against the JWKS at `SUPABASE_URL`.

## Run the web app

In a second terminal, from `web/`:

```bash
npm ci
npm run dev
```

Open http://localhost:3000. Signed-out visitors go to the sign-in page. The emailed link returns to the workspace, which shows the email from `GET /me` and the profile rows that session can read.

Copy `web/.env.example` to `web/.env.local` and fill in the Supabase URL and publishable key. Only `.env.example` files are committed.

## Checks

Start the local Supabase stack before the API tests. From `api/`:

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

GitHub Actions runs these checks on pull requests and starts the local Supabase stack for the API tests.
