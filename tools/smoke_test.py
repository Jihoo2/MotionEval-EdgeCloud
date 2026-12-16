"""Smoke test: 전체 파이프라인이 살아 있는지 1번에 확인한다 (수업 12-2). 모두 통과하면 PASS.

확인 순서
    1. Django /health/  → postgres · redis = ok
    2. 추론 서버 /health → ready = true, 장애 스위치 꺼짐
    3. 지표 주소 3개    → /metrics (Django · 추론 서버), /pipeline-metrics
    4. 세션 1회         → 영상 전송 → [중지] 202 → DONE · 회차 1개 이상

사용 (Django · Celery · 추론 서버가 켜진 상태에서)
    python tools/smoke_test.py --video test_videos/<영상>.mp4 --action A008
"""
import argparse
import sys

import requests

from pipeline_client import get_json, run_session, server_url, wait_saved


def check(name, ok, detail=""):
    """한 줄 결과를 출력하고, 실패하면 바로 종료한다."""
    print(f"[{'OK ' if ok else 'FAIL'}] {name} {detail}")
    if not ok:
        print("\nFAIL")
        sys.exit(1)


def check_health(django, ai):
    """1~2. Django · 추론 서버 상태."""
    code, h = get_json(f"{django}/health/")
    check("Django /health/", code == 200 and h["status"] == "ok", h)
    code, a = get_json(f"{ai}/health")
    check("추론 서버 /health", code == 200 and a["ready"], f"server={a['server']} model={a['model']}")
    off = a.get("faults", {}).get("delay_ms", 0) == 0 and a.get("faults", {}).get("error_rate", 0) == 0
    check("장애 스위치 꺼짐", off, a.get("faults"))


def check_metrics(django, ai):
    """3. Prometheus가 가져갈 주소가 응답하는지."""
    for url, key in [(f"{django}/metrics", "me_http_requests_total"), (f"{django}/pipeline-metrics", "me_dependency_up"),
                     (f"{ai}/metrics", "me_frames_total")]:
        res = requests.get(url, timeout=5)
        check(url, res.status_code == 200 and key in res.text)


def check_session(django, ai, server, action, video, max_s):
    """4. 세션 1회가 끝까지 저장되는지."""
    sid, count, stop_code, stopped_at = run_session(django, ai, server, action, video, max_s, "smoke")
    check(f"세션 {sid} 프레임 전송", count["sent"] > 0 and count["failed"] == 0, count)
    check("[중지] HTTP 202", stop_code == 202, stop_code)
    sess, wait_s = wait_saved(django, sid, stopped_at)
    check("저장 완료 (DONE)", sess["status"] == "DONE", f"{wait_s}초")
    check("회차 1개 이상", (sess["rep_count"] or 0) >= 1, f"{sess['rep_count']}회 · OK {sess['ok_count']}회")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--django", default="http://localhost:8000")
    p.add_argument("--server", default="pc", help="Django에 등록된 추론 서버 이름")
    p.add_argument("--video", required=True)
    p.add_argument("--action", required=True, choices=["A001", "A004", "A008"])
    p.add_argument("--seconds", type=float, default=30, help="영상 최대 전송 시간")
    a = p.parse_args()
    django = a.django.rstrip("/")
    ai = server_url(django, a.server)
    check_health(django, ai)
    check_metrics(django, ai)
    check_session(django, ai, a.server, a.action, a.video, a.seconds)
    print("\nPASS")


if __name__ == "__main__":
    main()
