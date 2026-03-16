"""OpenAI-compatible TTS API.

Implements POST /v1/audio/speech following the OpenAI TTS API spec.
"""

import asyncio
import logging
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.audio import CONTENT_TYPES, SUPPORTED_FORMATS, convert_audio, tensor_to_wav_bytes
from app.auth import rate_limiter, verify_auth
from app.config import settings
from app.models import MODEL_REGISTRY, model_manager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1", tags=["OpenAI TTS"])

# Semaphore to limit concurrent TTS synthesis requests (0 = unlimited).
_tts_semaphore: asyncio.Semaphore | None = None


def _get_semaphore() -> asyncio.Semaphore | None:
    """Lazy-init semaphore (must be created inside a running event loop)."""
    global _tts_semaphore
    if settings.max_concurrent <= 0:
        return None
    if _tts_semaphore is None:
        _tts_semaphore = asyncio.Semaphore(settings.max_concurrent)
    return _tts_semaphore


class SpeechRequest(BaseModel):
    """OpenAI-compatible speech synthesis request."""

    model: str = Field(
        default="v5_ru",
        description="Silero model ID (e.g. v5_ru, v3_en, v3_de, v3_es, v3_fr)",
    )
    input: str = Field(
        ...,
        description="Text to synthesize. Can contain SSML markup (wrap in <speak> tags).",
        max_length=10000,
    )
    voice: str = Field(
        default="xenia",
        description="Speaker voice name.",
    )
    response_format: str = Field(
        default=settings.default_response_format,
        description="Audio format: wav, mp3, opus, flac",
    )
    speed: float = Field(
        default=1.0,
        ge=0.25,
        le=4.0,
        description="Speed multiplier (currently ignored, reserved for compat).",
    )
    # Extension: sample_rate is not in OpenAI spec but useful for Silero
    sample_rate: int = Field(
        default=settings.default_sample_rate,
        description="Sample rate: 8000, 24000 or 48000",
    )


def _is_ssml(text: str) -> bool:
    """Detect if text contains SSML markup."""
    stripped = text.strip()
    return stripped.startswith("<speak>") and stripped.endswith("</speak>")


@router.post("/audio/speech")
async def create_speech(request: SpeechRequest, raw_request: Request) -> Response:
    """Generate speech audio from text (OpenAI-compatible)."""
    # Auth & rate limiting
    token = await verify_auth(raw_request)
    if token is not None:
        rate_limiter.check_chars_limit(token, len(request.input))

    # Validate model
    model_info = model_manager.get_model_info(request.model)
    if model_info is None:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown model '{request.model}'. Available: {model_manager.available_models}",
        )

    # Validate sample rate
    if request.sample_rate not in model_info["sample_rates"]:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid sample_rate {request.sample_rate}. "
            f"Supported: {model_info['sample_rates']}",
        )

    # Validate format
    if request.response_format not in SUPPORTED_FORMATS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid response_format '{request.response_format}'. "
            f"Supported: {list(SUPPORTED_FORMATS)}",
        )

    # Detect SSML
    is_ssml = _is_ssml(request.input)
    if is_ssml and not model_info.get("ssml"):
        raise HTTPException(
            status_code=400,
            detail=f"Model '{request.model}' does not support SSML.",
        )

    # Acquire concurrency semaphore
    sem = _get_semaphore()
    if sem is not None:
        acquired = sem._value > 0  # noqa: SLF001 — check without blocking
        if not acquired:
            logger.warning("TTS concurrency limit reached (%d)", settings.max_concurrent)
        await sem.acquire()

    try:
        # Synthesize in a thread pool to avoid blocking the event loop
        t0 = time.monotonic()
        try:
            audio_tensor = await asyncio.to_thread(
                model_manager.synthesize,
                model_id=request.model,
                text=request.input,
                speaker=request.voice,
                sample_rate=request.sample_rate,
                ssml=is_ssml,
            )
        except Exception as e:
            logger.exception("TTS synthesis failed")
            raise HTTPException(status_code=500, detail=f"Synthesis error: {e}") from e

        t_synth = time.monotonic() - t0
        logger.info(
            "Synthesized %d chars in %.2fs (model=%s, speaker=%s, sr=%d)",
            len(request.input),
            t_synth,
            request.model,
            request.voice,
            request.sample_rate,
        )

        # Convert to WAV bytes
        wav_bytes = tensor_to_wav_bytes(audio_tensor, request.sample_rate)

        # Convert to target format (also CPU-bound, run in thread)
        try:
            output_bytes = await asyncio.to_thread(
                convert_audio, wav_bytes, request.response_format
            )
        except Exception as e:
            logger.exception("Audio conversion failed")
            raise HTTPException(
                status_code=500, detail=f"Audio conversion error: {e}"
            ) from e

        # Record consumed characters for rate limiting
        if token is not None:
            rate_limiter.record_chars(token.key, len(request.input))

        content_type = CONTENT_TYPES.get(request.response_format, "application/octet-stream")
        return Response(content=output_bytes, media_type=content_type)
    finally:
        if sem is not None:
            sem.release()


class ModelInfo(BaseModel):
    id: str
    lang: str
    speakers: list[str]
    sample_rates: list[int]
    ssml: bool


@router.get("/models", response_model=list[ModelInfo])
async def list_models() -> list[ModelInfo]:
    """List available TTS models."""
    result = []
    for model_id, info in MODEL_REGISTRY.items():
        result.append(
            ModelInfo(
                id=model_id,
                lang=info["lang"],
                speakers=info["speakers"],
                sample_rates=info["sample_rates"],
                ssml=info.get("ssml", False),
            )
        )
    return result


@router.get("/usage")
async def get_usage(raw_request: Request) -> dict:
    """Return rate limit usage for the current API token.

    Requires auth to be enabled and a valid Bearer token.
    Returns 404 if auth is disabled.
    """
    if not settings.auth.enabled:
        raise HTTPException(status_code=404, detail="Auth is not enabled")

    token = await verify_auth(raw_request)
    if token is None:
        raise HTTPException(status_code=401, detail="No token")
    usage = rate_limiter.get_usage(token)
    return {
        "token_name": token.name,
        **usage,
    }
