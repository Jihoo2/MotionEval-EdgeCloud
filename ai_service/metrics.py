"""추론 서버 지표 (Prometheus). 시간 단위: 초. label에는 세션 ID처럼 계속 늘어나는 값을 넣지 않는다."""
import time
from contextlib import contextmanager

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

BUCKETS = (.002, .005, .01, .015, .02, .033, .05, .1, .2, .5, 1)  # 0.033초 = 30fps 한 프레임
FRAMES = Counter("me_frames_total", "분석한 프레임 수", ["detected"])  # detected: yes(사람 찾음) / no
STAGE = Histogram("me_ai_stage_seconds", "프레임 처리 구간 시간", ["stage"], buckets=BUCKETS)  # decode · pose · analyze · frame · delay(실험 C)
ERRORS = Counter("me_analyze_errors_total", "분석 실패 프레임 수", ["reason"])  # simulated(실험 D) · exception
LATENCY = Histogram("me_network_latency_seconds", "캡처 PC ↔ 추론 서버 지연 (왕복 − 판정시간)", buckets=BUCKETS)
REPS = Counter("me_reps_total", "판정한 회차 수", ["action", "judge"])
SESSIONS = Gauge("me_active_sessions", "추론 서버 메모리에 있는 세션 수")
INFO = Gauge("me_model_info", "추론 서버 이름과 모델 파일", ["server", "model"])


@contextmanager
def timed(stage):
    """with 블록 실행 시간을 구간(stage)별로 기록한다."""
    start = time.perf_counter()
    try:
        yield
    finally:
        STAGE.labels(stage).observe(time.perf_counter() - start)


def init_metrics(server, model, actions):
    """첫 프레임 전에도 0 값이 보이도록 미리 만든다 (rate 계산 기준)."""
    INFO.labels(server, model).set(1)
    for stage in ("decode", "pose", "analyze", "frame", "delay"):
        STAGE.labels(stage)
    for reason in ("simulated", "exception"):
        ERRORS.labels(reason)
    for d in ("yes", "no"):
        FRAMES.labels(d)
    for action in actions:
        for judge in ("OK", "NG", "CHECK"):
            REPS.labels(action, judge)


def metrics_body():
    """Prometheus가 가져갈 텍스트와 Content-Type."""
    return generate_latest(), CONTENT_TYPE_LATEST
