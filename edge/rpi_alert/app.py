"""라즈베리파이 자세 알림 서버 (MotionEval, 수업 16_02 방식).

PC의 Django에서 실행 중 세션을 찾고, 추론 서버에서 최신 회차 판정을 읽어
자세 오류(NG)·판정 보류(CHECK)를 Pi 화면(웹 + 터미널)에 알린다.

연결 (PC에서 SSH 터널, docs/11 참고)
    Pi 127.0.0.1:18000 → PC Django 8000
    Pi 127.0.0.1:18001 → PC 추론 서버 8001
실행 (Pi)
    python3 -u app.py            → 브라우저 http://<Pi>:8080 (PC는 터널로 http://localhost:18080)
"""
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from rules import classify

DJANGO = os.getenv("DJANGO_URL", "http://127.0.0.1:18000")
AI = os.getenv("AI_URL", "http://127.0.0.1:18001")  # pc 서버. aws면 EC2 주소
POLL_S = float(os.getenv("POLL_S", "0.5"))
PORT = int(os.getenv("PORT", "8080"))
HTML = (Path(__file__).parent / "index.html").read_bytes()
COLORS = {"ok": "\033[42m", "ng": "\033[41m", "check": "\033[43m"}

STATE = {"level": "idle", "title": "연결 중", "reasons": [], "session": None, "history": [], "error": None}


def get_json(url):
    """GET → JSON. 204(내용 없음)이면 None."""
    with urlopen(url, timeout=3) as res:
        return None if res.status == 204 else json.load(res)


def active_session():
    """실행 중 세션 ID. 없으면 None."""
    sess = get_json(f"{DJANGO}/api/sessions/active/")
    return sess["id"] if sess else None


def latest_rep(sid):
    """추론 서버의 마지막 회차 결과. 아직 없으면 None."""
    return get_json(f"{AI}/sessions/{sid}/latest").get("last_rep")


def print_alert(level, title, reasons):
    """Pi 모니터(터미널)에 한 줄 알림."""
    color = COLORS.get(level, "")
    print(f"{color} {time.strftime('%H:%M:%S')} {title} \033[0m {' / '.join(reasons)}")


def update(sid, rep):
    """새 회차면 상태·기록을 바꾸고 터미널에 출력한다."""
    if sid != STATE["session"]:
        STATE.update(session=sid, history=[], level="idle", title="운동을 시작하세요", reasons=[])
    if not rep or (STATE["history"] and STATE["history"][0]["rep_no"] == rep["rep_no"]):
        return
    level, title, reasons = classify(rep)
    STATE.update(level=level, title=title, reasons=reasons)
    STATE["history"] = ([{"rep_no": rep["rep_no"], "level": level, "title": title}] + STATE["history"])[:8]
    print_alert(level, title, reasons)


def poll_once():
    """1회 조회: 세션 없음 → 대기, 있음 → 최신 회차 반영."""
    sid = active_session()
    if sid is None:
        if STATE["session"] is not None:
            print(f" {time.strftime('%H:%M:%S')} 세션 {STATE['session']} 종료")
        STATE.update(session=None, level="idle", title="대기 중 (실행 중인 세션 없음)", reasons=[])
        return
    update(sid, latest_rep(sid))


def poll_loop():
    """POLL_S초마다 조회. 연결이 끊기면 화면에 표시하고 계속 시도한다."""
    while True:
        try:
            poll_once()
            STATE["error"] = None
        except (URLError, OSError, ValueError, KeyError) as e:
            STATE.update(level="error", title="PC 연결 끊김 (터널 확인)", error=str(e))
        time.sleep(POLL_S)


class Handler(BaseHTTPRequestHandler):
    """GET / → 화면, GET /state → 현재 상태 JSON."""

    def do_GET(self):
        if self.path == "/state":
            body, ctype = json.dumps(STATE, ensure_ascii=False).encode(), "application/json; charset=utf-8"
        elif self.path == "/":
            body, ctype = HTML, "text/html; charset=utf-8"
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        """접속 로그는 숨긴다 (알림 줄만 보이게)."""


def main():
    threading.Thread(target=poll_loop, daemon=True).start()
    print(f"Pi 자세 알림 :{PORT} | Django {DJANGO} | 추론 서버 {AI}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
