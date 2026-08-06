"""POST /api/credentials/validate — both providers must pass (section 4.1)."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter

from ..config import settings
from ..errors import AppError
from ..models import (
    CredentialValidationRequest,
    CredentialValidationResponse,
    ProviderStatus,
)
from ..services.openrouter import OpenRouterClient
from ..services.tinyfish import TinyFishClient

router = APIRouter(prefix="/api/credentials", tags=["credentials"])


async def _check_openrouter(api_key: str) -> ProviderStatus:
    if not api_key.strip():
        return ProviderStatus(
            provider="openrouter",
            valid=False,
            message="An OpenRouter API key is required.",
        )
    try:
        label = await OpenRouterClient(api_key).validate()
    except AppError as exc:
        return ProviderStatus(
            provider="openrouter", valid=False, message=exc.message, detail=exc.detail
        )
    return ProviderStatus(provider="openrouter", valid=True, message=f"Connected ({label}).")


async def _check_tinyfish(api_key: str, project_id: str | None) -> ProviderStatus:
    if not api_key.strip():
        return ProviderStatus(
            provider="tinyfish",
            valid=False,
            message="TinyFish credentials are required.",
        )
    try:
        message = await TinyFishClient(api_key, project_id).validate()
    except AppError as exc:
        return ProviderStatus(
            provider="tinyfish", valid=False, message=exc.message, detail=exc.detail
        )
    return ProviderStatus(provider="tinyfish", valid=True, message=message)


@router.post("/validate", response_model=CredentialValidationResponse)
async def validate_credentials(
    payload: CredentialValidationRequest,
) -> CredentialValidationResponse:
    openrouter, tinyfish = await asyncio.gather(
        _check_openrouter(payload.openrouter_api_key),
        _check_tinyfish(payload.tinyfish_api_key, payload.tinyfish_project_id),
    )
    return CredentialValidationResponse(
        valid=openrouter.valid and tinyfish.valid,
        openrouter=openrouter,
        tinyfish=tinyfish,
        model=settings.openrouter_model if openrouter.valid else None,
    )
