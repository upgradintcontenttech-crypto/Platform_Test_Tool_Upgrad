"""Transcript extraction from pasted text, .txt and .docx uploads."""

from __future__ import annotations

import io
import re
from pathlib import Path

from docx import Document

from ..config import settings
from ..errors import EmptyTranscriptError, TranscriptParseError, UnsupportedFileError

SUPPORTED_EXTENSIONS = {".txt", ".docx", ".md", ".vtt", ".srt"}

# "00:01:23.456 --> 00:01:26.000" and "1" cue-number lines from VTT/SRT files.
_TIMESTAMP_LINE = re.compile(r"^\s*\d{1,2}:\d{2}(:\d{2})?[.,]?\d*\s*-->\s*\S+.*$")
_CUE_NUMBER = re.compile(r"^\s*\d+\s*$")
_INLINE_TIMESTAMP = re.compile(r"^\s*\[?\(?\d{1,2}:\d{2}(:\d{2})?\)?\]?\s*")


def clean_transcript(raw: str) -> str:
    """Normalise whitespace and strip caption artefacts."""
    text = (raw or "").replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("﻿", "")

    lines: list[str] = []
    cues_removed = 0
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.upper() == "WEBVTT":
            cues_removed += 1
            continue
        if _TIMESTAMP_LINE.match(stripped):
            cues_removed += 1
            continue
        if _CUE_NUMBER.match(stripped) and len(stripped) <= 5:
            continue
        lines.append(_INLINE_TIMESTAMP.sub("", line).rstrip())

    # Caption formats put a blank line between every cue. Once the cue markers
    # are gone those blanks are noise, not paragraph breaks.
    if cues_removed:
        return "\n".join(line for line in lines if line.strip()).strip()

    # Collapse runs of blank lines to at most one.
    out: list[str] = []
    blank = False
    for line in lines:
        if not line.strip():
            if not blank and out:
                out.append("")
            blank = True
        else:
            out.append(line)
            blank = False
    return "\n".join(out).strip()


def validate_transcript(text: str) -> str:
    cleaned = clean_transcript(text)
    if not cleaned:
        raise EmptyTranscriptError(
            "The transcript is empty. Paste the transcript or upload a .txt or .docx file."
        )
    if len(cleaned) < 80:
        raise EmptyTranscriptError(
            "The transcript is too short to work with. Provide the full video transcript."
        )
    if len(cleaned) > settings.max_transcript_chars:
        raise TranscriptParseError(
            f"The transcript is {len(cleaned):,} characters, over the "
            f"{settings.max_transcript_chars:,} character limit. Trim it and try again."
        )
    return cleaned


def _from_docx(data: bytes) -> str:
    try:
        document = Document(io.BytesIO(data))
    except Exception as exc:  # noqa: BLE001 - python-docx raises many types
        raise TranscriptParseError(
            "That .docx file could not be read. Re-save it in Word and try again, "
            "or paste the transcript directly.",
            detail=type(exc).__name__,
        ) from None

    parts = [p.text for p in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                parts.append(" ".join(cells))
    return "\n".join(parts)


def _from_text(data: bytes) -> str:
    for encoding in ("utf-8", "utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            return data.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    raise TranscriptParseError(
        "That file's text encoding could not be detected. Save it as UTF-8 and try again."
    )


def extract_from_upload(filename: str, data: bytes) -> str:
    if not data:
        raise EmptyTranscriptError("The uploaded file is empty.")
    if len(data) > settings.max_upload_bytes:
        raise UnsupportedFileError(
            f"That file is larger than the {settings.max_upload_bytes // (1024 * 1024)} MB limit."
        )

    suffix = Path(filename or "").suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise UnsupportedFileError(
            f"'{suffix or filename}' is not a supported transcript file. Supported: {supported}."
        )

    if suffix == ".doc":  # defensive; not in SUPPORTED_EXTENSIONS
        raise UnsupportedFileError(
            "Legacy .doc files are not supported. Save the file as .docx and try again."
        )

    raw = _from_docx(data) if suffix == ".docx" else _from_text(data)
    return validate_transcript(raw)
