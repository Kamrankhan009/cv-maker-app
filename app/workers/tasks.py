import logging
from uuid import UUID

from arq.connections import RedisSettings

from app.core.config import get_settings
from app.core.db import AsyncSessionLocal
from app.services.template_service import run_template_extraction

logger = logging.getLogger(__name__)
settings = get_settings()


async def extract_template(ctx, template_id: str) -> dict:
    async with AsyncSessionLocal() as db:
        template = await run_template_extraction(db, UUID(template_id))
        return {
            "template_id": str(template.id),
            "status": template.status,
            "confidence": template.confidence,
        }


class WorkerSettings:
    functions = [extract_template]
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    max_jobs = 4
    job_timeout = 300
