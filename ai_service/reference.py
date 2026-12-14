"""기준 동작 JSON(reference/<action>.json) → 시점별 1회 구간 특징(템플릿)."""
import json
import os
from pathlib import Path

import numpy as np

from angles import frame_features
from session import split_reps
from similarity import to_curve

REF_DIR = Path(os.getenv("REFERENCE_DIR", Path(__file__).resolve().parents[1] / "reference"))
ACTIONS = ["A001", "A008", "A004"]


def load_reference(action_id):
    """기준 JSON 파일을 읽는다."""
    return json.loads((REF_DIR / f"{action_id}.json").read_text(encoding="utf-8"))


def view_frames(ref, view):
    """한 시점의 2D 좌표를 (xy, conf) 목록으로 바꾼다. VICON 관절은 conf=1, 없는 관절은 0."""
    out = []
    for frame in ref["views"][view]:
        xy = np.array([p if p else [np.nan, np.nan] for p in frame], dtype=float)
        conf = np.array([1.0 if p else 0.0 for p in frame])
        out.append((xy, conf))
    return out


def view_template(ref, view):
    """한 시점의 기준 동작 → 1회 구간들의 평균 각도 곡선 (48, 5). 1회 구간이 없으면 None."""
    fps = ref["fps"]
    frames = [{**frame_features(xy, c), "t": i / fps} for i, (xy, c) in enumerate(view_frames(ref, view))]
    reps = split_reps(frames)
    return np.mean([to_curve(r) for r in reps], axis=0) if reps else None


def build_templates(action_id):
    """동작 하나의 시점별 템플릿 {view: 평균 곡선}을 만든다."""
    ref = load_reference(action_id)
    curves = {view: view_template(ref, view) for view in ref["views"]}
    return {v: c for v, c in curves.items() if c is not None}


def load_all_templates():
    """3개 동작의 템플릿을 모두 만든다 (서버 시작 시 1회)."""
    return {aid: build_templates(aid) for aid in ACTIONS}
