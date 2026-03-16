"""Background jobs API for long text TTS synthesis."""

import asyncio
import logging

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.audio import CONTENT_TYPES, SUPPORTED_FORMATS
from app.auth import rate_limiter, verify_auth
from app.config import settings
from app.jobs import JobStatus, job_manager
from app.models import model_manager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1", tags=["Jobs"])


class JobRequest(BaseModel):
    """Request body for creating a TTS job."""

    model: str = Field(default="v5_ru")
    input: str = Field(..., max_length=100000)
    voice: str = Field(default="xenia")
    response_format: str = Field(default=settings.default_response_format)
    speed: float = Field(default=1.0, ge=0.25, le=4.0)
    sample_rate: int = Field(default=settings.default_sample_rate)


class JobResponse(BaseModel):
    job_id: str
    status: str
    chunks_total: int
    chunks_done: int
    input_chars: int
    created_at: float
    completed_at: float | None = None
    error: str | None = None


def _is_ssml(text: str) -> bool:
    stripped = text.strip()
    return stripped.startswith("<speak>") and stripped.endswith("</speak>")


@router.post("/jobs", response_model=JobResponse)
async def create_job(request: JobRequest, raw_request: Request) -> JobResponse:
    """Create a background TTS synthesis job."""
    # Auth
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

    if request.sample_rate not in model_info["sample_rates"]:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid sample_rate {request.sample_rate}. "
            f"Supported: {model_info['sample_rates']}",
        )

    if request.response_format not in SUPPORTED_FORMATS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid response_format '{request.response_format}'. "
            f"Supported: {list(SUPPORTED_FORMATS)}",
        )

    is_ssml = _is_ssml(request.input)
    if is_ssml and not model_info.get("ssml"):
        raise HTTPException(
            status_code=400,
            detail=f"Model '{request.model}' does not support SSML.",
        )

    # Create job
    token_key = token.key if token else None
    job = job_manager.create_job(
        text=request.input,
        model=request.model,
        voice=request.voice,
        response_format=request.response_format,
        speed=request.speed,
        sample_rate=request.sample_rate,
        is_ssml=is_ssml,
        token_key=token_key,
    )

    # Record chars for rate limiting
    if token is not None:
        rate_limiter.record_chars(token.key, len(request.input))

    # Start background processing
    asyncio.create_task(job_manager.run_job(job))

    logger.info("Job %s created: %d chars, %d chunks", job.job_id, job.input_chars, job.chunks_total)

    return JobResponse(
        job_id=job.job_id,
        status=job.status.value,
        chunks_total=job.chunks_total,
        chunks_done=job.chunks_done,
        input_chars=job.input_chars,
        created_at=job.created_at,
    )


@router.get("/jobs", response_model=list[JobResponse])
async def list_jobs(raw_request: Request) -> list[JobResponse]:
    """List all jobs for the current token."""
    token = await verify_auth(raw_request)
    token_key = token.key if token else None
    jobs = job_manager.list_jobs(token_key=token_key)

    return [
        JobResponse(
            job_id=j.job_id,
            status=j.status.value,
            chunks_total=j.chunks_total,
            chunks_done=j.chunks_done,
            input_chars=j.input_chars,
            created_at=j.created_at,
            completed_at=j.completed_at,
            error=j.error,
        )
        for j in jobs
    ]


@router.get("/jobs/{job_id}", response_model=JobResponse)
async def get_job(job_id: str, raw_request: Request) -> JobResponse:
    """Get status of a specific job."""
    token = await verify_auth(raw_request)
    job = job_manager.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")

    # Check ownership
    if token is not None and job.token_key != token.key:
        raise HTTPException(status_code=404, detail="Job not found")

    return JobResponse(
        job_id=job.job_id,
        status=job.status.value,
        chunks_total=job.chunks_total,
        chunks_done=job.chunks_done,
        input_chars=job.input_chars,
        created_at=job.created_at,
        completed_at=job.completed_at,
        error=job.error,
    )


@router.get("/jobs/{job_id}/result")
async def get_job_result(job_id: str, raw_request: Request) -> FileResponse:
    """Download the audio result of a completed job."""
    token = await verify_auth(raw_request)
    job = job_manager.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")

    if token is not None and job.token_key != token.key:
        raise HTTPException(status_code=404, detail="Job not found")

    if job.status == JobStatus.FAILED:
        raise HTTPException(status_code=500, detail=f"Job failed: {job.error}")

    if job.status != JobStatus.COMPLETED or job.result_path is None:
        raise HTTPException(status_code=202, detail="Job is not completed yet")

    content_type = CONTENT_TYPES.get(job.response_format, "application/octet-stream")
    return FileResponse(
        path=job.result_path,
        media_type=content_type,
        filename=f"{job.job_id}.{job.result_path.suffix.lstrip('.')}",
    )
