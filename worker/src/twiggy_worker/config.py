"""Worker runtime configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND_ENV_FILE = Path(__file__).resolve().parents[3] / "backend" / ".env"


class WorkerSettings(BaseSettings):
    """Configuration for the Kafka order consumer and outbox relay."""

    model_config = SettingsConfigDict(
        env_file=str(_BACKEND_ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    database_url: str = (
        "postgresql+asyncpg://twiggy:twiggy_dev_password@localhost:5432/twiggy"
    )
    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_client_id: str = "twiggy-worker"
    kafka_topic_prefix: str = "twiggy."
    kafka_consumer_group: str = "twiggy-order-simulator"

    outbox_poll_interval_seconds: float = 1.0
    outbox_batch_size: int = 50
    order_lifecycle_mode: str = "simulator"
    simulation_speed_multiplier: float = 1.0
    simulation_step_seconds: float = 2.0

    @property
    def order_events_topic(self) -> str:
        return f"{self.kafka_topic_prefix}order.events"


@lru_cache(maxsize=1)
def get_worker_settings() -> WorkerSettings:
    """Return cached worker settings instance."""
    return WorkerSettings()
