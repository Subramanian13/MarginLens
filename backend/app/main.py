from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import partial
from typing import Literal

from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .ai.api import ai_router
from .ai.harness import Agent
from .ai.provider import OpenAIProvider, Provider
from .ai.context import load_snapshot
from .benchmarking.api import benchmark_router
from .config import Settings
from .database import Database
from .financial.api import demo_router
from .logging import configure_logging
from .memory.api import memory_router
from .memory.extraction import Extractor
from .observability.api import observability_router
from .observability.service import TraceStore


class HealthStatus(BaseModel):
    status: Literal["ok", "unavailable"]


def create_app(
    settings: Settings | None = None, ai_provider: Provider | None = None, *, database: Database | None = None,
) -> FastAPI:
    settings = settings or Settings()
    database = database or Database(settings)
    logger = configure_logging()
    owned_provider = None
    if ai_provider is None and settings.ai_enabled and settings.openai_api_key:
        key = settings.openai_api_key.get_secret_value().strip()
        if key:
            owned_provider = OpenAIProvider.create(key, settings.ai_request_timeout_seconds)
    agent = Agent(settings, ai_provider or owned_provider, partial(load_snapshot, database.sessions, settings.benchmark_policy))

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        logger.info("Application started")
        try:
            yield
        finally:
            if owned_provider is not None:
                await owned_provider.close()
            database.engine.dispose()
            logger.info("Application stopped")

    app = FastAPI(title="MarginLens API", version="0.1.0", lifespan=lifespan)
    traces = TraceStore(settings, database.sessions)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization"],
    )

    @app.exception_handler(Exception)
    async def unexpected_error(_: Request, error: Exception) -> JSONResponse:
        logger.error("Unhandled application error (%s)", type(error).__name__)
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    @app.get("/health")
    def health() -> HealthStatus:
        return HealthStatus(status="ok")

    @app.get("/ready", responses={503: {"model": HealthStatus}})
    def readiness(response: Response, session: Session = Depends(database.get_session)) -> HealthStatus:
        try:
            session.execute(text("SELECT 1"))
        except SQLAlchemyError as error:
            logger.warning("Database readiness check failed (%s)", type(error).__name__)
            response.status_code = 503
            return HealthStatus(status="unavailable")
        return HealthStatus(status="ok")

    app.include_router(ai_router(agent, traces))
    app.include_router(observability_router(settings, database.get_session))
    app.include_router(memory_router(database.get_session, Extractor(settings, ai_provider or owned_provider, database.sessions), traces))
    app.include_router(demo_router(database.get_session))
    app.include_router(benchmark_router(database.get_session, settings.benchmark_policy))
    return app
