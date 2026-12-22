"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime configuration for Twiggy V1 backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Twiggy V1"
    app_env: str = "development"
    app_debug: bool = False
    log_level: str = "INFO"
    log_format: str = "json"

    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    auth_secret_key: str = Field(default="change-me-to-a-long-random-secret")
    access_token_expire_minutes: int = 60
    eval_token_expire_minutes: int = 120

    database_url: str = (
        "postgresql+asyncpg://twiggy:twiggy_dev_password@localhost:5432/twiggy"
    )
    db_pool_size: int = 20
    db_max_overflow: int = 40
    db_pool_timeout_seconds: int = 15
    redis_url: str = "redis://localhost:6379/0"

    rate_limit_enabled: bool = True
    rate_limit_default_per_minute: int = 120
    rate_limit_auth_per_minute: int = 30

    typesense_host: str = "localhost"
    typesense_port: int = 8108
    typesense_protocol: str = "http"
    typesense_api_key: str = "twiggy_dev_typesense_key"
    typesense_collection_prefix: str = "twiggy_"

    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_client_id: str = "twiggy-v1"
    kafka_topic_prefix: str = "twiggy."

    # Default to local Ollama; switch to gemini, groq, or openai for deployment.
    llm_provider: str = "ollama"
    llm_model: str = "qwen2.5:7b"
    ollama_base_url: str = "http://localhost:11434/v1"
    gemini_api_key: str = ""
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    openai_api_key: str = ""

    mcp_path: str = "/mcp"
    confirmation_ttl_seconds: int = 600
    high_value_approval_threshold_paise: int = 200000
    order_lifecycle_mode: str = "simulator"
    simulation_speed_multiplier: float = 1.0

    @field_validator("log_level")
    @classmethod
    def normalize_log_level(cls, value: str) -> str:
        return value.upper().strip()

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
