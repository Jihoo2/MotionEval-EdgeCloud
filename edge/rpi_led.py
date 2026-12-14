"""라즈베리파이 LED 서버: POST /led {"result": "success" | "fail"} → 초록/빨강 LED를 2초 켠다.

라즈베리파이: gpiozero로 실제 LED (초록 GPIO17, 빨강 GPIO27)
PC 시험:      gpiozero가 없으면 터미널에 [가상 LED]로 출력
실행: python edge/rpi_led.py [--port 5000]
"""
import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

GREEN_PIN, RED_PIN, ON_S = 17, 27, 2.0


def make_leds():
    """실제 LED를 만든다. gpiozero가 없으면 None (가상 LED)."""
    try:
        from gpiozero import LED
        return {"success": LED(GREEN_PIN), "fail": LED(RED_PIN)}
    except Exception:
        return None


LEDS = make_leds()


def blink(result):
    """결과에 맞는 LED를 ON_S초 켠다."""
    if LEDS is None:
        print(f"[가상 LED] {'초록 (추론 성공)' if result == 'success' else '빨강 (추론 실패)'}")
        return
    led = LEDS[result]
    led.on()
    threading.Timer(ON_S, led.off).start()


class Handler(BaseHTTPRequestHandler):
    """POST /led 만 받는다."""

    def do_POST(self):
        if self.path != "/led":
            return self.send_error(404)
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        result = body.get("result")
        if result not in ("success", "fail"):
            return self.send_error(400, "result must be success or fail")
        blink(result)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"ok": true}')


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=5000)
    a = p.parse_args()
    print(f"LED 서버 :{a.port} ({'실제 GPIO' if LEDS else '가상 LED'})")
    ThreadingHTTPServer(("0.0.0.0", a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
