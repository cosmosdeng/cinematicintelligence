import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.application.errors import InvalidMediaError, NotFoundError, UseCaseError
from app.config import get_settings
from app.naming import PLATFORM_NAME, PARSER_COMPONENT, UNDERSTANDING_COMPONENT
from app.presentation.api import cinematic, entities, filmsens, media, projects, review, timeline


def _startup() -> None:
    """日志初始化 + 孤儿任务回收（Phase 8）。"""
    from app.application.task_runner import mark_orphan_runs
    from app.infrastructure.database.base import get_session_factory
    from app.infrastructure.database.repositories import SqlAlchemyAnalysisRunRepository
    from app.logging_config import setup_logging

    setup_logging()
    log = logging.getLogger("cinematic.startup")
    session = get_session_factory()()
    try:
        recovered = mark_orphan_runs(SqlAlchemyAnalysisRunRepository(session))
        session.commit()
        if recovered:
            log.warning("recovered %s orphan runs", recovered)
    except Exception:
        session.rollback()
        log.exception("orphan recovery failed")
    finally:
        session.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    _startup()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description=(
            f"{PLATFORM_NAME} platform — {PARSER_COMPONENT} parses the film; "
            f"{UNDERSTANDING_COMPONENT} understands it."
        ),
        lifespan=lifespan,
    )

    app.include_router(projects.router, prefix=settings.api_prefix)
    app.include_router(media.router, prefix=settings.api_prefix)
    app.include_router(timeline.router, prefix=settings.api_prefix)
    app.include_router(entities.router, prefix=settings.api_prefix)
    app.include_router(cinematic.router, prefix=settings.api_prefix)
    app.include_router(review.router, prefix=settings.api_prefix)
    app.include_router(filmsens.router, prefix=settings.api_prefix)

    @app.exception_handler(NotFoundError)
    async def _not_found(request: Request, exc: NotFoundError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(exc)}
        )

    @app.exception_handler(InvalidMediaError)
    async def _invalid_media(request: Request, exc: InvalidMediaError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={"detail": str(exc)},
        )

    @app.exception_handler(UseCaseError)
    async def _use_case_error(request: Request, exc: UseCaseError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_400_BAD_REQUEST, content={"detail": str(exc)}
        )

    @app.get("/healthz")
    def healthz() -> dict:
        return {"status": "ok"}

    return app


app = create_app()


def main() -> None:
    import os

    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=int(os.environ.get("API_PORT", "8000")),
        reload=False,
    )


if __name__ == "__main__":
    main()
