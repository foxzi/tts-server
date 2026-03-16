"""TTS Server - OpenAI-compatible Text-to-Speech server powered by Silero Models."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import settings
from app.models import model_manager
from app.routers import jobs, openai_tts

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Preload configured models at startup."""
    model_ids = [m.strip() for m in settings.preload_models.split(",") if m.strip()]
    logger.info("Preloading models: %s", model_ids)
    model_manager.preload(model_ids)
    logger.info("All models loaded, server ready")
    yield


app = FastAPI(
    title="TTS Server",
    description="OpenAI-compatible Text-to-Speech server powered by Silero Models",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(openai_tts.router)
app.include_router(jobs.router)


@app.get("/health")
async def health():
    return {"status": "ok"}
