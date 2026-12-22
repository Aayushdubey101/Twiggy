"""Kafka topic name helpers for Twiggy V1."""

from twiggy.config import get_settings


def order_events_topic(prefix: str | None = None) -> str:
    """Return the Kafka topic name for order lifecycle events."""
    effective_prefix = prefix if prefix is not None else get_settings().kafka_topic_prefix
    return f"{effective_prefix}order.events"
