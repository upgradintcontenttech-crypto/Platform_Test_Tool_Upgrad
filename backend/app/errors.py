"""Typed application errors mapped to actionable HTTP responses (section 21)."""

from __future__ import annotations

import re

# Anything that looks like a bearer token / API key is scrubbed before an
# error message is allowed to reach the client or the logs.
_SECRET_PATTERNS = [
    re.compile(r"(sk-[A-Za-z0-9_\-]{8,})"),
    re.compile(r"(Bearer\s+[A-Za-z0-9._\-]{8,})", re.IGNORECASE),
    re.compile(r"([A-Za-z0-9_\-]{32,})"),
]


def redact(text: str | None) -> str:
    if not text:
        return ""
    cleaned = str(text)
    for pattern in _SECRET_PATTERNS:
        cleaned = pattern.sub("[redacted]", cleaned)
    return cleaned


class AppError(Exception):
    """Base error. `message` is safe to show the user."""

    status_code = 400
    code = "error"
    recoverable = True

    def __init__(self, message: str, detail: str | None = None, **extra: object) -> None:
        super().__init__(message)
        self.message = message
        self.detail = redact(detail) or None
        self.extra = extra


class MissingCredentialsError(AppError):
    status_code = 401
    code = "missing_credentials"


class InvalidCredentialsError(AppError):
    status_code = 401
    code = "invalid_credentials"


class EmptyTranscriptError(AppError):
    status_code = 422
    code = "empty_transcript"


class UnsupportedFileError(AppError):
    status_code = 415
    code = "unsupported_file"


class TranscriptParseError(AppError):
    status_code = 422
    code = "transcript_parse_failed"


class OpenRouterError(AppError):
    """OpenRouter failed — generation must stop, user input is preserved."""

    status_code = 502
    code = "openrouter_failed"
    recoverable = False


class OpenRouterTimeoutError(OpenRouterError):
    code = "openrouter_timeout"


class MalformedModelOutputError(AppError):
    status_code = 502
    code = "malformed_model_output"
    recoverable = False


class TinyFishError(AppError):
    """Research failed — generation continues with transcript-based hooks."""

    status_code = 502
    code = "tinyfish_failed"


class TinyFishTimeoutError(TinyFishError):
    code = "tinyfish_timeout"


class ExportError(AppError):
    status_code = 500
    code = "export_failed"
