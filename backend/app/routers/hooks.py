"""Hook generation and direct research endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from ..models import (
    HookGenerateRequest,
    HookGenerateResponse,
    ResearchRequest,
    ResearchResponse,
)
from ..services import transcript as transcript_service
from ..services.generation import analyse_transcript, generate_hooks, run_research

router = APIRouter(prefix="/api/hooks", tags=["hooks"])


@router.post("/generate", response_model=HookGenerateResponse)
async def generate(payload: HookGenerateRequest) -> HookGenerateResponse:
    text = transcript_service.validate_transcript(payload.transcript)

    analysis = payload.transcript_analysis
    if analysis is None:
        analysis = await analyse_transcript(payload.credentials, text, payload.options)

    candidates, recommended, warnings, research_used = await generate_hooks(
        payload.credentials,
        text,
        payload.options,
        analysis,
        count=max(1, min(payload.count, 5)),
        avoid=payload.avoid,
        require_research=payload.require_research,
    )
    return HookGenerateResponse(
        hook_candidates=candidates,
        recommended_hook_id=recommended,
        transcript_analysis=analysis,
        research_used=research_used,
        warnings=warnings,
    )


@router.post("/research", response_model=ResearchResponse)
async def research(payload: ResearchRequest) -> ResearchResponse:
    results, warnings = await run_research(
        payload.credentials,
        payload.topic,
        payload.hook_type,
        payload.search_context,
        payload.learner_level,
        payload.preferred_source_type,
    )
    return ResearchResponse(results=results, warnings=warnings)
