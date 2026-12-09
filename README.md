# Assistant

Voice-first assistant for professionals. The web app signs in with a Supabase email link. The API checks that token, and the database keeps each person's profile private. Signed-in people can hold to talk or type. Speech is transcribed, a reply streams back, and Kokoro speaks it on this machine.

## Prerequisites

- Node.js 22
- Python 3.12
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- Docker
- [Supabase CLI](https://supabase.com/docs/guides/local-development/cli/getting-started) 3.5
- A [Groq](https://console.groq.com/) API key for transcription and chat

Kokoro runs locally. Its Python package ships an espeak-ng build, so a system espeak install is not required.

## Run Supabase

From the repository root:

```bash
supabase start
supabase status
```

`supabase status` prints the local API URL and keys. Copy the API URL into `SUPABASE_URL` for the API, and the URL plus the publishable (anon) key into `web/.env.local`. See the `.env.example` files. Real project keys stay out of git. The local demo keys from `supabase status` are only for this stack.

Mailpit, the local inbox, is at http://127.0.0.1:54324. Open the sign-in message there and follow the link. Use http://localhost:3000 for the app so the link matches the site URL.

## Kokoro

Kokoro-82M runs on CPU through `kokoro-onnx`. The int8 weights are about 88 MB, and the voice file is about 27 MB. They are not in git. Download them once:

```bash
uv run --project api python scripts/download_kokoro.py
```

`POST /voice/speak` downloads the same files into `api/models/` on first use if this script has not been run. The voice is `af_heart`.

## Run the API

From `api/`:

```bash
uv sync
export GROQ_API_KEY=your-key
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Health check: http://127.0.0.1:8000/health

`GET /me`, `POST /voice/transcribe`, `POST /chat`, and `POST /voice/speak` need `Authorization: Bearer` with a Supabase user access token. Export the variables in `api/.env.example` before starting uvicorn. With no `CORS_ORIGINS` override, the API allows the local web app at `http://localhost:3000` and `http://127.0.0.1:3000`.

Set `SUPABASE_JWT_SECRET` only when `supabase status` prints a JWT secret and the access tokens use that shared secret. Tokens signed with the project's asymmetric key are checked against the JWKS at `SUPABASE_URL`.

Transcription uses Groq Whisper (`whisper-large-v3-turbo`). Chat uses Groq (`llama-3.3-70b-versatile`) and streams the reply as server-sent events. To point chat at another OpenAI-compatible server, such as Ollama, set `CHAT_BASE_URL` and `CHAT_MODEL`. Transcription stays on `GROQ_BASE_URL` (default `https://api.groq.com/openai/v1`). Ollama ignores the key; set `GROQ_API_KEY` to any non-empty value when chat is the only caller.

`scripts/groq_stub.py` is a local stand-in for those two HTTP calls. It returns a fixed transcript and a fixed reply. It does not transcribe audio or write an answer. Use it only to click through the workspace without a Groq key. Speech is still Kokoro.

```bash
python scripts/groq_stub.py
```

Then start the API with `GROQ_API_KEY=stub-not-a-real-key`, `GROQ_BASE_URL=http://127.0.0.1:8765/v1`, and `CHAT_BASE_URL=http://127.0.0.1:8765/v1`.

## Run the web app

In a second terminal, from `web/`:

```bash
npm ci
npm run dev
```

Open http://localhost:3000. Signed-out visitors go to the sign-in page. The emailed link returns to the workspace. Hold the talk button, or hold Space, to record. Release to send. The page shows the transcript and the streaming reply, draws a live waveform while you record and while the reply plays, and plays the spoken audio. The text box sends a message without the microphone. Space does nothing while that box is focused.

Copy `web/.env.example` to `web/.env.local` and fill in the Supabase URL and publishable key. Only `.env.example` files are committed.

## Real-key round trip

With Supabase and the API already running, and `GROQ_API_KEY` exported for both the API process and this command:

```bash
export GROQ_API_KEY=your-key
uv run --project api python scripts/e2e_voice.py
```

The script creates a throwaway local user (or uses `ACCESS_TOKEN` if you set one), uploads `fixtures/what-can-you-help-me-with.wav`, and prints the transcript, the reply, the spoken WAV path, and the latency of each stage. Set `API_URL` if the API is not on `http://127.0.0.1:8000`.

The fixture is Kokoro saying "What can you help me with today?"

## Checks

Start the local Supabase stack before the API tests. The Kokoro smoke test downloads weights on a cold run and then synthesizes one short phrase. From `api/`:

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

GitHub Actions runs these checks on pull requests, starts the local Supabase stack for the API tests, and caches the Kokoro weights after the first download.
