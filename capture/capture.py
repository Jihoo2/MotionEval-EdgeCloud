"""캡처 에이전트 (PC): 영상 프레임을 추론 서버로 보낸다.

에이전트 모드 (B3 2단계, 기본): Django의 실행 중 세션을 기다렸다가, 세션의 IP Webcam 영상을 세션의 추론 서버로 보낸다.
    python capture/capture.py
파일 테스트 모드 (B3 1단계): 영상 파일로 세션을 직접 시작해 결과를 출력한다.
    python capture/capture.py --video <mp4> --action A008
"""
import argparse
import time

import cv2
import requests

JPEG_QUALITY = 80
SEND_WIDTH = 640  # 전송 전 가로 크기 (네트워크 부담 줄이기)
HTTP = requests.Session()  # 연결 재사용 (OPT-5): 프레임마다 새 TCP 연결 → 원거리 서버에서 왕복 2~3회 추가
POLL_S = 0.5  # 세션 확인 간격
CHECK_EVERY_S = 1.0  # 스트리밍 중 세션이 끝났는지 확인하는 간격
SKIPPED = object()  # 추론 서버가 503을 낸 프레임 (버리고 다음 프레임으로)


# ---------- 공통 ----------
def open_source(src):
    """영상 파일 또는 IP Webcam 주소를 연다. 카메라는 버퍼를 1장으로 줄여 지연을 막는다."""
    cap = cv2.VideoCapture(src)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    return cap if cap.isOpened() else None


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


def send_frame(server, sid, jpg, prev_rtt_ms, seq):
    """프레임을 보내고 (결과, 왕복시간 ms)를 반환한다. 세션이 이미 저장·삭제됐으면 (None, None).
    seq: 보낸 순서 번호 (실패해도 증가) → 추론 서버가 회차별 프레임 손실을 계산한다."""
    headers = {"Content-Type": "image/jpeg", "X-Frame-Seq": str(seq)}
    if prev_rtt_ms is not None:
        headers["X-Prev-Rtt-Ms"] = f"{prev_rtt_ms:.1f}"
    t0 = time.perf_counter()
    res = HTTP.post(f"{server}/analyze/{sid}", data=jpg, headers=headers, timeout=10)
    if res.status_code == 404:
        return None, None
    if res.status_code == 503:  # 추론 서버 일시 실패 (실험 D) → 이 프레임만 버리고 계속
        return SKIPPED, None
    res.raise_for_status()
    return res.json(), (time.perf_counter() - t0) * 1000


def print_rep(rep):
    """새 회차 판정 결과를 한 줄로 출력한다."""
    m = rep["metrics"]
    print(f"[{rep['rep_no']:>2}회 {rep['start_s']:>5}~{rep['end_s']:>5}s] {rep['judge']} | 인식 {rep['recognized']} | "
          f"유사도 {rep['score']} | 시점 {rep['view']} | 깊이 {m['depth']} · 무릎 {m['knee_min']}° · "
          f"고관절 {m['hip_min']}° | {' / '.join(rep['reasons']) or '-'}")


# ---------- 에이전트 모드 (B3 2단계) ----------
def get_active_session(django):
    """Django에서 실행 중 세션을 가져온다. 없으면 None."""
    res = HTTP.get(f"{django}/api/sessions/active/", timeout=3)
    return res.json() if res.status_code == 200 else None


def still_active(django, sid):
    """세션이 아직 실행 중인지 확인한다."""
    sess = get_active_session(django)
    return sess is not None and sess["id"] == sid


def stream_session(django, sess):
    """세션이 끝날 때까지 IP Webcam 프레임을 추론 서버로 보낸다."""
    sid, server = str(sess["id"]), sess["server_url"]
    cap = open_source(sess["camera_url"])
    if cap is None:
        print(f"[세션 {sid}] IP Webcam을 열 수 없습니다: {sess['camera_url']}")
        return time.sleep(2)
    print(f"[세션 {sid}] 시작 → {server} ({sess['action']})")
    rtt, shown, last_check, seq = None, 0, time.perf_counter(), 0
    while (frame := read_frame(cap)) is not None:
        seq += 1
        result, rtt = send_frame(server, sid, encode_jpeg(frame), rtt, seq)
        if result is None:  # 추론 서버에서 세션이 끝남
            break
        if result is SKIPPED:
            continue
        if result["rep_count"] > shown:
            shown = result["rep_count"]
            print_rep(result["last_rep"])
        if time.perf_counter() - last_check > CHECK_EVERY_S:
            last_check = time.perf_counter()
            if not still_active(django, sess["id"]):
                break
    cap.release()
    print(f"[세션 {sid}] 종료")


def run_agent(django):
    """실행 중 세션을 기다렸다가 스트리밍하는 것을 계속 반복한다."""
    print(f"캡처 에이전트 대기 중 (Django: {django})")
    while True:
        try:
            sess = get_active_session(django)
            if sess:
                stream_session(django, sess)
            else:
                time.sleep(POLL_S)
        except requests.RequestException as e:
            print(f"연결 오류: {e}")
            time.sleep(2)


# ---------- 파일 테스트 모드 (B3 1단계) ----------
def run_file(server, sid, video, action, fast):
    """영상 파일을 끝까지 보내고 회차 결과와 요약을 출력한다."""
    HTTP.post(f"{server}/sessions/{sid}/start", json={"action": action}, timeout=5).raise_for_status()
    cap = open_source(video)
    if cap is None:
        raise SystemExit(f"영상을 열 수 없습니다: {video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    shown, rtt, seq = 0, None, 0
    while (frame := read_frame(cap)) is not None:
        t0 = time.perf_counter()
        seq += 1
        result, rtt = send_frame(server, sid, encode_jpeg(frame), rtt, seq)
        if result is SKIPPED:
            continue
        if result["rep_count"] > shown:
            shown = result["rep_count"]
            print_rep(result["last_rep"])
        if not fast:  # 실제 카메라처럼 영상 FPS에 맞춰 보냄 (1회 길이 판단이 시간 기준이라 기본값)
            time.sleep(max(0.0, 1 / fps - (time.perf_counter() - t0)))
    cap.release()
    s = HTTP.get(f"{server}/sessions/{sid}/summary", timeout=5).json()
    HTTP.delete(f"{server}/sessions/{sid}", timeout=5)
    print(f"\n요약: {s['rep_count']}회 중 OK {s['ok_count']}회 | FPS {s['avg_fps']} | "
          f"판정시간 {s['avg_infer_ms']}ms | 지연 {s['avg_latency_ms']}ms | 서버 {s['server']}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--django", default="http://localhost:8000", help="에이전트 모드: Django 주소")
    p.add_argument("--video", help="파일 테스트 모드: 영상 파일 경로")
    p.add_argument("--action", choices=["A001", "A008", "A004"], help="파일 테스트 모드: 동작")
    p.add_argument("--server", default="http://localhost:8001", help="파일 테스트 모드: 추론 서버")
    p.add_argument("--session", default="test")
    p.add_argument("--fast", action="store_true", help="파일 테스트 모드: 기다리지 않고 최대 속도로 보내기")
    a = p.parse_args()
    if a.video:
        if not a.action:
            p.error("--video를 쓸 때는 --action이 필요합니다")
        run_file(a.server, a.session, a.video, a.action, a.fast)
    else:
        run_agent(a.django)


if __name__ == "__main__":
    main()
