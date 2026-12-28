"""smoke_test.py · load_test.py 공통: 화면 대신 HTTP로 세션 1개를 처음부터 끝까지 진행한다.

흐름 (화면 버튼과 같음)
    Django 세션 만들기(B3-2) → 추론 서버 세션 시작(B3-4) → 영상 프레임 전송(B3-7)
    → [중지](B4-2, HTTP 202) → 저장 완료까지 기다리기(B4-5)
캡처 에이전트 없이 이 도구가 직접 영상 파일을 보낸다 (같은 영상 = 같은 조건으로 반복 실험).
"""
import time

import cv2
import requests

JPEG_QUALITY = 80
SEND_WIDTH = 640
HTTP = requests.Session()  # 연결 재사용 (OPT-5): 프레임마다 새 TCP 연결 → 원거리 서버에서 왕복 2~3회 추가


def get_json(url):
    """GET → (상태코드, JSON). 응답이 JSON이 아니면 None."""
    res = HTTP.get(url, timeout=5)
    try:
        return res.status_code, res.json()
    except ValueError:
        return res.status_code, None


def server_url(django, name):
    """Django에 등록된 추론 서버 이름(pc · jetson …) → 주소."""
    _, servers = get_json(f"{django}/api/servers/")
    urls = {s["name"]: s["url"].rstrip("/") for s in servers}
    if name not in urls:
        raise SystemExit(f"추론 서버 '{name}'가 없습니다. 등록된 서버: {list(urls)}")
    return urls[name]


def create_session(django, server, action, tag):
    """B3-2. Django에 세션을 만들고 ID를 반환한다. camera_url에는 도구 이름을 적어 화면 세션과 구분한다."""
    body = {"server": server, "action": action, "camera_url": f"tool:{tag}"}
    res = HTTP.post(f"{django}/api/sessions/", json=body, timeout=5)
    res.raise_for_status()
    return res.json()["id"]


def start_ai(ai, sid, action):
    """B3-4. 추론 서버에 세션을 연다."""
    HTTP.post(f"{ai}/sessions/{sid}/start", json={"action": action}, timeout=5).raise_for_status()


def encode_jpeg(frame):
    """가로 640으로 줄이고 JPEG로 압축한다 (캡처 에이전트와 같은 조건)."""
    h, w = frame.shape[:2]
    if w > SEND_WIDTH:
        frame = cv2.resize(frame, (SEND_WIDTH, int(h * SEND_WIDTH / w)))
    return cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])[1].tobytes()


def post_frame(ai, sid, jpg, prev_rtt_ms, seq):
    """프레임 1장 전송 → (HTTP 상태코드, 왕복시간 ms). seq: 보낸 순서 번호 (캡처 에이전트와 같음)."""
    headers = {"Content-Type": "image/jpeg", "X-Frame-Seq": str(seq)}
    if prev_rtt_ms is not None:
        headers["X-Prev-Rtt-Ms"] = f"{prev_rtt_ms:.1f}"
    t0 = time.perf_counter()
    res = HTTP.post(f"{ai}/analyze/{sid}", data=jpg, headers=headers, timeout=10)
    return res.status_code, (time.perf_counter() - t0) * 1000


def stream_video(ai, sid, video, max_s):
    """영상을 실제 카메라처럼 FPS에 맞춰 보낸다 (최대 max_s초). 결과: {sent, ok, failed}."""
    cap = cv2.VideoCapture(video)
    if not cap.isOpened():
        raise SystemExit(f"영상을 열 수 없습니다: {video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    count, rtt, start = {"sent": 0, "ok": 0, "failed": 0}, None, time.perf_counter()
    while time.perf_counter() - start < max_s:
        ok, frame = cap.read()
        if not ok:
            break
        t0 = time.perf_counter()
        count["sent"] += 1
        code, ms = post_frame(ai, sid, encode_jpeg(frame), rtt, count["sent"])
        count["ok" if code == 200 else "failed"] += 1
        rtt = ms if code == 200 else None
        time.sleep(max(0.0, 1 / fps - (time.perf_counter() - t0)))
    cap.release()
    return count


def stop_session(django, sid):
    """B4-2. [중지] → 202(접수)를 기대한다. 상태코드를 반환한다."""
    return HTTP.post(f"{django}/api/sessions/{sid}/stop/", timeout=5).status_code


def wait_saved(django, sid, stopped_at, timeout_s=60):
    """B4-5. DONE 또는 FAILED가 될 때까지 기다린다 → (세션 JSON, [중지]부터 걸린 초).
    제한 시간은 '확인을 시작한 때'부터 센다 (--no-wait은 [중지] 몇 분 뒤에 확인하므로)."""
    deadline = time.perf_counter() + timeout_s
    while True:
        _, sess = get_json(f"{django}/api/sessions/{sid}/")
        if sess["status"] in ("DONE", "FAILED"):
            return sess, round(time.perf_counter() - stopped_at, 2)
        if time.perf_counter() > deadline:
            raise TimeoutError(f"세션 {sid}가 {timeout_s}초 안에 저장되지 않았습니다")
        time.sleep(0.5)


def run_session(django, ai, server, action, video, max_s, tag):
    """세션 1개 전체 진행 → (세션 ID, 전송 결과, [중지] 응답 코드, [중지] 시각)."""
    sid = create_session(django, server, action, tag)
    start_ai(ai, sid, action)
    count = stream_video(ai, sid, video, max_s)
    return sid, count, stop_session(django, sid), time.perf_counter()
