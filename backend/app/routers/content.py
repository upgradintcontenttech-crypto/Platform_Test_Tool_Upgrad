"""Content generation and section-level regeneration."""

from __future__ import annotations

from fastapi import APIRouter

from ..models import (
    ContentGenerateRequest,
    ContentGenerateResponse,
    RegenerateSectionRequest,
    RegenerateSectionResponse,
)
from ..services import transcript as transcript_service
from ..services.generation import analyse_transcript, generate_content, regenerate_section

router = APIRouter(prefix="/api/content", tags=["content"])


@router.post("/generate", response_model=ContentGenerateResponse)
async def generate(payload: ContentGenerateRequest) -> ContentGenerateResponse:
    text = transcript_service.validate_transcript(payload.transcript)

    analysis = payload.transcript_analysis
    if analysis is None:
        analysis = await analyse_transcript(payload.credentials, text, payload.options)

    content, report, warnings = await generate_content(
        payload.credentials,
        text,
        payload.options,
        analysis,
        payload.hook_candidates,
        payload.selected_hook_id,
        payload.hook_text,
    )
    return ContentGenerateResponse(content=content, validation=report, warnings=warnings)


@router.post("/regenerate-section", response_model=RegenerateSectionResponse)
async def regenerate(payload: RegenerateSectionRequest) -> RegenerateSectionResponse:
    text = transcript_service.validate_transcript(payload.transcript)

    section_text, items, summary, report = await regenerate_section(
        payload.credentials,
        text,
        payload.options,
        payload.content,
        payload.section,
        payload.action,
        payload.instructions,
    )
    return RegenerateSectionResponse(
        section=payload.section,
        text=section_text,
        items=items,
        summary=summary,
        validation=report,
    )
