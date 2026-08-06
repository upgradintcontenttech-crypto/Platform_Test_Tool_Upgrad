"""FastAPI application entry point.

Serves the built React frontend and the JSON API from one stateless service.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .config import settings
from .errors import AppError, redact
from .logging_filters import install_redaction_filter
from .routers import content, credentials, export, hooks, transcript

install_redaction_filter()
logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="AI Platform Text Generator",
    version=__version__,
    description=(
        "Turns a video transcript into hook, connector, topic introduction, "
        "video summary and closing transition, exportable as a Word document."
    ),
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()] or ["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def no_store_api_responses(request: Request, call_next):
    """API responses may echo user content; keep them out of shared caches."""
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        response.headers["Pragma"] = "no-cache"
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    return response


# --- error handling (section 21) -------------------------------------------


@app.exception_handler(AppError)
async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
    # `exc.message` and `exc.detail` are already scrubbed of credentials.
    logger.info("AppError %s: %s", exc.code, exc.message)
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.message,
            "code": exc.code,
            "detail": exc.detail,
            "recoverable": exc.recoverable,
            "extra": exc.extra,
        },
    )


@app.exception_handler(RequestValidationError)
async def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    fields = sorted({".".join(str(p) for p in e.get("loc", [])[1:]) for e in exc.errors()})
    missing_creds = any(f.startswith("credentials") for f in fields)
    message = (
        "OpenRouter and TinyFish credentials are required."
        if missing_creds
        else f"The request was missing or malformed: {', '.join(f for f in fields if f)}."
    )
    return JSONResponse(
        status_code=422,
        content={
            "error": message,
            "code": "invalid_request",
            "detail": None,
            "recoverable": True,
            "extra": {"fields": fields},
        },
    )


@app.exception_handler(Exception)
async def handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error: %s", type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content={
            "error": "Something went wrong on the server. Your inputs were not lost — try again.",
            "code": "internal_error",
            "detail": redact(type(exc).__name__),
            "recoverable": True,
            "extra": {},
        },
    )


# --- routes -----------------------------------------------------------------

app.include_router(credentials.router)
app.include_router(transcript.router)
app.include_router(hooks.router)
app.include_router(content.router)
app.include_router(export.router)


@app.get("/health", tags=["ops"])
async def health() -> dict[str, object]:
    """Render health check. Reports config only — never credentials."""
    return {
        "status": "ok",
        "version": __version__,
        "model": settings.openrouter_model,
        "tinyfish_configured": bool(settings.tinyfish_search_url),
    }


# --- static frontend --------------------------------------------------------

_STATIC = (Path(__file__).resolve().parent.parent / settings.static_dir).resolve()

if _STATIC.is_dir():
    app.mount("/assets", StaticFiles(directory=_STATIC / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str) -> FileResponse:
        candidate = (_STATIC / full_path).resolve()
        if (
            full_path
            and candidate.is_file()
            and _STATIC in candidate.parents  # no path traversal
        ):
            return FileResponse(candidate)
        return FileResponse(_STATIC / "index.html")

else:  # pragma: no cover - dev convenience

    @app.get("/", include_in_schema=False)
    async def root() -> dict[str, str]:
        return {
            "status": "ok",
            "note": "Frontend build not found. Run the Vite dev server, or build it into backend/static.",
        }
