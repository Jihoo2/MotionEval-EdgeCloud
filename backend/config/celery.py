"""Celery 앱: Redis에서 작업을 받아 motion/tasks.py를 실행한다."""
import os

from celery import Celery
from celery.signals import worker_ready

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
app = Celery("config")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()


@worker_ready.connect
def start_metrics_server(**_):
    """Worker가 준비되면 지표 서버(:9101/metrics)를 연다. --pool=solo로 실행해야 작업 지표가 이 프로세스에 모인다."""
    from prometheus_client import start_http_server

    from motion.metrics import init_metrics
    init_metrics()
    start_http_server(int(os.getenv("CELERY_METRICS_PORT", "9101")))
