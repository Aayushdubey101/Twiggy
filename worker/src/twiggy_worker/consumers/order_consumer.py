"""Kafka consumer loop for order lifecycle events."""

import asyncio
import logging

from aiokafka import AIOKafkaConsumer
from aiokafka.admin import AIOKafkaAdminClient, NewTopic
from aiokafka.errors import TopicAlreadyExistsError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from twiggy_worker.config import WorkerSettings
from twiggy_worker.processors.order_processor import parse_order_event, process_order_event

logger = logging.getLogger(__name__)


async def ensure_order_topic(settings: WorkerSettings) -> None:
    """Create the order events topic if missing so a fresh broker boots cleanly."""
    admin = AIOKafkaAdminClient(
        bootstrap_servers=settings.kafka_bootstrap_servers,
        client_id=f"{settings.kafka_client_id}-admin",
    )
    await admin.start()
    try:
        topic = NewTopic(
            name=settings.order_events_topic,
            num_partitions=1,
            replication_factor=1,
        )
        try:
            await admin.create_topics([topic])
            logger.info("Created Kafka topic %s", settings.order_events_topic)
        except TopicAlreadyExistsError:
            pass
    finally:
        await admin.close()


async def run_order_consumer(
    settings: WorkerSettings,
    session_factory: async_sessionmaker[AsyncSession],
    stop_event: asyncio.Event,
) -> None:
    """Consume order events from Kafka until `stop_event` is set."""
    await ensure_order_topic(settings)
    consumer = AIOKafkaConsumer(
        settings.order_events_topic,
        bootstrap_servers=settings.kafka_bootstrap_servers,
        group_id=settings.kafka_consumer_group,
        client_id=settings.kafka_client_id,
        auto_offset_reset="earliest",
        enable_auto_commit=True,
    )
    await consumer.start()
    logger.info("Kafka order consumer subscribed to %s", settings.order_events_topic)
    active_tasks: set[asyncio.Task[list[str]]] = set()
    try:
        while not stop_event.is_set():
            records = await consumer.getmany(timeout_ms=1000, max_records=10)
            for messages in records.values():
                for message in messages:
                    if message.value is None:
                        continue
                    envelope = parse_order_event(message.value)
                    if envelope is None:
                        continue
                    task = asyncio.create_task(
                        process_order_event(
                            session_factory,
                            envelope,
                            lifecycle_mode=settings.order_lifecycle_mode,
                            speed_multiplier=settings.simulation_speed_multiplier,
                        )
                    )
                    active_tasks.add(task)
                    task.add_done_callback(active_tasks.discard)
    finally:
        for task in list(active_tasks):
            task.cancel()
        await consumer.stop()
        logger.info("Kafka order consumer stopped")
