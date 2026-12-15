"""수집 시점의 상태: 세션 상태별 개수, 저장 대기 시간, Redis 큐 길이, 의존 서비스 연결 여부."""
import logging

from django.conf import settings
from django.db.models import Count, Min
from django.http import HttpResponse
from django.utils import timezone
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Gauge, generate_latest
from redis import Redis

from .models import Session

log = logging.getLogger(__name__)


def redis_queue_depth():
    """Celery 기본 큐에 쌓여 아직 가져가지 않은 작업 수."""
    with Redis.from_url(settings.CELERY_BROKER_URL, socket_connect_timeout=2, socket_timeout=2) as client:
        return client.llen("celery")


def session_states():
    """상태별 세션 수와 가장 오래 STOPPING(저장 대기) 중인 세션의 대기 시간(초)."""
    rows = {r["status"]: r for r in Session.objects.order_by().values("status").annotate(n=Count("id"), oldest=Min("ended_at"))}
    counts = {s: rows.get(s, {}).get("n", 0) for s, _ in Session.STATUS}
    oldest = rows.get("STOPPING", {}).get("oldest")
    return counts, max(0.0, (timezone.now() - oldest).total_seconds()) if oldest else 0.0


def pipeline_metrics(request):
    """매번 새 registry로 만든다. 조회에 실패한 값은 0으로 꾸미지 않고 빼고, up=0으로 알린다."""
    reg = CollectorRegistry()
    up = Gauge("me_dependency_up", "의존 서비스 조회 성공 여부", ["dependency"], registry=reg)
    try:
        depth = redis_queue_depth()  # 조회가 성공한 뒤에만 지표를 만든다
        Gauge("me_redis_queue_depth", "Celery 큐 대기 작업 수", registry=reg).set(depth)
        up.labels("redis").set(1)
    except Exception:
        up.labels("redis").set(0)
        log.exception("metrics: redis 조회 실패")
    try:
        counts, stopping_age = session_states()
        states = Gauge("me_db_sessions", "상태별 세션 수", ["status"], registry=reg)
        for s, n in counts.items():
            states.labels(s).set(n)
        Gauge("me_db_oldest_stopping_seconds", "저장 대기(STOPPING) 중 가장 오래된 세션의 대기 시간", registry=reg).set(stopping_age)
        up.labels("postgres").set(1)
    except Exception:
        up.labels("postgres").set(0)
        log.exception("metrics: postgres 조회 실패")
    return HttpResponse(generate_latest(reg), content_type=CONTENT_TYPE_LATEST)
