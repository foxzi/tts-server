"""Silero TTS model manager.

Handles downloading, caching and inference for all supported Silero TTS models.
"""

import logging
import threading
from pathlib import Path

import torch

from app.config import settings

logger = logging.getLogger(__name__)

# Mapping: model_id -> (language, download_url, speakers)
# Based on https://github.com/snakers4/silero-models/blob/master/models.yml
MODEL_REGISTRY: dict[str, dict] = {
    # Russian V5
    "v5_ru": {
        "lang": "ru",
        "url": "https://models.silero.ai/models/tts/ru/v5_ru.pt",
        "speakers": ["aidar", "baya", "kseniya", "xenia", "eugene"],
        "sample_rates": [8000, 24000, 48000],
        "ssml": True,
    },
    "v5_2_ru": {
        "lang": "ru",
        "url": "https://models.silero.ai/models/tts/ru/v5_2_ru.pt",
        "speakers": ["aidar", "baya", "kseniya", "xenia", "eugene"],
        "sample_rates": [8000, 24000, 48000],
        "ssml": True,
    },
    # CIS base (MIT license)
    "v5_cis_base": {
        "lang": "multi",
        "url": "https://models.silero.ai/models/tts/ru/v5_cis_base.pt",
        "speakers": [],  # dynamic per language
        "sample_rates": [8000, 24000, 48000],
        "ssml": True,
    },
    "v5_cis_base_nostress": {
        "lang": "multi",
        "url": "https://models.silero.ai/models/tts/ru/v5_cis_base_nostress.pt",
        "speakers": [],
        "sample_rates": [8000, 24000, 48000],
        "ssml": True,
    },
    # CIS ext
    "v5_cis_ext": {
        "lang": "multi",
        "url": "https://models.silero.ai/models/tts/ru/v5_cis_ext.pt",
        "speakers": [],
        "sample_rates": [8000, 24000, 48000],
        "ssml": True,
    },
    # English V3
    "v3_en": {
        "lang": "en",
        "url": "https://models.silero.ai/models/tts/en/v3_en.pt",
        "speakers": [f"en_{i}" for i in range(118)] + ["random"],
        "sample_rates": [8000, 24000, 48000],
        "ssml": True,
    },
    # German V3
    "v3_de": {
        "lang": "de",
        "url": "https://models.silero.ai/models/tts/de/v3_de.pt",
        "speakers": ["eva_k", "karlsson", "random"],
        "sample_rates": [8000, 24000, 48000],
        "ssml": True,
    },
    # Spanish V3
    "v3_es": {
        "lang": "es",
        "url": "https://models.silero.ai/models/tts/es/v3_es.pt",
        "speakers": ["es_0", "es_1", "es_2", "random"],
        "sample_rates": [8000, 24000, 48000],
        "ssml": True,
    },
    # French V3
    "v3_fr": {
        "lang": "fr",
        "url": "https://models.silero.ai/models/tts/fr/v3_fr.pt",
        "speakers": [f"fr_{i}" for i in range(6)] + ["random"],
        "sample_rates": [8000, 24000, 48000],
        "ssml": True,
    },
    # Cyrillic V4 (multi-language cyrillic)
    "v4_cyrillic": {
        "lang": "cyrillic",
        "url": "https://models.silero.ai/models/tts/cyr/v4_cyrillic.pt",
        "speakers": [],  # many speakers, dynamic
        "sample_rates": [8000, 24000, 48000],
        "ssml": True,
    },
    # Ukrainian V4
    "v4_ua": {
        "lang": "ua",
        "url": "https://models.silero.ai/models/tts/ua/v4_ua.pt",
        "speakers": ["mykyta", "random"],
        "sample_rates": [8000, 24000, 48000],
        "ssml": True,
    },
    # Uzbek V4
    "v4_uz": {
        "lang": "uz",
        "url": "https://models.silero.ai/models/tts/uz/v4_uz.pt",
        "speakers": ["dilnavoz"],
        "sample_rates": [8000, 24000, 48000],
        "ssml": True,
    },
}


class ModelManager:
    """Thread-safe manager for loading and caching Silero TTS models."""

    def __init__(self, models_dir: str, torch_threads: int = 4):
        self._models_dir = Path(models_dir)
        self._models_dir.mkdir(parents=True, exist_ok=True)
        self._loaded: dict[str, object] = {}
        self._lock = threading.Lock()

        torch.set_num_threads(torch_threads)
        self._device = torch.device("cpu")

    @property
    def available_models(self) -> list[str]:
        return list(MODEL_REGISTRY.keys())

    def get_model_info(self, model_id: str) -> dict | None:
        return MODEL_REGISTRY.get(model_id)

    def _model_path(self, model_id: str) -> Path:
        return self._models_dir / f"{model_id}.pt"

    def _download_model(self, model_id: str) -> Path:
        info = MODEL_REGISTRY.get(model_id)
        if info is None:
            raise ValueError(f"Unknown model: {model_id}")

        path = self._model_path(model_id)
        if path.exists():
            logger.info("Model %s already cached at %s", model_id, path)
            return path

        logger.info("Downloading model %s from %s ...", model_id, info["url"])
        torch.hub.download_url_to_file(info["url"], str(path))
        logger.info("Model %s downloaded to %s", model_id, path)
        return path

    def load_model(self, model_id: str) -> object:
        """Load (or return cached) Silero TTS model."""
        with self._lock:
            if model_id in self._loaded:
                return self._loaded[model_id]

            path = self._download_model(model_id)
            logger.info("Loading model %s ...", model_id)
            model = torch.package.PackageImporter(str(path)).load_pickle(
                "tts_models", "model"
            )
            model.to(self._device)
            self._loaded[model_id] = model
            logger.info("Model %s loaded successfully", model_id)
            return model

    def preload(self, model_ids: list[str]) -> None:
        """Preload a list of models at startup."""
        for mid in model_ids:
            mid = mid.strip()
            if mid:
                self.load_model(mid)

    def synthesize(
        self,
        model_id: str,
        text: str,
        speaker: str,
        sample_rate: int = 48000,
        ssml: bool = False,
    ) -> torch.Tensor:
        """Run TTS inference and return raw audio tensor."""
        model = self.load_model(model_id)

        if ssml:
            audio = model.apply_tts(
                ssml_text=text,
                speaker=speaker,
                sample_rate=sample_rate,
            )
        else:
            audio = model.apply_tts(
                text=text,
                speaker=speaker,
                sample_rate=sample_rate,
            )
        return audio


# Singleton
model_manager = ModelManager(
    models_dir=settings.models_dir,
    torch_threads=settings.torch_threads,
)
