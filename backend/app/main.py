"""
AppointmentAI FastAPI Application Entry Point
"""
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.database import engine, Base
from app.api.v1.router import api_router

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: startup and shutdown events."""
    logger.info("AppointmentAI starting up", env=settings.APP_ENV)
    # Tables are managed by Alembic; just log connection readiness
    yield
    logger.info("AppointmentAI shutting down")


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        description="Multi-Tenant AI Voice Appointment Booking SaaS — Clinic First",
        version="0.1.0",
        docs_url="/docs" if settings.APP_DEBUG else None,
        redoc_url="/redoc" if settings.APP_DEBUG else None,
        lifespan=lifespan,
    )

    # CORS (supports comma-separated FRONTEND_URL plus ngrok dev tunnels when APP_DEBUG=true)
    allowed_origins = [o.strip() for o in settings.FRONTEND_URL.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        #allow_origin_regex=r"https://.*\.ngrok(-free)?\.(app|dev|io)" if settings.APP_DEBUG else None,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Main API router
    app.include_router(api_router, prefix="/api/v1")

    @app.get("/health")
    async def health():
        return {"status": "ok", "app": settings.APP_NAME}

    return app


app = create_app()
