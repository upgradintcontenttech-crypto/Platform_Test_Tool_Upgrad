# AI Platform Text Generator

Turns a video transcript into the platform text that wraps around it — hook,
connector, topic introduction, video placeholder, video summary and closing
transition — reviewable, editable, and exportable as a Word document.

Bring-your-own-credentials: users supply their own OpenRouter and TinyFish keys
through the UI. Nothing is stored server-side.

---

## Quick start

**Backend**

```bash
python -m venv .venv && .venv/Scripts/activate && pip install -r backend/requirements.txt
```

```bash
cd backend && python -m uvicorn app.main:app --reload --port 8000
```

**Frontend** (dev server proxies `/api` to port 8000)

```bash
cd frontend && npm install && npm run dev
```

For a single-service run, build the frontend into the backend's static directory
and serve everything from FastAPI:

```bash
cd frontend && npm run build && cd ../backend && python -m uvicorn app.main:app --port 8000
```

**Tests** (offline — no network, no credentials)

```bash
cd backend && python tests/test_smoke.py
```

---

## Credentials

Both are required before generation is enabled.

| Provider | Where to get it | Used for |
| --- | --- | --- |
| OpenRouter | [openrouter.ai/keys](https://openrouter.ai/keys) | Content generation and tool calling |
| TinyFish | [agent.tinyfish.ai/api-keys](https://agent.tinyfish.ai/api-keys) | Optional hook research (Search + Fetch) |

Credentials are sent per request, held in memory for that request only, and
scrubbed from every log line and error message. They are never written to disk,
a database, an exported document, or a Render environment variable.

---

## Configuration

All application-owned, set as Render environment variables. None of these hold
user credentials.

| Variable | Default | Notes |
| --- | --- | --- |
| `OPENROUTER_MODEL` | `openai/gpt-5.6-luna` | Change if OpenRouter's slug differs from the PRD name |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | |
| `OPENROUTER_TIMEOUT` | `180` | Seconds |
| `OPENROUTER_TEMPERATURE` | `0.8` | Analysis and repair steps override this downward |
| `TINYFISH_SEARCH_URL` | `https://api.search.tinyfish.ai` | `GET`, `X-API-Key` header |
| `TINYFISH_FETCH_URL` | `https://api.fetch.tinyfish.ai` | `POST`, `X-API-Key` header |
| `TINYFISH_TIMEOUT` | `45` | Seconds |
| `MAX_TRANSCRIPT_CHARS` | `200000` | |
| `MAX_UPLOAD_BYTES` | `10485760` | Transcript uploads |
| `MAX_IMAGE_BYTES` | `8388608` | |
| `CORS_ORIGINS` | `*` | Comma-separated when locking down |
| `LOG_LEVEL` | `INFO` | |

---

## How generation works

```
transcript
   ↓  POST /api/transcript/analyse
structured analysis  (main topic, key concepts, tensions, misconceptions, hook directions)
   ↓  POST /api/hooks/generate
draft hooks + proposed searches
   ↳ TinyFish Search → Fetch → extracted source material   (always runs)
three scored hook candidates, upgraded where research beat the draft
   ↓  POST /api/content/generate
connector, topic introduction, video summary, closing transition
   ↓  validation layer → one automatic repair attempt if it fails
   ↓  POST /api/export/docx
.docx with no internal section headings
```

**Hook scoring** uses the PRD's weighting — relevance 25, curiosity 20,
originality 15, connector potential 15, clarity 10, accuracy 10, spoiler control
5. The backend recomputes the weighted total from the per-criterion scores rather
than trusting the model's arithmetic, and recommends the highest scorer.

**Hooks are generated in two passes.** Research is not left to the model's
discretion — the search always runs:

1. **Draft.** The model first names the subject in one sentence — at the level of
   the idea, not the video's examples — then writes four hook angles *about that
   subject*, and proposes 2–3 searches that could beat them. It self-flags any
   draft that leans on the transcript, and flagged drafts are dropped before the
   next pass.
2. **Search.** Those queries run concurrently through TinyFish. Failures are
   non-fatal — they surface as a warning and the flow continues.
3. **Finalise.** The model gets its own drafts plus the source material and
   rebuilds the three candidates, upgrading a draft only where the research is
   genuinely more interesting. It is explicitly told not to force a source in
   just because one came back.

The bar: a surprising fact, a relatable question, or a compelling idea that
creates curiosity immediately — beginner-readable, with enough substance for a
graduate-level reader, in 10–30 words. The prompt carries an explicit list of
boring patterns to avoid (throat-clearing openers, announcing the topic, vague
stakes), and validation flags stock openers and anything over 45 words.

**The hook sells the subject; it does not recap the video.** The transcript tells
the model *what* the subject is, but its worked examples, figures, analogies and
phrasing are treated as off-limits — they belong to the video and should still
land when the reader gets there. The test the prompt applies: *could someone who
knows this topic well, but has never seen this video, have written this hook?*
Enforced downstream too — validation errors when a hook shares a six-word run
with the transcript, and warns when it reuses one of the transcript's figures
(spelled-out numbers are normalised, so "five percent" matches "5%").

**Research grounding.** A hook may only carry a quote, statistic or factual claim
if a result supplied a valid source URL — enforced in the prompt, again when
parsing candidates (a source without an `http(s)` URL is dropped), and again in
validation.

**The video summary is one continuous passage.** The opening runs into the
bullets on a lead-in, the bullets continue that sentence, and the closing picks
the thread back up mid-thought. The three parts stay separate fields so they can
be edited and regenerated individually, but they compose into a single piece —
prose, bullets, prose — rather than three stacked blocks. Validation flags an
opening that closes itself off, a closing that restarts with "In summary", and a
closing that merely repeats the opening.

---

## Validation layer

Checked on every generation; failures get one automatic repair attempt, after
which the content is shown with a warning rather than blocked.

Second-person language · prohibited "session" terminology · hook length (10–30
words) · stock throat-clearing openers · hook independence from the transcript's
examples and figures · hook source availability · quote
accuracy · connector sentence count (2–3) · introduction spoiler risk ·
hook/introduction repetition · summary opening wording · summary cohesion
(lead-in, no restart, no self-repetition) · takeaway count (3–5) ·
paragraph-and-bullet balance · transcript grounding · closing availability and
next-topic sentence · required fields.

---

## API

| Endpoint | Purpose |
| --- | --- |
| `POST /api/credentials/validate` | Checks both providers in parallel |
| `POST /api/transcript/upload` | `.txt` `.docx` `.md` `.vtt` `.srt` → cleaned text |
| `POST /api/transcript/analyse` | Structured transcript analysis |
| `POST /api/hooks/generate` | Three scored candidates, optional research |
| `POST /api/hooks/research` | Direct research call |
| `POST /api/content/generate` | Remaining sections + validation |
| `POST /api/content/regenerate-section` | Regenerate / shorten / improve one section |
| `POST /api/export/docx` | Word export |
| `GET /health` | Render health check |

Interactive docs at `/api/docs`.

---

## Deployment

Render web service, Docker runtime, stateless, health check at `/health`.
`render.yaml` is a blueprint — connect the repo in Render and it picks it up.

Configured for the **Free** plan. Two consequences worth knowing:

- The service spins down after roughly 15 minutes idle and takes about a minute
  to wake. The first request after a quiet period will feel broken; it is not.
  Change `plan` to `starter` in `render.yaml` to keep it warm.
- Render's proxy closes long-running requests. Hook generation makes two model
  calls plus concurrent searches, so a slow run can be cut off at the proxy
  before `OPENROUTER_TIMEOUT` (180s) fires. If you see gateway errors on
  generation rather than a clean in-app message, lower `OPENROUTER_TIMEOUT` so
  the app fails first with something actionable.

**User credentials must never be set as Render environment variables.** They are
supplied per request through the UI and held in memory only.

```bash
docker build -t platform-text-generator . && docker run -p 8000:8000 platform-text-generator
```

The multi-stage build compiles the React app in Node 20 and copies the static
bundle into the Python image, so one service serves both.

---

## Project layout

```
backend/
  app/
    main.py              FastAPI app, error handlers, static serving
    config.py            Environment configuration (no user credentials)
    models.py            Pydantic schemas for the full AI output contract
    prompts.py           All prompt construction and content rules
    errors.py            Typed errors + credential redaction
    logging_filters.py   Last-line-of-defence log scrubbing
    routers/             One module per endpoint group
    services/
      openrouter.py      Chat completions with tool calling
      tinyfish.py        Search + Fetch research client
      transcript.py      Upload parsing and cleaning
      generation.py      Analysis → hooks → content → repair
      validation.py      Section 16 checks
      docx_export.py     python-docx rendering
  tests/test_smoke.py    Offline checks
frontend/src/
  App.jsx                Flow orchestration, undo history
  api.js                 Fetch client
  components/            Credentials, input, hook cards, editor
```

---

## Notes and limitations

- The OpenRouter model slug is set by `OPENROUTER_MODEL`. If OpenRouter names
  the model differently, change that variable rather than the code — a wrong
  slug surfaces as a clear "model not recognised" error.
- Transcript grounding is a lexical-overlap heuristic, not semantic. It reliably
  catches a summary about the wrong subject; it will not catch a subtly wrong
  claim that reuses the transcript's vocabulary. Human review still matters.
- Image support is placement and rendering only. The MVP does not generate
  images.
- Refreshing the page clears credentials by design.
