"""
Core application configuration using Pydantic Settings.
All values come from environment variables / .env file.
"""
from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App
    APP_NAME: str = "AppointmentAI"
    APP_ENV: Literal["development", "staging", "production"] = "development"
    APP_DEBUG: bool = True
    APP_SECRET_KEY: str = "change_me_in_production"

    # Database (PostgreSQL only — no Redis)
    DATABASE_URL: str = "postgresql+asyncpg://postgres:password@localhost:5432/appointment_ai"

    # JWT
    JWT_SECRET_KEY: str = "change_me_in_production"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Localisation
    DEFAULT_TIMEZONE: str = "Asia/Kolkata"
    DEFAULT_LANGUAGE: str = "hi"

    # Vapi (Phase 4)
    VAPI_PRIVATE_API_KEY: str = ""
    VAPI_WEBHOOK_SECRET: str = ""
    VAPI_PUBLIC_KEY: str = ""
    VAPI_VOICE_PROVIDER: str = "azure"
    VAPI_VOICE_ID: str = "hi-IN-AaravNeural"
    VAPI_VOICE_MODEL: str = "eleven_flash_v2_5"
    VAPI_VOICE_GENDER: Literal["auto", "male", "female"] = "auto"

    # CORS
    FRONTEND_URL: str = "http://localhost:5173"
    BACKEND_URL: str = "http://localhost:8000"

    # Email (Phase 7)
    EMAIL_PROVIDER: str = ""
    EMAIL_API_KEY: str = ""

    # Encryption key for tenant integration credentials
    ENCRYPTION_KEY: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
