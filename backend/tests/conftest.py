import os
import subprocess
import sys
from pathlib import Path

import psycopg
import pytest
from urllib.parse import urlparse, urlunparse

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "backend"))

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://dengyu@localhost:5432/cinematic_intelligence_test",
)
# 覆盖开发库，测试一律走测试库（须在导入 app 前设置）
os.environ["DATABASE_URL"] = TEST_DATABASE_URL


def _admin_url(test_url: str) -> str:
    # psycopg 需要标准 libpq 连接串，去掉 SQLAlchemy 的 driver 后缀
    parsed = urlparse(test_url.replace("+psycopg", "", 1))
    return urlunparse(parsed._replace(path="/postgres"))


def _ensure_test_database(test_url: str) -> None:
    dbname = urlparse(test_url).path.lstrip("/")
    with psycopg.connect(_admin_url(test_url), autocommit=True) as conn:
        exists = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (dbname,)
        ).fetchone()
        if not exists:
            conn.execute(f'CREATE DATABASE "{dbname}"')


@pytest.fixture(scope="session", autouse=True)
def _migrate_test_database() -> None:
    _ensure_test_database(TEST_DATABASE_URL)
    env = {**os.environ, "DATABASE_URL": TEST_DATABASE_URL}
    subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "head"],
        cwd=PROJECT_ROOT,
        env=env,
        check=True,
        capture_output=True,
    )
    from app.config import get_settings
    from app.infrastructure.database.base import get_engine, get_session_factory

    get_settings.cache_clear()
    get_engine.cache_clear()
    get_session_factory.cache_clear()


@pytest.fixture(autouse=True)
def _clean_tables() -> None:
    yield
    from sqlalchemy import text

    from app.infrastructure.database.base import get_session_factory

    session = get_session_factory()()
    try:
        session.execute(
            text(
                "TRUNCATE projects, media_assets, analysis_runs, scenes, shots, "
                "frames, model_executions, entities, evidence, entity_occurrences, "
                "observations, sequences, annotations, filmsens_imports, "
                "transcriptions, transcript_segments CASCADE"
            )
        )
        session.commit()
    finally:
        session.close()


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    return TestClient(app)


@pytest.fixture(scope="session")
def test_mov() -> Path:
    path = PROJECT_ROOT / "tests" / "fixtures" / "media" / "test.mov"
    if not path.exists():
        pytest.skip(f"测试素材缺失: {path}")
    return path
