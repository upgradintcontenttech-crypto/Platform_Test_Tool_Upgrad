"""Transcript upload and analysis endpoints."""

from __future__ import annotations

from fastapi import APIRouter, File, UploadFile

from ..models import AnalyseRequest, AnalyseResponse
from ..services import transcript as transcript_service
from ..services.generation import analyse_transcript

router = APIRouter(prefix="/api/transcript", tags=["transcript"])


@router.post("/upload")
async def upload_transcript(file: UploadFile = File(...)) -> dict[str, object]:
    data = await file.read()
    text = transcript_service.extract_from_upload(file.filename or "", data)
    return {
        "transcript": text,
        "filename": file.filename,
        "characters": len(text),
        "words": len(text.split()),
    }


@router.post("/analyse", response_model=AnalyseResponse)
async def analyse(payload: AnalyseRequest) -> AnalyseResponse:
    text = transcript_service.validate_transcript(payload.transcript)
    analysis = await analyse_transcript(payload.credentials, text, payload.options)
    return AnalyseResponse(transcript_analysis=analysis)


# US spelling alias, since the PRD's endpoint list and most clients differ here.
@router.post("/analyze", response_model=AnalyseResponse, include_in_schema=False)
async def analyze(payload: AnalyseRequest) -> AnalyseResponse:
    return await analyse(payload)
