"""판정 일괄 평가: 외부 영상 여러 개를 추론 서버와 같은 코드로 돌려 회차별 판정과 정확도를 낸다.

- 서버 없이 ai_service 모듈을 직접 불러서 실행 (시간은 영상 프레임 시각 기준 → 매번 같은 결과)
- 정답: 영상 단위 expected(정석 = OK) + 회차 단위 라벨(configs/eval_rep_labels.csv, 시각으로 매칭)
- val: 기준값 조정용 / test: 기준을 고정한 뒤 마지막에 한 번만

실행 (프로젝트 루트)
    python tools/eval_videos.py --split val --video-dir <영상 폴더> [--video-dir <다른 폴더>]
출력: results/eval_<split>_reps.csv + 터미널 요약
"""
import argparse
import csv
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ai_service"))
os.environ.setdefault("POSE_MODEL", str(ROOT / "ai_service" / "yolo11n-pose.pt"))

import cv2  # noqa: E402

from angles import frame_features  # noqa: E402
from evaluate import evaluate_rep  # noqa: E402
from pose import extract_keypoints, load_model  # noqa: E402
from reference import load_all_templates  # noqa: E402
from session import append_frame, is_rep_done, new_session, save_rep  # noqa: E402

LABEL_TOLERANCE_S = 0.5  # 라벨 시각이 회차 구간 ±0.5초 안이면 그 회차의 정답


def load_clips(path, split):
    """평가할 영상 목록 (split이 맞는 것만)."""
    with open(path, encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r["split"] == split]


def load_labels(path):
    """회차 단위 정답 {clip_id: [(시각, 라벨), ...]}."""
    labels = {}
    if Path(path).exists():
        with open(path, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                labels.setdefault(r["clip_id"], []).append((float(r["time_s"]), r["label"]))
    return labels


def find_video(clip_id, video_dirs):
    """여러 폴더에서 <clip_id>.mp4를 찾는다."""
    for d in video_dirs:
        path = Path(d).expanduser() / f"{clip_id}.mp4"
        if path.exists():
            return path
    return None


def run_clip(model, templates, video, action):
    """영상 1개를 프레임 시각 기준으로 처리해 회차별 결과 목록을 만든다."""
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    sess, i = new_session(action), 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        kp = extract_keypoints(model, frame)
        if kp is not None:
            append_frame(sess, frame_features(*kp), i / fps)
            rep = is_rep_done(sess)
            if rep:
                save_rep(sess, evaluate_rep(sess, rep, templates), rep)
        i += 1
    cap.release()
    return sess.reps


def expected_label(rep, clip, labels):
    """회차 정답: 회차 구간 근처에 라벨이 있으면 그 라벨, 없으면 영상 기본값."""
    for t, label in labels.get(clip["clip_id"], []):
        if rep["start_s"] - LABEL_TOLERANCE_S <= t <= rep["end_s"] + LABEL_TOLERANCE_S:
            return label
    return clip["expected"]


def to_row(clip, rep, expected):
    """CSV 한 줄."""
    m = rep["metrics"]
    return {"clip_id": clip["clip_id"], "action": clip["action"], "view_true": clip["view"],
            "rep_no": rep["rep_no"], "start_s": rep["start_s"], "end_s": rep["end_s"],
            "expected": expected, "judge": rep["judge"], "correct": expected == rep["judge"],
            "shin_ratio": m["shin_ratio"],
            "score": rep["score"], "recognized": rep["recognized"], "view_pred": rep["view"],
            "depth": m["depth"], "knee_min": m["knee_min"], "hip_min": m["hip_min"],
            "reasons": " / ".join(rep["reasons"])}


def summarize(rows, key):
    """그룹별 요약: 회차 수, 보류(CHECK), 정답률, 정석 오판정(OK인데 NG), NG 검출, 동작 인식 정확도.
    CHECK(측정 불가) 회차는 정답률·오판정 계산에서 빼고 따로 센다."""
    out = {}
    for r in rows:
        g = out.setdefault(r[key], {"reps": 0, "check": 0, "correct": 0, "ok_true": 0, "false_ng": 0,
                                    "ng_true": 0, "ng_hit": 0, "recog": 0})
        if r["judge"] == "CHECK":
            g["check"] += 1
            continue
        g["reps"] += 1
        g["correct"] += r["correct"]
        g["recog"] += r["recognized"] == r["action"]
        if r["expected"] == "OK":
            g["ok_true"] += 1
            g["false_ng"] += r["judge"] == "NG"
        else:
            g["ng_true"] += 1
            g["ng_hit"] += r["judge"] == "NG"
    return out


def pct(a, b):
    return f"{a / b * 100:5.1f}%" if b else "    -"


def print_summary(title, groups):
    """요약 표 출력."""
    print(f"\n[{title}]")
    print(f"{'그룹':<26}{'회차':>5}{'보류':>5}{'정답률':>9}{'정석 오판정':>12}{'NG 검출':>10}{'동작 인식':>10}")
    for name, g in groups.items():
        print(f"{name:<26}{g['reps']:>5}{g['check']:>5}{pct(g['correct'], g['reps']):>9}"
              f"{pct(g['false_ng'], g['ok_true']):>12}{pct(g['ng_hit'], g['ng_true']):>10}"
              f"{pct(g['recog'], g['reps']):>10}")


def write_csv(rows, path):
    """회차별 결과 저장."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--split", default="val", choices=["val", "test", "trim"])
    p.add_argument("--video-dir", action="append", required=True)
    p.add_argument("--clips", default=str(ROOT / "configs" / "eval_clips.csv"))
    p.add_argument("--labels", default=str(ROOT / "configs" / "eval_rep_labels.csv"))
    a = p.parse_args()

    model, templates = load_model(), load_all_templates()
    labels, rows = load_labels(a.labels), []
    for clip in load_clips(a.clips, a.split):
        video = find_video(clip["clip_id"], a.video_dir)
        if video is None:
            print(f"[없음] {clip['clip_id']}")
            continue
        reps = run_clip(model, templates, video, clip["action"])
        rows += [to_row(clip, r, expected_label(r, clip, labels)) for r in reps]
        print(f"[완료] {clip['clip_id']}: {len(reps)}회 (NG {sum(r['judge'] == 'NG' for r in reps)})")

    if not rows:
        return print("평가한 회차가 없습니다.")
    write_csv(rows, ROOT / "results" / f"eval_{a.split}_reps.csv")
    print_summary("동작별", summarize(rows, "action"))
    print_summary("영상별", summarize(rows, "clip_id"))
    print("\n[틀린 회차 · 보류(CHECK) 회차]")
    for r in rows:
        if not r["correct"]:
            print(f"  {r['clip_id']} {r['rep_no']}회 {r['start_s']}~{r['end_s']}s 정답 {r['expected']} → "
                  f"{r['judge']} | 유사도 {r['score']} · 깊이 {r['depth']} · 무릎 {r['knee_min']}° | {r['reasons']}")
    print(f"\n저장: results/eval_{a.split}_reps.csv")


if __name__ == "__main__":
    main()
