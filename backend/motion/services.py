"""B4 저장 단계: FastAPI 요약 가져오기 → DB 저장 → 라즈베리파이 LED. 함수 하나가 한 단계."""
import base64
import logging

import requests
from django.conf import settings
from django.core.files.base import ContentFile
from django.db import transaction

from .metrics import LED
from .models import RepResult

log = logging.getLogger(__name__)
REP_FIELDS = ["rep_no", "recognized", "score", "view", "judge", "reasons", "metrics", "start_s", "end_s"]


def fetch_summary(sess):
    """추론 서버에서 세션 요약(회차 결과 + 평균 성능)을 가져온다."""
    url = f"{settings.INFER_SERVERS_INTERNAL[sess.server]}/sessions/{sess.id}/summary"
    res = requests.get(url, timeout=10)
    res.raise_for_status()
    return res.json()


def save_rep(sess, r):
    """회차 결과 1개와 대표 프레임 이미지를 저장한다."""
    rep = RepResult(session=sess, keypoints=r.get("keypoints"), **{k: r[k] for k in REP_FIELDS})
    if r.get("keyframe"):
        rep.keyframe.save(f"s{sess.id}_r{r['rep_no']}.jpg", ContentFile(base64.b64decode(r["keyframe"])), save=False)
    rep.save()


@transaction.atomic
def save_results(sess, summary):
    """세션 평균값과 회차별 결과를 저장한다."""
    for r in summary["reps"]:
        save_rep(sess, r)
    for key in ("rep_count", "ok_count", "avg_fps", "avg_infer_ms", "avg_latency_ms"):
        setattr(sess, key, summary[key])
    sess.model = summary.get("model", "")
    sess.status = "DONE"
    sess.save()


def delete_remote(sess):
    """저장이 끝난 세션을 추론 서버 메모리에서 지운다."""
    requests.delete(f"{settings.INFER_SERVERS_INTERNAL[sess.server]}/sessions/{sess.id}", timeout=5)


def send_led(success):
    """라즈베리파이에 추론 성공/실패를 보낸다. RPI_URL이 없으면 건너뜀."""
    result = "success" if success else "fail"
    if not settings.RPI_URL:
        log.info("RPI_URL 없음 → LED 전송 생략 (result=%s)", result)
        LED.labels("skipped").inc()
        return
    try:
        requests.post(f"{settings.RPI_URL}/led", json={"result": result}, timeout=3)
        LED.labels(result).inc()
    except requests.RequestException as e:
        log.warning("LED 전송 실패: %s", e)
        LED.labels("error").inc()
