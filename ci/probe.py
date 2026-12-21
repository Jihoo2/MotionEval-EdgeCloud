"""CI 자동 검사: 추론 서버 컨테이너가 실제로 동작하는지 확인한다 (수업 14 STEP 4-5).

확인 순서 (하나라도 실패하면 종료 코드 1 → GitHub Actions 실패 → 배포 차단)
    1. /health 가 준비될 때까지 기다림 (모델 로딩 시간 포함, 최대 180초)
    2. ready = true, 동작 3개(A001 · A004 · A008) 템플릿 로드, 장애 스위치 꺼짐
    3. 세션 시작 → 테스트 영상(ci/fixtures/A008_side.mp4) 프레임 전송 → 응답 형식 확인
    4. 요약: 사람 검출 90% 이상, 회차 1개 이상, 판정은 OK · NG · CHECK 중 하나
    5. /metrics 에 me_frames_total 이 있음 (Prometheus 수집 가능)

사용: python3 ci/probe.py 28001            (포트만 받음)
필요 라이브러리: pip install requests opencv-python-headless numpy
"""
import sys
import time
from pathlib import Path

import cv2
import requests

VIDEO = Path(__file__).resolve().parent / "fixtures" / "A008_side.mp4"
ACTION = "A008"
SID = "ci-probe"
WAIT_READY_S = 180
MIN_DETECT_RATIO = 0.9
JUDGES = {"OK", "NG", "CHECK"}


def check(name, ok, detail=""):
    """한 줄 결과를 출력하고, 실패하면 종료 코드 1로 끝낸다."""
    print(f"[{'OK ' if ok else 'FAIL'}] {name} {detail}", flush=True)
    if not ok:
        print("\nFAIL")
        sys.exit(1)


def wait_ready(base):
    """/health 가 ready=true 를 줄 때까지 2초 간격으로 기다린다. 마지막 응답을 반환한다."""
    deadline = time.time() + WAIT_READY_S
    while time.time() < deadline:
        try:
            h = requests.get(f"{base}/health", timeout=3).json()
            if h.get("ready"):
                return h
        except (requests.RequestException, ValueError):
            pass  # 아직 서버가 뜨는 중
        time.sleep(2)
    return None


def check_health(h):
    """2. 모델 · 템플릿 · 장애 스위치."""
    check("서버 준비 (/health ready)", h is not None, "" if h else f"{WAIT_READY_S}초 안에 준비되지 않음")
    check("동작 템플릿 3개", set(h["templates"]) == {"A001", "A004", "A008"}, list(h["templates"]))
    f = h.get("faults", {})
    check("장애 스위치 꺼짐", f.get("delay_ms") == 0 and f.get("error_rate") == 0, f)


def send_frames(base):
    """3. 테스트 영상을 FPS에 맞춰 보낸다 (회차는 도착 시각 기준). 결과: (보낸 수, 사람 검출 수)."""
    cap = cv2.VideoCapture(str(VIDEO))
    check("테스트 영상 열기", cap.isOpened(), str(VIDEO))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    sent = detected = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t0 = time.perf_counter()
        jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])[1].tobytes()
        sent += 1
        res = requests.post(f"{base}/analyze/{SID}", data=jpg, timeout=30,
                            headers={"Content-Type": "image/jpeg", "X-Frame-Seq": str(sent)})
        check_frame_response(res, sent)
        detected += res.json()["keypoints"] is not None
        time.sleep(max(0.0, 1 / fps - (time.perf_counter() - t0)))
    cap.release()
    return sent, detected


def check_frame_response(res, n):
    """프레임 응답 형식: 200 + 필수 필드. 실패할 때만 출력한다 (프레임이 수백 장이므로)."""
    if res.status_code != 200 or not {"keypoints", "rep_count", "infer_ms"} <= res.json().keys():
        check(f"프레임 {n} 응답", False, f"{res.status_code} {res.text[:200]}")


def check_summary(base, sent, detected):
    """4. 사람 검출 비율 · 회차 · 판정 값."""
    check("프레임 전송", sent > 0, f"{sent}장")
    check("사람 검출 90% 이상", detected / sent >= MIN_DETECT_RATIO, f"{detected}/{sent}")
    s = requests.get(f"{base}/sessions/{SID}/summary", timeout=10).json()
    check("회차 1개 이상", s["rep_count"] >= 1, f"{s['rep_count']}회 · OK {s['ok_count']}회 (GPU 기준 4회 · OK 2회)")
    judges = {r["judge"] for r in s["reps"]}
    check("판정 값 (OK · NG · CHECK)", judges <= JUDGES, sorted(judges))
    print(f"      FPS {s['avg_fps']} · 판정시간 평균 {s['avg_infer_ms']}ms (CPU)")


def main():
    base = f"http://127.0.0.1:{int(sys.argv[1])}"
    check_health(wait_ready(base))
    res = requests.post(f"{base}/sessions/{SID}/start", json={"action": ACTION}, timeout=10)
    check("세션 시작", res.status_code == 200, res.status_code)
    check_summary(base, *send_frames(base))
    check("/metrics", "me_frames_total" in requests.get(f"{base}/metrics", timeout=10).text)
    requests.delete(f"{base}/sessions/{SID}", timeout=10)
    print("\nPASS")


if __name__ == "__main__":
    main()
