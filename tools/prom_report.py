"""Prometheus에서 성능 지표를 뽑아 표로 출력한다 (docs/10 기준선 · 최적화 전후 비교용).

사용: 분석을 1~2분 돌리는 중(또는 직후)에
    python tools/prom_report.py --window 1m --label baseline
    실험 A~D 직후: python tools/prom_report.py --window 5m --label exp_A
결과는 화면 출력 + results/prom_<label>.csv 저장
"""
import argparse
import csv
import json
import subprocess
import urllib.parse
import urllib.request
from pathlib import Path

PROM = "http://localhost:9090"
STAGES = ("decode", "pose", "analyze", "frame")


def query(expr):
    """PromQL 즉시 조회 → 첫 값(float) 또는 None."""
    url = f"{PROM}/api/v1/query?" + urllib.parse.urlencode({"query": expr})
    with urllib.request.urlopen(url, timeout=5) as res:
        data = json.load(res)["data"]["result"]
    if not data:
        return None
    value = float(data[0]["value"][1])
    return None if value != value else value  # NaN → None


def avg_ms(metric, w, sel=""):
    """히스토그램 평균(ms) = 합계 증가량 ÷ 개수 증가량 (구간 경계에 영향 없는 정확한 평균)."""
    v = query(f"sum(rate({metric}_sum{{{sel}}}[{w}])) / sum(rate({metric}_count{{{sel}}}[{w}]))")
    return None if v is None else v * 1000


def p95_ms(metric, w, sel=""):
    """히스토그램 p95(ms). 구간(bucket) 사이를 보간한 근사값."""
    v = query(f"histogram_quantile(0.95, sum by (le) (rate({metric}_bucket{{{sel}}}[{w}])))")
    return None if v is None else v * 1000


def ai_rows(w):
    """추론 서버: FPS, 구간별 평균·p95, 네트워크 지연, 미검출 비율."""
    rows = [("처리 FPS", query(f"sum(rate(me_frames_total[{w}]))"), "fps")]
    for s in STAGES:
        rows.append((f"{s} 평균", avg_ms("me_ai_stage_seconds", w, f'stage="{s}"'), "ms"))
        rows.append((f"{s} p95", p95_ms("me_ai_stage_seconds", w, f'stage="{s}"'), "ms"))
    rows.append(("네트워크 지연 평균", avg_ms("me_network_latency_seconds", w), "ms"))
    rows.append(("네트워크 지연 p95", p95_ms("me_network_latency_seconds", w), "ms"))
    rows.append(("사람 미검출 비율", query(f'sum(rate(me_frames_total{{detected="no"}}[{w}])) / sum(rate(me_frames_total[{w}]))'), "ratio"))
    return rows


def backend_rows(w):
    """Django · Celery: API 응답 시간·오류율, 저장 시간, 저장 실패."""
    return [
        ("API 응답 평균", avg_ms("me_http_duration_seconds", w), "ms"),
        ("API 응답 p95", p95_ms("me_http_duration_seconds", w), "ms"),
        ("API 5xx 비율", query(f'sum(rate(me_http_requests_total{{status=~"5.."}}[{w}])) / sum(rate(me_http_requests_total[{w}]))'), "ratio"),
        ("저장 전체 평균 (최근 30분)", avg_ms("me_save_stage_seconds", "30m", 'stage="total"'), "ms"),
        ("저장 실패 수 (최근 30분)", query('sum(increase(me_sessions_saved_total{outcome="failure"}[30m]))'), "건"),
    ]


def experiment_rows(w):
    """실험 A~D 지표 M01~M06 (docs/10). w는 실험 시간을 덮도록 (예: 5m)."""
    stop = 'route="api/sessions/<int:pk>/stop/",status="202"'
    return [
        ("M01 저장 접수 (202)", query(f"sum(increase(me_http_requests_total{{{stop}}}[{w}]))"), "건"),
        ("M02 저장 성공", query(f'sum(increase(me_sessions_saved_total{{outcome="success"}}[{w}]))'), "건"),
        ("M02 저장 실패", query(f'sum(increase(me_sessions_saved_total{{outcome="failure"}}[{w}]))'), "건"),
        ("M03 Redis 큐 최대", query(f"max_over_time(me_redis_queue_depth[{w}])"), "건"),
        ("M04 저장 대기 평균", avg_ms("me_save_stage_seconds", w, 'stage="queue_wait"'), "ms"),
        ("M05 프레임 처리 평균", avg_ms("me_ai_stage_seconds", w, 'stage="frame"'), "ms"),
        ("M05 추가 지연 평균 (실험 C)", avg_ms("me_ai_stage_seconds", w, 'stage="delay"'), "ms"),
        ("M06 전체 완료 평균", avg_ms("me_save_stage_seconds", w, 'stage="end_to_end"'), "ms"),
        ("분석 실패율 (실험 D)", query(f"sum(increase(me_analyze_errors_total[{w}])) / "
                                 f"(sum(increase(me_analyze_errors_total[{w}])) + sum(increase(me_frames_total[{w}])))"), "ratio"),
    ]


def resource_rows(w):
    """프로세스별 CPU(%, 코어 1개 = 100%) · 메모리(MB). prometheus_client 기본 지표 사용."""
    rows = []
    for job in ("ai", "django", "celery"):
        cpu = query(f'rate(process_cpu_seconds_total{{job="{job}"}}[{w}])')
        mem = query(f'process_resident_memory_bytes{{job="{job}"}}')
        rows.append((f"{job} CPU", None if cpu is None else cpu * 100, "%"))
        rows.append((f"{job} 메모리", None if mem is None else mem / 2**20, "MB"))
    return rows


def gpu_rows():
    """nvidia-smi로 GPU 사용률·메모리 (없으면 빈 목록)."""
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=5).stdout.strip().splitlines()[0]
    except (OSError, IndexError, subprocess.SubprocessError):
        return []
    util, mem = (float(x) for x in out.split(","))
    return [("GPU 사용률 (조회 순간)", util, "%"), ("GPU 메모리", mem, "MB")]


def print_rows(title, rows):
    """표 한 묶음을 출력한다."""
    print(f"\n[{title}]")
    for name, value, unit in rows:
        shown = "-" if value is None else (f"{value * 100:.1f}%" if unit == "ratio" else f"{value:.1f} {unit}")
        print(f"  {name:<24} {shown}")


def save_csv(label, groups):
    """results/prom_<label>.csv 로 저장한다."""
    path = Path("results") / f"prom_{label}.csv"
    path.parent.mkdir(exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["group", "metric", "value", "unit"])
        for title, rows in groups:
            for name, value, unit in rows:
                w.writerow([title, name, "" if value is None else round(value, 4), unit])
    return path


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--window", default="1m", help="계산 구간 (분석을 돌린 시간보다 짧게)")
    p.add_argument("--label", default="baseline", help="결과 파일 이름 (baseline, fp16 …)")
    args = p.parse_args()
    groups = [("추론 서버", ai_rows(args.window)), ("Django · Celery", backend_rows(args.window)),
              ("실험 지표 M01~M06", experiment_rows(args.window)),
              ("자원 사용량", resource_rows(args.window) + gpu_rows())]
    for title, rows in groups:
        print_rows(title, rows)
    print(f"\n저장: {save_csv(args.label, groups)}")


if __name__ == "__main__":
    main()
