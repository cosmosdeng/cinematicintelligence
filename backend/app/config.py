from functools import lru_cache
from pathlib import Path
import shutil
import sys

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def default_ffmpeg_path() -> str:
    """Windows 原生走 PATH 中的 Gyan FFmpeg；POSIX 坚持 /usr/bin 防 PATH 遮蔽。"""
    if sys.platform == "win32":
        return shutil.which("ffmpeg") or "ffmpeg"
    return "/usr/bin/ffmpeg"


def default_ffprobe_path() -> str:
    if sys.platform == "win32":
        return shutil.which("ffprobe") or "ffprobe"
    return "/usr/bin/ffprobe"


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
    ffprobe_path: str = default_ffprobe_path()
    ffmpeg_path: str = default_ffmpeg_path()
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
    # FilmSens 上游交接：token 为空时仅适合本机 localhost；设置后请求须带
    # X-Filmsens-Token。allowed_root 非空时只允许导入该目录下的源媒体。
    filmsens_import_token: str | None = None
    filmsens_import_allowed_root: Path | None = None
    # 导入成功后自动串行运行人物关联与影视分析（一键完整工作流）。
    filmsens_auto_downstream: bool = True

    app_name: str = "Cinematic Intelligence"
    api_prefix: str = "/api"


@lru_cache
def get_settings() -> Settings:
    return Settings()
