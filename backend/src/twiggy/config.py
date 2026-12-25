"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    """Typed runtime configuration for Twiggy backend."""

    model_config = SettingsConfigDict(
        env_file=str(_BACKEND_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Twiggy"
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
    kafka_client_id: str = "twiggy"
    kafka_topic_prefix: str = "twiggy."

    # Default to local Ollama; switch to gemini, groq, nvidia, openrouter, or openai for deployment.
    llm_provider: str = "ollama"
    llm_model: str = "qwen2.5:7b"
    llm_fast_model: str = ""
    llm_fallback_provider: str = ""
    llm_fallback_model: str = ""
    llm_router_chain: str = ""
    llm_router_cooldown_429_seconds: int = 60
    llm_router_cooldown_5xx_seconds: int = 30
    ollama_base_url: str = "http://localhost:11434/v1"
    gemini_api_key: str = ""
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "openai/gpt-oss-120b"
    nvidia_api_key: str = ""
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"
    nvidia_model: str = "nvidia/nemotron-3-ultra-550b-a55b"
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "openrouter/free"
    openai_api_key: str = ""

    # Voice ordering via Sarvam AI (STT + TTS for Indian languages & Hinglish).
    sarvam_api_key: str = ""
    sarvam_base_url: str = "https://api.sarvam.ai"
    sarvam_stt_model: str = "saaras:v4"
    sarvam_stt_mode: str = "transcribe"
    sarvam_stt_language_code: str = "en-IN"
    sarvam_tts_model: str = "bulbul:v3"
    sarvam_tts_voice: str = "shubh"
    sarvam_tts_language_code: str = "hi-IN"
    sarvam_tts_pace: float = 1.0
    sarvam_tts_sample_rate: int = 24000

    mcp_path: str = "/mcp"
    mcp_allowed_hosts: str = ""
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
