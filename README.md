# AI Platform Text Generator

A stateless web app that turns a raw video transcript into a full set of publish-ready platform copy: a hook, a connector, a topic introduction, a video summary (with key takeaways), and a closing transition — optionally grounded with live web research and exportable as a Word (`.docx`) document. Users bring their own OpenRouter and TinyFish API credentials, which are supplied per-request and held only in the browser tab's memory (never persisted server-side).

## Features

- **Transcript ingestion** — paste text or upload a file (`/api/transcript/upload`), with server-side validation and size limits.
- **Transcript analysis** — an LLM pass extracts topic, tone, key points, etc. before any copy is written (`/api/transcript/analyse`, with a `/analyze` US-spelling alias).
- **Hook generation** — generates multiple scored hook candidates (relevance, curiosity, originality, connector potential, clarity, accuracy, spoiler control), lets the user pick/edit one, regenerate a single hook, or regenerate all.
- **Optional live research** — hooks can be grounded in real sources via a TinyFish `research_hook` tool call that the model invokes; searches are capped (max 3 per generation, top 6 sources) and failures degrade gracefully to transcript-only hooks with a warning rather than aborting the request.
- **Full content generation** — once a hook is chosen, generates the connector, topic introduction, video summary (opening/key takeaways/closing) and closing transition in one pass (`/api/content/generate`).
- **Section-level regeneration** — regenerate or rewrite an individual section with custom instructions without redoing the whole piece (`/api/content/regenerate-section`), with client-side undo history.
- **Validation & auto-repair** — generated content is validated against rules (e.g. section 21 in the code's internal spec) and can be auto-repaired; a validation report with pass/fail issues is returned to the UI.
- **Word export** — exports the finished content as a `.docx` file via `python-docx`, with an optional "source" attribution line.
- **Credential validation** — a dedicated endpoint checks both the OpenRouter key and TinyFish key/project id are valid before generation is allowed.
- **Security-conscious defaults** — credential values are redacted from logs and error messages, API responses are marked `no-store`, security headers are set, and the SPA static-file server guards against path traversal.

## Tech Stack

**Backend**
- Python 3.12, [FastAPI](https://fastapi.tiangolo.com/) 0.115 + [Pydantic](https://docs.pydantic.dev/) 2.10
- [Uvicorn](https://www.uvicorn.org/) (standard) ASGI server
- [httpx](https://www.python-httpx.org/) for outbound HTTP calls (OpenRouter, TinyFish)
- [python-docx](https://python-docx.readthedocs.io/) for `.docx` export
- `python-multipart` for file-upload parsing

**Frontend**
- [React 18](https://react.dev/) + [Vite 6](https://vitejs.dev/) (`@vitejs/plugin-react`)
- [Tailwind CSS 3](https://tailwindcss.com/) + PostCSS/Autoprefixer

**External APIs / integrations**
- [OpenRouter](https://openrouter.ai/) chat-completions API (configurable model, default `openai/gpt-5.6-luna`), used with tool-calling for both analysis/generation and to trigger research
- [TinyFish](https://tinyfish.ai/) Search and Fetch APIs (separate hosts, `X-API-Key` auth) for grounding hooks in real sources

**Packaging / deployment**
- Multi-stage `Dockerfile` (Node 20 Alpine build stage → Python 3.12-slim runtime, serving the built SPA as static files from FastAPI)
- `render.yaml` — Render.com Blueprint for a single Docker web service (free plan, `/health` health check)

## Architecture

The backend is a single stateless FastAPI service that both serves the built React SPA and exposes a JSON API. No database is used — user credentials and generated content live only in the browser tab and in-request memory. All AI calls go out to OpenRouter; hook research calls go out to TinyFish.

```mermaid
flowchart TD
    subgraph Browser["Browser (React SPA)"]
        UI_Cred[CredentialsPanel]
        UI_Input[ContentInputPanel]
        UI_Hooks[HookSelection]
        UI_Editor[ContentEditor]
        UI_Preview[ContentPreview]
        ApiClient[api.js fetch client]
    end

    UI_Cred --> ApiClient
    UI_Input --> ApiClient
    UI_Hooks --> ApiClient
    UI_Editor --> ApiClient
    UI_Preview --> ApiClient

    subgraph Backend["FastAPI app (backend/app)"]
        direction TB
        Main[main.py\nCORS, error handlers,\nSPA static file serving]
        R_Cred[routers/credentials.py\nPOST /api/credentials/validate]
        R_Trans[routers/transcript.py\nPOST /api/transcript/upload, /analyse]
        R_Hooks[routers/hooks.py\nPOST /api/hooks/generate, /research]
        R_Content[routers/content.py\nPOST /api/content/generate,\n/regenerate-section]
        R_Export[routers/export.py\nPOST /api/export/docx]

        S_Transcript[services/transcript.py\nvalidation + file extraction]
        S_Generation[services/generation.py\nanalysis -> hooks -> content\n-> validate/repair pipeline]
        S_Validation[services/validation.py\nrule-based content checks]
        S_OpenRouter[services/openrouter.py\nOpenRouter chat client\n+ tool-calling + JSON repair]
        S_TinyFish[services/tinyfish.py\nSearch + Fetch client]
        S_Docx[services/docx_export.py\npython-docx builder]

        Main --> R_Cred & R_Trans & R_Hooks & R_Content & R_Export
        R_Cred --> S_OpenRouter
        R_Cred --> S_TinyFish
        R_Trans --> S_Transcript
        R_Trans --> S_Generation
        R_Hooks --> S_Generation
        R_Content --> S_Generation
        R_Export --> S_Docx
        S_Generation --> S_OpenRouter
        S_Generation -.tool call: research_hook.-> S_TinyFish
        S_Generation --> S_Validation
    end

    ApiClient -- "JSON over HTTPS\n(credentials in request body only)" --> Main

    S_OpenRouter -- "chat/completions" --> OpenRouter[(OpenRouter API\nopenai/gpt-5.6-luna)]
    S_TinyFish -- "GET /search\nPOST /fetch\nX-API-Key" --> TinyFish[(TinyFish Search + Fetch APIs)]
```

**Request flow (typical session):**
1. User enters OpenRouter + TinyFish credentials → `POST /api/credentials/validate` checks both.
2. User pastes/uploads a transcript → `POST /api/transcript/upload` or client-side text → `POST /api/transcript/analyse`.
3. `POST /api/hooks/generate` asks the model for hook candidates; the model may call the `research_hook` tool, which the backend fulfills via `TinyFishClient` (search top hits, fetch page text, feed back as sources).
4. User picks/edits a hook → `POST /api/content/generate` produces the full content set, validated by `services/validation.py` and repaired if needed.
5. User can regenerate individual sections via `POST /api/content/regenerate-section`.
6. `POST /api/export/docx` builds a downloadable Word document from the final content.

## Project Structure

```
.
├── Dockerfile                  # Multi-stage build: Vite frontend -> FastAPI/Python runtime image
├── render.yaml                 # Render.com deployment blueprint (Docker web service)
├── backend/
│   ├── requirements.txt        # Python dependencies
│   ├── healthcheck.py          # Standalone script used by the Docker HEALTHCHECK
│   ├── tests/
│   │   ├── test_smoke.py       # Smoke tests
│   │   └── sample_transcript.txt
│   └── app/
│       ├── main.py             # FastAPI app: middleware, error handlers, SPA static serving
│       ├── config.py           # Settings loaded from env vars (no user credentials here)
│       ├── models.py           # Pydantic request/response schemas
│       ├── prompts.py          # LLM prompt templates for analysis/hooks/content
│       ├── errors.py           # AppError hierarchy + credential redaction helpers
│       ├── logging_filters.py  # Log filter to scrub secrets from log output
│       ├── routers/
│       │   ├── credentials.py  # POST /api/credentials/validate
│       │   ├── transcript.py   # POST /api/transcript/upload, /analyse (+ /analyze alias)
│       │   ├── hooks.py        # POST /api/hooks/generate, /api/hooks/research
│       │   ├── content.py      # POST /api/content/generate, /regenerate-section
│       │   └── export.py       # POST /api/export/docx
│       └── services/
│           ├── transcript.py   # Transcript validation + file text extraction
│           ├── generation.py   # Core pipeline: analyse -> hooks (+research) -> content -> validate/repair
│           ├── validation.py   # Rule-based validation and repair instructions for generated content
│           ├── openrouter.py   # OpenRouter chat-completions client (tool-calling, JSON repair)
│           ├── tinyfish.py     # TinyFish Search/Fetch client for hook research
│           └── docx_export.py  # Builds the exportable .docx from generated content
└── frontend/
    ├── index.html               # Vite entry HTML
    ├── package.json              # npm scripts and dependencies
    ├── vite.config.js            # Vite config (dev build output to backend/static)
    ├── tailwind.config.js / postcss.config.js
    └── src/
        ├── main.jsx               # React root
        ├── App.jsx                # Top-level app state and orchestration
        ├── api.js                 # Fetch-based API client (credentials never persisted client-side)
        ├── index.css              # Tailwind entry styles
        └── components/
            ├── CredentialsPanel.jsx   # OpenRouter/TinyFish credential entry + validation
            ├── ContentInputPanel.jsx  # Transcript input/upload + generation options
            ├── HookSelection.jsx      # Hook candidate display, selection, regeneration
            ├── ContentEditor.jsx      # Editable generated content + section regeneration
            ├── ContentPreview.jsx     # Read-only preview + export controls
            └── ui.jsx                 # Shared small UI primitives (e.g. Banner)
```

## Getting Started

### Prerequisites
- Python 3.12+
- Node.js 20+ (Alpine 20 used in the Docker build)
- An [OpenRouter](https://openrouter.ai/) API key and [TinyFish](https://tinyfish.ai/) API key/project id (obtained by end users at runtime — not needed to run the app itself)

### Backend (FastAPI)
```bash
cd backend
python -m venv .venv
.venv\Scripts\activate        # on Windows; use `source .venv/bin/activate` on macOS/Linux
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Frontend (React + Vite)
```bash
cd frontend
npm install
npm run dev        # Vite dev server (script from package.json)
npm run build       # Production build (writes to backend/static per vite.config.js)
npm run preview     # Preview a production build locally
```
During local development the Vite dev server proxies/serves the SPA separately from the FastAPI API; for a production-like run, build the frontend first so FastAPI can serve it from `backend/static`.

### Docker (full stack, as deployed to Render)
```bash
docker build -t platform-text-generator .
docker run -p 8000:8000 platform-text-generator
```
This runs the two-stage build (`node:20-alpine` builds the frontend, `python:3.12-slim` serves both the API and the built SPA) and exposes the app on port 8000 (`$PORT` is honored at runtime; Render supplies it in production).

### Tests
```bash
cd backend
pytest
```
*(Inferred — `backend/tests/test_smoke.py` exists but no test runner script is declared in the manifests; `pytest` is the standard choice for this stack.)*

## Environment Variables / Configuration

All of these are **application-owned** settings read from the environment (see `backend/app/config.py`); end-user OpenRouter/TinyFish credentials are **never** set via environment variables — they are submitted per-request from the UI and held only in memory for that request.

| Variable | Default | Purpose |
|---|---|---|
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | OpenRouter API base URL |
| `OPENROUTER_MODEL` | `openai/gpt-5.6-luna` | Model slug used for all generation calls |
| `OPENROUTER_TIMEOUT` | `180` | Request timeout (seconds) for OpenRouter calls |
| `OPENROUTER_TEMPERATURE` | `0.8` | Sampling temperature |
| `OPENROUTER_MAX_TOKENS` | `8000` | Max tokens per completion |
| `APP_PUBLIC_URL` | `https://platform-text-generator.local` | Sent as `HTTP-Referer` to OpenRouter for attribution |
| `APP_TITLE` | `AI Platform Text Generator` | App title metadata |
| `TINYFISH_SEARCH_URL` | `https://api.search.tinyfish.ai` | TinyFish Search API host |
| `TINYFISH_FETCH_URL` | `https://api.fetch.tinyfish.ai` | TinyFish Fetch API host |
| `TINYFISH_TIMEOUT` | `45` | Request timeout (seconds) for TinyFish calls |
| `MAX_TRANSCRIPT_CHARS` | `200000` | Max accepted transcript length |
| `MAX_UPLOAD_BYTES` | `10485760` (10 MB) | Max upload file size |
| `MAX_IMAGE_BYTES` | `8388608` (8 MB) | Max image size for the optional image feature |
| `STATIC_DIR` | `static` | Directory the built frontend is served from |
| `CORS_ORIGINS` | `*` | Comma-separated list of allowed CORS origins |
| `LOG_LEVEL` | `INFO` | Logging verbosity |
| `PORT` | `8000` | Port Uvicorn binds to (set by Render at runtime) |

**Per-request (never stored server-side):** OpenRouter API key, TinyFish API key, TinyFish project id — supplied by the end user via the Credentials panel in the UI and sent in each API request body.
