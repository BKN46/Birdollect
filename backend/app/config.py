"""Application configuration using pydantic-settings."""

from functools import lru_cache
from pathlib import Path
from secrets import token_urlsafe

from pydantic_settings import BaseSettings


BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Application
    app_name: str = "Birdollect"
    debug: bool = False
    secret_key: str = token_urlsafe(32)

    # Database
    database_url: str = "sqlite+aiosqlite:///./birdollect.db"

    # Game constants
    tick_interval_seconds: int = 60  # 1 minute per tick
    max_offline_ticks: int = 480  # 8 hours max offline accumulation
    battery_drain_global_multiplier: float = 1.0
    food_drain_global_multiplier: float = 1.0

    # AI image generation (Doubao Seedream)
    ai_image_enabled: bool = False
    ai_image_api_url: str = "https://ark.cn-beijing.volces.com/api/v3/images/generations"
    ai_image_api_key: str = ""
    ai_render_interval_seconds: int = 30  # How often to check for queued render jobs
    ai_failed_retry_interval_seconds: int = 3600  # Retry failed render jobs every hour

    # Generic LLM integration (OpenAI-compatible chat completions)
    llm_enabled: bool = False
    llm_api_url: str = "https://ark.cn-beijing.volces.com/api/v3/chat/completions"
    llm_api_key: str = ""
    llm_model: str = ""
    llm_timeout_seconds: int = 120

    # Static data path (card art stored under data/birds/{bird_id}/)
    data_dir: Path = Path(__file__).parent.parent.parent / "data"

    model_config = {
        "env_file": str(BACKEND_DIR / ".env"),
        "env_file_encoding": "utf-8",
        "env_prefix": "BIRDOLLECT_",
    }


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
