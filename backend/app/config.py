from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = (
        "postgresql+psycopg://dengyu@localhost:5432/cinematic_intelligence"
    )
    test_database_url: str = (
        "postgresql+psycopg://dengyu@localhost:5432/cinematic_intelligence_test"
    )
    ffprobe_path: str = "/usr/bin/ffprobe"
    ffmpeg_path: str = "/usr/bin/ffmpeg"
    data_dir: Path = PROJECT_ROOT / "data"

    # 超时（秒）—— 原为 media 适配器内硬编码（Phase 8 收编）
    ffprobe_timeout_s: int = 60
    frame_extract_timeout_s: int = 600
    scene_detect_timeout_s: int = 1800
    model_timeout_s: int = 600

    # 并发与模型常驻（Phase 8）
    max_concurrent_model_tasks: int = 1
    max_concurrent_cpu_tasks: int = 2
    model_idle_ttl_s: int = 1800

    app_name: str = "Cinematic Intelligence"
    api_prefix: str = "/api"


@lru_cache
def get_settings() -> Settings:
    return Settings()
