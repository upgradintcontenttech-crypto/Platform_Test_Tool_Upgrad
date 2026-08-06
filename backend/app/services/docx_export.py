"""Word export (section 17).

The exported document contains the platform text only. Internal labels — Hook,
Connector, Topic Introduction, Video Summary, Key Takeaways, Closing — never
appear. Credentials never appear.
"""

from __future__ import annotations

import base64
import binascii
import io
import re
from typing import Any

import httpx
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor

from ..config import settings
from ..errors import ExportError
from ..models import ContentOptions, PlatformText

_DATA_URL = re.compile(r"^data:(image/[a-zA-Z0-9.+-]+);base64,(.+)$", re.DOTALL)
_IMAGE_WIDTH = Inches(5.5)


def _fetch_image(spec: Any) -> io.BytesIO | None:
    """Resolve an image spec to bytes. Returns None if it cannot be resolved."""
    source = (spec.source or "").strip()
    if not source:
        return None

    match = _DATA_URL.match(source)
    if match:
        try:
            raw = base64.b64decode(match.group(2), validate=False)
        except (binascii.Error, ValueError):
            return None
        if len(raw) > settings.max_image_bytes:
            return None
        return io.BytesIO(raw)

    if not source.lower().startswith(("http://", "https://")):
        return None
    try:
        with httpx.Client(timeout=20.0, follow_redirects=True) as client:
            response = client.get(source)
            if response.status_code >= 400:
                return None
            if not response.headers.get("content-type", "").lower().startswith("image/"):
                return None
            data = response.content
    except httpx.HTTPError:
        return None

    if not data or len(data) > settings.max_image_bytes:
        return None
    return io.BytesIO(data)


def _add_paragraph(document: Document, text: str, *, space_after: int = 10) -> None:
    text = (text or "").strip()
    if not text:
        return
    for block in [b.strip() for b in text.split("\n\n") if b.strip()]:
        paragraph = document.add_paragraph(block)
        paragraph.paragraph_format.space_after = Pt(space_after)


def _add_image(document: Document, spec: Any) -> bool:
    stream = _fetch_image(spec)
    if stream is None:
        return False
    try:
        paragraph = document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        paragraph.add_run().add_picture(stream, width=_IMAGE_WIDTH)
    except Exception:  # noqa: BLE001 - python-docx/PIL raise varied types
        return False

    caption = (spec.caption or "").strip()
    if caption:
        cap = document.add_paragraph()
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = cap.add_run(caption)
        run.italic = True
        run.font.size = Pt(9)
        run.font.color.rgb = RGBColor(0x59, 0x59, 0x59)
        cap.paragraph_format.space_after = Pt(12)
    return True


def _add_video_placeholder(document: Document, title: str) -> None:
    paragraph = document.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    label = f"[ VIDEO: {title.strip()} ]" if title.strip() else "[ VIDEO ]"
    run = paragraph.add_run(label)
    run.bold = True
    run.font.size = Pt(11)
    run.font.color.rgb = RGBColor(0x44, 0x44, 0x44)
    paragraph.paragraph_format.space_before = Pt(14)
    paragraph.paragraph_format.space_after = Pt(14)


def _source_line(content: PlatformText) -> str:
    hook = content.selected_hook
    if hook is None or hook.source is None or not hook.source.has_valid_url:
        return ""
    src = hook.source
    parts = [p for p in (src.source_title, src.publisher) if p.strip()]
    label = " — ".join(parts) if parts else src.source_url
    date = f", {src.publication_date}" if src.publication_date.strip() else ""
    return f"Source: {label}{date}. {src.source_url}"


def build_docx(content: PlatformText, options: ContentOptions, include_source_line: bool = True) -> bytes:
    """Render the final platform text to .docx bytes."""
    try:
        document = Document()

        style = document.styles["Normal"]
        style.font.name = "Calibri"
        style.font.size = Pt(11)
        style.paragraph_format.space_after = Pt(10)

        image = content.image if (content.image and content.image.enabled) else None
        placed_image = False

        def maybe_image(placement: str) -> None:
            nonlocal placed_image
            if image is not None and not placed_image and image.placement == placement:
                placed_image = _add_image(document, image)

        # A document title is the author's own heading, not an internal label.
        if options.video_title.strip():
            heading = document.add_paragraph()
            run = heading.add_run(options.video_title.strip())
            run.bold = True
            run.font.size = Pt(16)
            heading.paragraph_format.space_after = Pt(14)

        # 1. Hook
        _add_paragraph(document, content.hook)
        # 2. Optional image
        maybe_image("after_hook")
        # 3. Connector
        _add_paragraph(document, content.connector)
        maybe_image("after_connector")
        # 4. Topic introduction
        _add_paragraph(document, content.topic_introduction)
        maybe_image("before_video")
        # 5. Video placeholder
        _add_video_placeholder(document, options.video_title)

        # 6-8. The video summary is one continuous passage: lead-in prose, the
        # bullets it runs into, then prose that picks the thread back up. Tight
        # spacing around the bullets is what makes it read as a single unit
        # rather than three stacked blocks.
        _add_paragraph(document, content.video_summary.opening, space_after=4)
        bullets = [
            t.strip().lstrip("-•* ").strip()
            for t in content.video_summary.key_takeaways
            if t.strip()
        ]
        for index, text in enumerate(bullets):
            bullet = document.add_paragraph(text, style="List Bullet")
            bullet.paragraph_format.space_before = Pt(0)
            bullet.paragraph_format.space_after = Pt(6 if index == len(bullets) - 1 else 2)
        _add_paragraph(document, content.video_summary.closing)
        maybe_image("after_video_summary")
        # 9. Next-topic transition
        _add_paragraph(document, content.next_topic_transition)

        if include_source_line:
            line = _source_line(content)
            if line:
                paragraph = document.add_paragraph()
                paragraph.paragraph_format.space_before = Pt(16)
                run = paragraph.add_run(line)
                run.italic = True
                run.font.size = Pt(9)
                run.font.color.rgb = RGBColor(0x59, 0x59, 0x59)

        buffer = io.BytesIO()
        document.save(buffer)
        return buffer.getvalue()
    except ExportError:
        raise
    except Exception as exc:  # noqa: BLE001 - surface a clean, actionable error
        raise ExportError(
            "The Word document could not be generated. Check the image source and try again.",
            detail=type(exc).__name__,
        ) from None


def safe_filename(raw: str, fallback: str = "platform-text") -> str:
    name = re.sub(r"[^A-Za-z0-9 _-]+", "", (raw or "").strip()).strip()
    name = re.sub(r"\s+", "-", name).lower()[:60]
    return f"{name or fallback}.docx"
