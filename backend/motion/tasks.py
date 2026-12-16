"""Celery 작업: [중지] 후 세션 결과를 저장하고 LED를 켠다."""
import logging

from celery import shared_task
from django.conf import settings

from .metrics import SAVED, observe_end_to_end, observe_wait, timed_save
from .models import Session
from .services import delete_remote, fetch_summary, save_results, send_led

log = logging.getLogger(__name__)


@shared_task
def save_session(session_id):
    """B4-4. 요약 가져오기 → 저장 → (성공 시) 추론 서버 메모리 정리 → LED.
    저장이 실패하면 FAILED로 표시하고 추론 서버의 결과는 남겨 둔다 (다시 저장 가능)."""
    sess = Session.objects.get(pk=session_id)
    observe_wait(sess.ended_at, settings.SAVE_DELAY_S)
    try:
        with timed_save("total"):
            with timed_save("fetch"):
                summary = fetch_summary(sess)
            with timed_save("db"):
                save_results(sess, summary)
            delete_remote(sess)
        success = summary["rep_count"] > 0
        SAVED.labels("success").inc()
        log.info("세션 %s 저장 완료 (회차 %s)", session_id, summary["rep_count"])
    except Exception:
        log.exception("세션 %s 저장 실패", session_id)
        Session.objects.filter(pk=session_id).update(status="FAILED")
        SAVED.labels("failure").inc()
        success = False
    observe_end_to_end(sess.ended_at)
    send_led(success)
