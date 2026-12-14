"""캡처 에이전트 (PC): 영상(IP Webcam 또는 파일) 프레임을 추론 서버로 보낸다.

지금(B3 1단계): 영상 파일로 테스트 — 세션 시작도 직접 한다.
    python capture/capture.py --video <mp4> --action A008
다음(B3 2단계): Django에서 실행 중 세션을 받아오고 IP Webcam(--url)을 읽는다.
"""
import argparse
import time

import cv2
import requests

JPEG_QUALITY = 80
SEND_WIDTH = 640  # 전송 전 가로 크기 (네트워크 부담 줄이기)


def start_session(server, sid, action):
    """추론 서버에 세션 시작을 요청한다."""
    requests.post(f"{server}/sessions/{sid}/start", json={"action": action}, timeout=5).raise_for_status()


def open_source(src):
    """영상 파일 또는 IP Webcam 주소를 연다."""
    cap = cv2.VideoCapture(src)
    if not cap.isOpened():
        raise SystemExit(f"영상을 열 수 없습니다: {src}")
    return cap


def read_frame(cap):
    """프레임 1장을 읽는다. 끝이면 None."""
    ok, frame = cap.read()
    return frame if ok else None


def encode_jpeg(frame):
    """가로 SEND_WIDTH로 줄여 JPEG 바이트로 만든다."""
    h, w = frame.shape[:2]
    if w > SEND_WIDTH:
        frame = cv2.resize(frame, (SEND_WIDTH, int(h * SEND_WIDTH / w)))
    return cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])[1].tobytes()


def send_frame(server, sid, jpg, prev_rtt_ms):
    """프레임을 보내고 (결과, 왕복시간 ms)를 반환한다."""
    headers = {"Content-Type": "image/jpeg"}
    if prev_rtt_ms is not None:
        headers["X-Prev-Rtt-Ms"] = f"{prev_rtt_ms:.1f}"
    t0 = time.perf_counter()
    res = requests.post(f"{server}/analyze/{sid}", data=jpg, headers=headers, timeout=10)
    res.raise_for_status()
    return res.json(), (time.perf_counter() - t0) * 1000


def print_rep(rep):
    """새 회차 판정 결과를 한 줄로 출력한다."""
    m = rep["metrics"]
    print(f"[{rep['rep_no']:>2}회 {rep['start_s']:>5}~{rep['end_s']:>5}s] {rep['judge']} | 인식 {rep['recognized']} | 유사도 {rep['score']} | "
          f"시점 {rep['view']} | 깊이 {m['depth']} · 무릎 {m['knee_min']}° · 고관절 {m['hip_min']}° | "
          f"{' / '.join(rep['reasons']) or '-'}")


def print_summary(server, sid):
    """세션 요약을 출력한다."""
    s = requests.get(f"{server}/sessions/{sid}/summary", timeout=5).json()
    print(f"\n요약: {s['rep_count']}회 중 OK {s['ok_count']}회 | FPS {s['avg_fps']} | "
          f"판정시간 {s['avg_infer_ms']}ms | 지연 {s['avg_latency_ms']}ms | 서버 {s['server']}")


def run(server, sid, src, fast):
    """영상 끝까지 프레임을 보내고, 회차 결과가 나올 때마다 출력한다."""
    cap = open_source(src)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    shown, rtt = 0, None
    while (frame := read_frame(cap)) is not None:
        t0 = time.perf_counter()
        result, rtt = send_frame(server, sid, encode_jpeg(frame), rtt)
        if result["rep_count"] > shown:
            shown = result["rep_count"]
            print_rep(result["last_rep"])
        if not fast:  # 실제 카메라처럼 영상 FPS에 맞춰 보냄 (1회 길이 판단이 시간 기준이라 기본값)
            time.sleep(max(0.0, 1 / fps - (time.perf_counter() - t0)))
    cap.release()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--server", default="http://localhost:8001")
    p.add_argument("--video", required=True, help="영상 파일 경로 또는 IP Webcam 주소")
    p.add_argument("--action", required=True, choices=["A001", "A008", "A004"])
    p.add_argument("--session", default="test")
    p.add_argument("--fast", action="store_true", help="기다리지 않고 최대 속도로 보내기 (처리량 측정용)")
    a = p.parse_args()
    start_session(a.server, a.session, a.action)
    run(a.server, a.session, a.video, a.fast)
    print_summary(a.server, a.session)


if __name__ == "__main__":
    main()
