from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "idp",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.workers.ingestion", "app.workers.indexing"],
)
celery_app.conf.update(
    task_track_started=True,
    result_expires=3600,
    worker_prefetch_multiplier=1,
)
