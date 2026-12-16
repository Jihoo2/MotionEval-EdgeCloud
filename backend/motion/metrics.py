"""Django · Celery 지표 (Prometheus). 시간 단위: 초. label에 세션 ID는 넣지 않는다."""
import time
from contextlib import contextmanager

from django.http import HttpResponse
from django.utils import timezone
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

BUCKETS = (.005, .01, .025, .05, .1, .25, .5, 1, 2.5, 5, 10, 30)
HTTP_COUNT = Counter("me_http_requests_total", "Django API 요청 수", ["route", "method", "status"])
HTTP_TIME = Histogram("me_http_duration_seconds", "Django API 응답 시간", ["route", "method"], buckets=BUCKETS)
SAVE_STAGE = Histogram("me_save_stage_seconds", "B4 저장 작업 구간 시간", ["stage"], buckets=BUCKETS)  # fetch · db · total · queue_wait(M04) · end_to_end(M06)
SAVED = Counter("me_sessions_saved_total", "저장 작업 결과", ["outcome"])  # success · failure
LED = Counter("me_led_signals_total", "라즈베리파이 LED 신호", ["result"])  # success · fail · skipped · error


def observe_wait(ended_at, delay_s):
    """M04 작업 대기시간: [중지] 후 Worker가 작업을 시작하기까지. 일부러 둔 대기(SAVE_DELAY_S)는 뺀다."""
    SAVE_STAGE.labels("queue_wait").observe(max(0.0, (timezone.now() - ended_at).total_seconds() - delay_s))


def observe_end_to_end(ended_at):
    """M06 전체 완료시간: [중지] ~ 저장 끝 (성공 · 실패 모두)."""
    SAVE_STAGE.labels("end_to_end").observe((timezone.now() - ended_at).total_seconds())


@contextmanager
def timed_save(stage):
    """B4 저장 구간 시간을 기록한다."""
    start = time.perf_counter()
    try:
        yield
    finally:
        SAVE_STAGE.labels(stage).observe(time.perf_counter() - start)


def route_of(request):
    """URL 패턴으로 묶는다 (/api/sessions/7/ → api/sessions/<int:pk>/). API가 아니면 None."""
    match = getattr(request, "resolver_match", None)
    if not request.path.startswith("/api/") or match is None:
        return None
    return match.route


class HttpMetricsMiddleware:
    """/api/ 요청 수와 응답 시간을 기록한다 (화면·정적 파일·/metrics 제외)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start = time.perf_counter()
        response = self.get_response(request)
        route = route_of(request)
        if route:
            method = request.method if request.method in ("GET", "POST") else "OTHER"
            HTTP_COUNT.labels(route, method, str(response.status_code)).inc()
            HTTP_TIME.labels(route, method).observe(time.perf_counter() - start)
        return response


def init_metrics():
    """첫 작업 전에도 0 값이 보이도록 미리 만든다."""
    for stage in ("fetch", "db", "total", "queue_wait", "end_to_end"):
        SAVE_STAGE.labels(stage)
    for outcome in ("success", "failure"):
        SAVED.labels(outcome)
    for result in ("success", "fail", "skipped", "error"):
        LED.labels(result)


def metrics_view(request):
    """Django 프로세스의 지표."""
    init_metrics()
    return HttpResponse(generate_latest(), content_type=CONTENT_TYPE_LATEST)
