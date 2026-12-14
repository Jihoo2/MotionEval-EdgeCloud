"""가짜 IP Webcam: 영상 파일을 IP Webcam 앱과 같은 MJPEG 주소(/video)로 내보낸다.

브라우저와 캡처 에이전트가 같은 프레임을 보도록, 읽기 스레드 하나가 최신 프레임을 모든 접속자에게 나눠 준다.
영상이 끝나면 처음부터 반복한다.

실행
    python tools/fake_ipcam.py --video <mp4> [--port 8090]
화면 IP Webcam 칸: 127.0.0.1 : 8090
"""
import argparse
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2

LATEST = {"jpg": None, "seq": 0}
LOCK = threading.Condition()


def open_video(path):
    """영상 파일을 연다."""
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise SystemExit(f"영상을 열 수 없습니다: {path}")
    return cap


def publish(jpg):
    """최신 프레임을 바꾸고 기다리는 접속자들을 깨운다."""
    with LOCK:
        LATEST["jpg"], LATEST["seq"] = jpg, LATEST["seq"] + 1
        LOCK.notify_all()


def reader_loop(path):
    """영상 FPS에 맞춰 프레임을 읽어 JPEG로 내보낸다 (끝나면 처음부터)."""
    cap = open_video(path)
    period = 1 / (cap.get(cv2.CAP_PROP_FPS) or 30)
    while True:
        t0 = time.perf_counter()
        ok, frame = cap.read()
        if not ok:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            continue
        publish(cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes())
        time.sleep(max(0.0, period - (time.perf_counter() - t0)))


def next_frame(last_seq):
    """새 프레임이 나올 때까지 기다렸다가 (jpg, seq)를 반환한다."""
    with LOCK:
        LOCK.wait_for(lambda: LATEST["seq"] != last_seq)
        return LATEST["jpg"], LATEST["seq"]


class Handler(BaseHTTPRequestHandler):
    """GET /video → MJPEG 스트림."""

    def do_GET(self):
        if self.path != "/video":
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
        self.end_headers()
        seq = 0
        try:
            while True:
                jpg, seq = next_frame(seq)
                self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpg + b"\r\n")
        except (BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, *args):
        pass


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--video", required=True)
    p.add_argument("--port", type=int, default=8090)
    a = p.parse_args()
    threading.Thread(target=reader_loop, args=(a.video,), daemon=True).start()
    print(f"가짜 IP Webcam: http://127.0.0.1:{a.port}/video  ({a.video})")
    ThreadingHTTPServer(("0.0.0.0", a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
