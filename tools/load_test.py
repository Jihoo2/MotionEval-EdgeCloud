"""실험 A~D 실행 도구 (수업 12-5). 같은 영상으로 세션을 N번 진행하고 결과를 표로 남긴다.

실험 (조건은 추론 서버 환경변수로 바꾼다 → docs/10 「실험 A~D」)
    A 정상: python tools/load_test.py --label A --runs 1 --video <mp4> --action A008
    B 연속: python tools/load_test.py --label B --runs 5 --no-wait --video <mp4> --action A008
    C 지연: (AI_DELAY_MS=40 으로 추론 서버 재시작 후) --label C --runs 3
    D 오류: (AI_ERROR_RATE=0.3 으로 추론 서버 재시작 후) --label D --runs 2

--no-wait: 저장 완료를 기다리지 않고 바로 다음 세션 시작 → 저장 작업이 겹쳐 큐 · 대기시간(M03 · M04)이 보인다.
결과: 화면 표 + results/exp_<label>.csv, Grafana에서 볼 시작 · 끝 시각 출력
"""
import argparse
import csv
from datetime import datetime
from pathlib import Path

from pipeline_client import get_json, run_session, server_url, wait_saved

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ["run", "session", "status", "sent", "failed", "rep_count", "ok_count",
          "avg_fps", "avg_infer_ms", "avg_latency_ms", "stop_code", "save_wait_s"]


def run_all(a, django, ai):
    """세션을 runs번 진행한다. --no-wait이면 [중지]만 하고 저장 확인은 마지막에 몰아서 한다."""
    started = []
    for i in range(1, a.runs + 1):
        sid, count, stop_code, stopped_at = run_session(django, ai, a.server, a.action, a.video, a.seconds, f"exp-{a.label}")
        print(f"  {i}/{a.runs} 세션 {sid}: 전송 {count['sent']} · 실패 {count['failed']} · [중지] {stop_code}")
        saved = None if a.no_wait else wait_saved(django, sid, stopped_at)
        started.append((i, sid, count, stop_code, stopped_at, saved))
    return [finish(django, *s) for s in started]


def finish(django, run, sid, count, stop_code, stopped_at, saved):
    """저장 결과까지 합쳐 한 줄로 만든다. save_wait_s = [중지] ~ DONE 확인 (도구 기준 M06)."""
    sess, wait_s = saved or wait_saved(django, sid, stopped_at)
    if saved is None:  # --no-wait: 나중에 몰아서 확인하므로 걸린 시간이 부정확 → Prometheus M06 사용
        wait_s = "-"
    row = {k: sess.get(k) for k in ("status", "rep_count", "ok_count", "avg_fps", "avg_infer_ms", "avg_latency_ms")}
    return {"run": run, "session": sid, **row, "sent": count["sent"], "failed": count["failed"],
            "stop_code": stop_code, "save_wait_s": wait_s}


def print_table(rows):
    """결과 표 출력."""
    print("\n" + " | ".join(FIELDS))
    for r in rows:
        print(" | ".join(str(r[k]) for k in FIELDS))
    sent, failed = sum(r["sent"] for r in rows), sum(r["failed"] for r in rows)
    done = sum(r["status"] == "DONE" for r in rows)
    print(f"\n세션 {len(rows)}개 중 DONE {done} · 프레임 실패율 {failed / sent:.1%} ({failed}/{sent})")


def write_csv(rows, label):
    """results/exp_<label>.csv 저장."""
    path = ROOT / "results" / f"exp_{label}.csv"
    path.parent.mkdir(exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"저장: {path.relative_to(ROOT)}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--label", required=True, help="실험 이름 (A · B · C · D)")
    p.add_argument("--runs", type=int, default=1)
    p.add_argument("--no-wait", action="store_true")
    p.add_argument("--django", default="http://localhost:8000")
    p.add_argument("--server", default="pc")
    p.add_argument("--video", required=True)
    p.add_argument("--action", required=True, choices=["A001", "A004", "A008"])
    p.add_argument("--seconds", type=float, default=30, help="세션 1개당 최대 전송 시간")
    a = p.parse_args()
    django = a.django.rstrip("/")
    ai = server_url(django, a.server)
    _, h = get_json(f"{ai}/health")
    begin = datetime.now()
    print(f"실험 {a.label} 시작 {begin:%H:%M:%S} · 추론 서버 {h['server']} · 장애 설정 {h.get('faults')}")
    rows = run_all(a, django, ai)
    end = datetime.now()
    print_table(rows)
    write_csv(rows, a.label)
    print(f"Grafana 시간 범위: {begin:%Y-%m-%d %H:%M:%S} ~ {end:%Y-%m-%d %H:%M:%S}")


if __name__ == "__main__":
    main()
