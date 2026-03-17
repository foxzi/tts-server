"""Background job manager for long text TTS synthesis.

Jobs are stored in-memory and results as temp files on disk.
All state is lost on server restart.
"""

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from tempfile import mkdtemp

import torch

from app.audio import apply_speed, concatenate_audio, convert_audio, tensor_to_wav_bytes
from app.config import settings
from app.models import model_manager
from app.text import split_text

logger = logging.getLogger(__name__)

# Shared semaphore for limiting concurrent TTS synthesis.
_tts_semaphore: asyncio.Semaphore | None = None


def get_semaphore() -> asyncio.Semaphore | None:
    """Lazy-init semaphore (must be called inside a running event loop)."""
    global _tts_semaphore
    if settings.max_concurrent <= 0:
        return None
    if _tts_semaphore is None:
        _tts_semaphore = asyncio.Semaphore(settings.max_concurrent)
    return _tts_semaphore


class JobStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class Job:
    job_id: str
    status: JobStatus
    model: str
    voice: str
    response_format: str
    speed: float
    sample_rate: int
    input_chars: int
    chunks_total: int
    chunks_done: int = 0
    result_path: Path | None = None
    error: str | None = None
    created_at: float = field(default_factory=time.time)
    completed_at: float | None = None
    token_key: str | None = None


class JobManager:
    """Manages background TTS synthesis jobs."""

    def __init__(self, results_dir: str | None = None) -> None:
        self._jobs: dict[str, Job] = {}
        self._results_dir = Path(results_dir or mkdtemp(prefix="tts-jobs-"))
        self._results_dir.mkdir(parents=True, exist_ok=True)
        logger.info("Job results directory: %s", self._results_dir)

    def create_job(
        self,
        text: str,
        model: str,
        voice: str,
        response_format: str,
        speed: float,
        sample_rate: int,
        is_ssml: bool,
        token_key: str | None = None,
    ) -> Job:
        """Create a new job and return it (does not start processing)."""
        job_id = uuid.uuid4().hex[:12]

        if is_ssml:
            chunks = [{"text": text, "paragraph_break": False}]
        else:
            chunks = split_text(text)

        job = Job(
            job_id=job_id,
            status=JobStatus.PENDING,
            model=model,
            voice=voice,
            response_format=response_format,
            speed=speed,
            sample_rate=sample_rate,
            input_chars=len(text),
            chunks_total=len(chunks),
            token_key=token_key,
        )
        job._chunks = chunks  # noqa: SLF001 — temporary storage for processing
        self._jobs[job_id] = job
        return job

    def get_job(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def cleanup_expired(self, ttl_seconds: float) -> int:
        """Remove expired jobs and their result files. Returns count of removed jobs."""
        if ttl_seconds <= 0:
            return 0

        now = time.time()
        expired_ids = []

        for job_id, job in self._jobs.items():
            if job.completed_at is None:
                continue
            if (now - job.completed_at) > ttl_seconds:
                expired_ids.append(job_id)

        for job_id in expired_ids:
            job = self._jobs.pop(job_id)
            if job.result_path and job.result_path.exists():
                job.result_path.unlink()
                logger.debug("Deleted expired result: %s", job.result_path)

        if expired_ids:
            logger.info("Cleaned up %d expired job(s)", len(expired_ids))

        return len(expired_ids)

    def list_jobs(self, token_key: str | None = None) -> list[Job]:
        """List jobs, optionally filtered by token."""
        jobs = list(self._jobs.values())
        if token_key is not None:
            jobs = [j for j in jobs if j.token_key == token_key]
        return sorted(jobs, key=lambda j: j.created_at, reverse=True)

    async def run_job(self, job: Job) -> None:
        """Process a job in the background."""
        job.status = JobStatus.PROCESSING
        chunks = job._chunks  # noqa: SLF001
        is_ssml = len(chunks) == 1 and chunks[0]["text"].strip().startswith("<speak>")
        sem = get_semaphore()

        try:
            audio_tensors: list[torch.Tensor] = []
            paragraph_breaks: list[bool] = []

            for chunk in chunks:
                if sem is not None:
                    await sem.acquire()
                try:
                    tensor = await asyncio.to_thread(
                        model_manager.synthesize,
                        model_id=job.model,
                        text=chunk["text"],
                        speaker=job.voice,
                        sample_rate=job.sample_rate,
                        ssml=is_ssml,
                    )
                finally:
                    if sem is not None:
                        sem.release()
                audio_tensors.append(tensor)
                paragraph_breaks.append(chunk["paragraph_break"])
                job.chunks_done += 1

            # Concatenate
            audio_tensor = await asyncio.to_thread(
                concatenate_audio,
                audio_tensors,
                paragraph_breaks,
                job.sample_rate,
            )

            # Convert to WAV
            wav_bytes = tensor_to_wav_bytes(audio_tensor, job.sample_rate)

            # Apply speed
            if job.speed != 1.0:
                wav_bytes = await asyncio.to_thread(apply_speed, wav_bytes, job.speed)

            # Convert to target format
            output_bytes = await asyncio.to_thread(
                convert_audio, wav_bytes, job.response_format
            )

            # Save to disk
            ext = job.response_format if job.response_format != "opus" else "ogg"
            result_path = self._results_dir / f"{job.job_id}.{ext}"
            await asyncio.to_thread(result_path.write_bytes, output_bytes)

            job.result_path = result_path
            job.status = JobStatus.COMPLETED
            job.completed_at = time.time()

            logger.info(
                "Job %s completed: %d chars, %d chunks, %.1fs",
                job.job_id,
                job.input_chars,
                job.chunks_total,
                job.completed_at - job.created_at,
            )

        except Exception as e:
            job.status = JobStatus.FAILED
            job.error = str(e)
            job.completed_at = time.time()
            logger.exception("Job %s failed", job.job_id)

        finally:
            # Clean up chunk data
            if hasattr(job, "_chunks"):
                del job._chunks


async def cleanup_loop(manager: "JobManager", ttl_hours: float) -> None:
    """Periodically remove expired jobs. Runs as a background task."""
    ttl_seconds = ttl_hours * 3600
    # Check every 5 minutes
    interval = min(ttl_seconds / 2, 300)
    logger.info("Job cleanup: TTL=%.1fh, check every %.0fs", ttl_hours, interval)

    while True:
        await asyncio.sleep(interval)
        try:
            manager.cleanup_expired(ttl_seconds)
        except Exception:
            logger.exception("Job cleanup error")


# Singleton
job_manager = JobManager()
