from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = {"env_prefix": "TTS_"}

    host: str = "0.0.0.0"
    port: int = 8000
    workers: int = 1

    # Comma-separated list of model IDs to preload at startup.
    # Available: v5_ru, v3_en, v3_de, v3_es, v3_fr, v4_cyrillic,
    #            v5_cis_base, v5_cis_base_nostress, v5_cis_ext, etc.
    preload_models: str = Field(default="v5_ru")

    # Directory where .pt model files are cached.
    models_dir: str = "/models"

    # Default sample rate for TTS output.
    default_sample_rate: int = 48000

    # Number of CPU threads for torch inference.
    torch_threads: int = 4

    # Default response format.
    default_response_format: str = "opus"


settings = Settings()
