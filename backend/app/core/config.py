"""Application settings loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Centralized configuration for Twiggy Genie backend."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    MONGODB_URI: str = "mongodb://localhost:27017"
    DATABASE_NAME: str = "twiggy_genie"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.5-flash-lite"
    JWT_SECRET: str = "change-me-in-local-env-with-32-plus-chars"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    FRONTEND_URL: str = "http://localhost:5173"
    BACKEND_URL: str = "http://localhost:8000"
    MCP_SERVER_URL: str = "http://localhost:8001"
    ENVIRONMENT: str = "development"

    # Evaluation mode: disabled by default in production unless explicitly enabled
    EVAL_MODE_ENABLED: bool | None = None

    # Delivery ETA configuration (explicitly documented, never real-time traffic)
    DELIVERY_SPEED_KMPH: float = 24.0
    DELIVERY_TRAFFIC_BUFFER_MIN: int = 8
    DELIVERY_FALLBACK_TRAVEL_MIN: int = 20

    # Confirmation & order simulator configuration
    CONFIRMATION_TTL_SECONDS: int = 300
    SIMULATOR_STEP_DELAY_SECONDS: float = 0.05

    # Gemini free-tier resilience & conversation limits
    GEMINI_TIMEOUT_SECONDS: float = 30.0
    GEMINI_MAX_RETRIES: int = 2
    CONVERSATION_MAX_MESSAGES: int = 20

    # Security middleware configuration
    RATE_LIMIT_REQUESTS: int = 120
    RATE_LIMIT_WINDOW_SECONDS: int = 60
    MAX_REQUEST_BODY_BYTES: int = 1_048_576

    @property
    def is_eval_enabled(self) -> bool:
        """Enable eval endpoint in non-production unless explicitly overridden."""
        if self.EVAL_MODE_ENABLED is not None:
            return self.EVAL_MODE_ENABLED
        return self.ENVIRONMENT.strip().lower() != "production"

    @property
    def cors_origins(self) -> list[str]:
        """Restrict CORS strictly to the configured frontend origin."""
        origin = self.FRONTEND_URL.strip().rstrip("/")
        return [origin] if origin else []


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
