"""B4 저장 단계: FastAPI 요약 가져오기 → DB 저장 → 라즈베리파이 LED. 함수 하나가 한 단계."""
import logging

import requests
from django.conf import settings
from django.db import transaction

from .models import RepResult

log = logging.getLogger(__name__)
REP_FIELDS = ["rep_no", "recognized", "score", "view", "judge", "reasons", "metrics", "start_s", "end_s"]


def fetch_summary(sess):
    """추론 서버에서 세션 요약(회차 결과 + 평균 성능)을 가져온다."""
    url = f"{settings.INFER_SERVERS[sess.server]}/sessions/{sess.id}/summary"
    res = requests.get(url, timeout=10)
    res.raise_for_status()
    return res.json()


@transaction.atomic
def save_results(sess, summary):
    """세션 평균값과 회차별 결과를 저장한다."""
    RepResult.objects.bulk_create(
        [RepResult(session=sess, **{k: r[k] for k in REP_FIELDS}) for r in summary["reps"]])
    for key in ("rep_count", "ok_count", "avg_fps", "avg_infer_ms", "avg_latency_ms"):
        setattr(sess, key, summary[key])
    sess.status = "DONE"
    sess.save()


def send_led(success):
    """라즈베리파이에 추론 성공/실패를 보낸다. RPI_URL이 없으면 건너뜀."""
    if not settings.RPI_URL:
        log.info("RPI_URL 없음 → LED 전송 생략 (result=%s)", "success" if success else "fail")
        return
    try:
        requests.post(f"{settings.RPI_URL}/led", json={"result": "success" if success else "fail"}, timeout=3)
    except requests.RequestException as e:
        log.warning("LED 전송 실패: %s", e)
