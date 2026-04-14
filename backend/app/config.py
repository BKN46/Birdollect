"""Application configuration using pydantic-settings."""

from pathlib import Path
from functools import lru_cache

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Application
    app_name: str = "Birdollect"
    debug: bool = False
    secret_key: str = "change-me-in-production"

    # Database
    database_url: str = "sqlite+aiosqlite:///./birdollect.db"

    # Game constants
    tick_interval_seconds: int = 60  # 1 minute per tick
    max_offline_ticks: int = 480  # 8 hours max offline accumulation

    # AI image generation (Doubao Seedream)
    ai_image_enabled: bool = False
    ai_image_api_url: str = "https://ark.cn-beijing.volces.com/api/v3/images/generations"
    ai_image_api_key: str = ""
    ai_render_interval_seconds: int = 30  # How often to check for queued render jobs

    # Static data path (card art stored under data/birds/{bird_id}/)
    data_dir: Path = Path(__file__).parent.parent.parent / "data"

    model_config = {"env_file": ".env", "env_prefix": "BIRDOLLECT_"}


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
