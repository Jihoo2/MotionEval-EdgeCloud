"""GET /health/ — Django가 요청을 받을 수 있는 상태인지 (PostgreSQL · Redis 연결) 확인한다.

추론 서버(FastAPI)는 일부러 확인하지 않는다: 추론 서버가 꺼져도 이력 조회(B5)는 되어야 하기 때문.
추론 서버 상태는 추론 서버의 /health 와 Prometheus up{job="ai"} 로 본다.
"""
from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from redis import Redis


def postgres_ok():
    """DB에 SELECT 1이 되면 True."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return True
    except Exception:
        return False


def redis_ok():
    """Redis(Celery 브로커)에 PING이 되면 True."""
    try:
        with Redis.from_url(settings.CELERY_BROKER_URL, socket_connect_timeout=2, socket_timeout=2) as client:
            return bool(client.ping())
    except Exception:
        return False


def health(request):
    """모두 정상이면 200 {"status": "ok", ...}, 하나라도 실패하면 503."""
    checks = {"postgres": "ok" if postgres_ok() else "error", "redis": "ok" if redis_ok() else "error"}
    ok = all(v == "ok" for v in checks.values())
    return JsonResponse({"status": "ok" if ok else "error", **checks}, status=200 if ok else 503)
