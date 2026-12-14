"""Celery 작업: [중지] 후 세션 결과를 저장하고 LED를 켠다."""
import logging

from celery import shared_task

from .models import Session
from .services import fetch_summary, save_results, send_led

log = logging.getLogger(__name__)


@shared_task
def save_session(session_id):
    """B4-4. 요약 가져오기 → 저장 → LED (회차가 1개 이상 저장되면 성공)."""
    sess = Session.objects.get(pk=session_id)
    try:
        summary = fetch_summary(sess)
        save_results(sess, summary)
        success = summary["rep_count"] > 0
    except Exception:
        log.exception("세션 %s 저장 실패", session_id)
        Session.objects.filter(pk=session_id).update(status="DONE")
        success = False
    send_led(success)
    log.info("세션 %s 저장 완료 (success=%s)", session_id, success)
