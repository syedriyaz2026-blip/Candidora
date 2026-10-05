from celery import Celery
from celery.signals import heartbeat_sent

from backend.config import settings

app = Celery("jobagent", broker=settings().redis_url, backend=settings().redis_url)
app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_track_started=True,
    broker_connection_retry_on_startup=True,
    broker_connection_max_retries=None,
    broker_pool_limit=20,
    broker_transport_options={"visibility_timeout": 1800},
    task_soft_time_limit=1500,
    task_time_limit=1800,
    worker_max_tasks_per_child=500,
    worker_disable_rate_limits=True,
    result_expires=3600,
    task_default_queue="jobagent",
)


@app.task(name="jobagent.execute")
def execute(task_id):
    from workers.runner import execute_task

    execute_task(task_id)


@heartbeat_sent.connect
def worker_heartbeat(**kwargs):
    from backend.db import SessionLocal
    from scheduler.service import heartbeat

    with SessionLocal() as db:
        heartbeat(db, "worker")
