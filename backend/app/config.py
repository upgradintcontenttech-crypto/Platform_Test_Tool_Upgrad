"""Application-owned configuration.

Everything here comes from Render environment variables. User-provided
credentials (OpenRouter key, TinyFish credentials) are NEVER read from or
written to this module — they arrive per-request and live only in memory for
the duration of that request.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str) -> str:
    value = os.getenv(name, "").strip()
    return value or default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, "").strip() or default)
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "").strip() or default)
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    # --- OpenRouter -----------------------------------------------------
    openrouter_base_url: str = field(
        default_factory=lambda: _env("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    )
    # The PRD specifies "GPT-5.6 Luna". OpenRouter slugs occasionally differ
    # from marketing names, so this stays overridable without a code change.
    openrouter_model: str = field(
        default_factory=lambda: _env("OPENROUTER_MODEL", "openai/gpt-5.6-luna")
    )
    openrouter_timeout: float = field(
        default_factory=lambda: _env_float("OPENROUTER_TIMEOUT", 180.0)
    )
    openrouter_temperature: float = field(
        default_factory=lambda: _env_float("OPENROUTER_TEMPERATURE", 0.8)
    )
    # Generous enough that a full hook set or content block always fits; a
    # response cut short by this limit is the main cause of malformed JSON.
    openrouter_max_tokens: int = field(
        default_factory=lambda: _env_int("OPENROUTER_MAX_TOKENS", 8000)
    )
    # Sent to OpenRouter for attribution; safe to be public.
    app_referer: str = field(
        default_factory=lambda: _env("APP_PUBLIC_URL", "https://platform-text-generator.local")
    )
    app_title: str = field(
        default_factory=lambda: _env("APP_TITLE", "AI Platform Text Generator")
    )

    # --- TinyFish -------------------------------------------------------
    # Search and Fetch are separate hosts, not paths under a shared base URL.
    # Both authenticate with an X-API-Key header.
    tinyfish_search_url: str = field(
        default_factory=lambda: _env("TINYFISH_SEARCH_URL", "https://api.search.tinyfish.ai")
    )
    tinyfish_fetch_url: str = field(
        default_factory=lambda: _env("TINYFISH_FETCH_URL", "https://api.fetch.tinyfish.ai")
    )
    tinyfish_timeout: float = field(
        default_factory=lambda: _env_float("TINYFISH_TIMEOUT", 45.0)
    )

    # --- Limits ---------------------------------------------------------
    max_transcript_chars: int = field(
        default_factory=lambda: _env_int("MAX_TRANSCRIPT_CHARS", 200_000)
    )
    max_upload_bytes: int = field(
        default_factory=lambda: _env_int("MAX_UPLOAD_BYTES", 10 * 1024 * 1024)
    )
    max_image_bytes: int = field(
        default_factory=lambda: _env_int("MAX_IMAGE_BYTES", 8 * 1024 * 1024)
    )

    # --- Serving --------------------------------------------------------
    static_dir: str = field(default_factory=lambda: _env("STATIC_DIR", "static"))
    cors_origins: str = field(default_factory=lambda: _env("CORS_ORIGINS", "*"))


settings = Settings()
