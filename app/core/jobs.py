"""Enqueue background jobs (ARQ) with safe fallbacks."""

from __future__ import annotations

import asyncio
import logging
from uuid import UUID

logger = logging.getLogger(__name__)


async def enqueue_template_extraction(template_id: UUID) -> None:
    """Prefer ARQ/Redis; fall back to in-process background task."""
    from app.core.config import get_settings
    from app.core.db import AsyncSessionLocal
    from app.services.template_service import run_template_extraction

    settings = get_settings()
    try:
        from arq import create_pool
        from arq.connections import RedisSettings

        redis = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        try:
            await redis.enqueue_job("extract_template", str(template_id))
            logger.info("Enqueued template extraction %s via ARQ", template_id)
            return
        finally:
            await redis.close()
    except Exception as exc:
        logger.warning("ARQ enqueue failed (%s); running in-process for %s", exc, template_id)

    async def _bg() -> None:
        try:
            async with AsyncSessionLocal() as db:
                await run_template_extraction(db, template_id)
        except Exception:
            logger.exception("Background template extraction failed for %s", template_id)

    asyncio.create_task(_bg())
