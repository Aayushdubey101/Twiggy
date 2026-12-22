"""Worker entrypoint coordinating outbox relay and Kafka order simulation."""

import asyncio
import contextlib
import logging
import signal

from aiokafka import AIOKafkaProducer

from twiggy.core.logging import configure_logging
from twiggy.database.session import dispose_engine, get_session_factory
from twiggy.modules.events.outbox import publish_pending_outbox_events
from twiggy_worker.config import WorkerSettings, get_worker_settings
from twiggy_worker.consumers.order_consumer import run_order_consumer

logger = logging.getLogger(__name__)


async def run_outbox_relay(
    settings: WorkerSettings,
    stop_event: asyncio.Event,
) -> None:
    """Poll PostgreSQL outbox_events and publish pending messages to Kafka."""
    producer = AIOKafkaProducer(
        bootstrap_servers=settings.kafka_bootstrap_servers,
        client_id=f"{settings.kafka_client_id}-outbox",
    )
    await producer.start()
    logger.info("Outbox relay started (poll=%.1fs)", settings.outbox_poll_interval_seconds)
    session_factory = get_session_factory()
    try:
        while not stop_event.is_set():
            async with session_factory() as session:
                published, failed = await publish_pending_outbox_events(
                    session,
                    producer,
                    batch_size=settings.outbox_batch_size,
                )
            if published or failed:
                logger.info("Outbox batch: published=%d failed=%d", published, failed)
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(
                    stop_event.wait(),
                    timeout=settings.outbox_poll_interval_seconds,
                )
    finally:
        await producer.stop()
        logger.info("Outbox relay stopped")


async def run_worker() -> None:
    """Run outbox relay and Kafka consumer concurrently with graceful shutdown."""
    settings = get_worker_settings()
    configure_logging(level="INFO", log_format="json")
    stop_event = asyncio.Event()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        # Windows event loops do not support add_signal_handler for SIGTERM.
        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(sig, stop_event.set)

    session_factory = get_session_factory()
    try:
        await asyncio.gather(
            run_outbox_relay(settings, stop_event),
            run_order_consumer(settings, session_factory, stop_event),
        )
    finally:
        await dispose_engine()


def main() -> None:
    asyncio.run(run_worker())


if __name__ == "__main__":
    main()
