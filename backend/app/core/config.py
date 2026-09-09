from __future__ import annotations
import os
from typing import List, Union
from pydantic import AnyHttpUrl, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Application Info
    APP_NAME: str = "OBSEDIAN"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    # Server settings
    BACKEND_HOST: str = "0.0.0.0"
    BACKEND_PORT: int = 8000
    API_V1_PREFIX: str = "/api/v1"

    # CORS Configuration
    CORS_ORIGINS: Union[List[str], str] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
    ]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: Union[str, List[str]]) -> List[str]:
        if isinstance(v, str) and not v.startswith("["):
            return [i.strip() for i in v.split(",") if i.strip()]
        elif isinstance(v, list):
            return v
        return []

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://obsedian:obsedian_secret@localhost:5432/obsedian_db"

    # Market Data Providers Configuration
    CRYPTO_DATA_PROVIDER: str = "BINANCE"  # Options: BINANCE, SANDBOX
    BINANCE_BASE_URL: str = "https://api.binance.com"
    MARKET_DATA_TIMEOUT_SECONDS: float = 10.0
    MARKET_DATA_MAX_RETRIES: int = 3
    MARKET_DATA_BACKOFF_FACTOR: float = 0.5

    # Optional credentials for future vendor integrations (Never hardcoded)
    BINANCE_API_KEY: str = ""
    BINANCE_SECRET_KEY: str = ""
    ALPACA_API_KEY_ID: str = ""
    ALPACA_SECRET_KEY: str = ""

    # LLM Settings
    LLM_PROVIDER: str = "MOCK"  # Options: MOCK, OPENAI, GEMINI
    LLM_MODEL: str = "mock-analyst-v1"
    OPENAI_API_KEY: str = ""
    GEMINI_API_KEY: str = ""

    # Model config for reading .env
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()
