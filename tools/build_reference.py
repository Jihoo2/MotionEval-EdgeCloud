"""VICON GLB → 기준 동작 JSON (reference/<action>.json) 만들기.

- frames3d : Three.js 재생용 3D 관절 좌표 (m, Y-up, 첫 프레임 골반 중심이 원점, 발바닥 높이 0)
- views    : 웹캠 비교용 2D 투영 좌표 (정면 0° · 사선 45° · 측면 90°, 이미지 좌표계 y 아래 +)
- 관절 순서는 YOLO11n-pose와 같은 COCO 17점. VICON에 없는 얼굴 관절은 null

실행 (프로젝트 루트에서)
    python tools/build_reference.py --glb-dir <VICON GLB 폴더>
"""
import argparse
import json
from pathlib import Path

import numpy as np

from glb_fk import evaluate

ROOT = Path(__file__).resolve().parents[1]
FPS = 30

ACTIONS = {
    "A001": {"label": "버피", "glb": "261110_B001_T002_SHG.glb"},
    "A008": {"label": "스쿼트 점프", "glb": "261110_B008_T002_SHG.glb"},
    "A004": {"label": "런지", "glb": "261110_B014_T001_SHG.glb"},
}
VIEWS_DEG = {"front": 0, "diag": 45, "side": 90}

COCO_NAMES = [
    "nose", "left_eye", "right_eye", "left_ear", "right_ear",
    "left_shoulder", "right_shoulder", "left_elbow", "right_elbow",
    "left_wrist", "right_wrist", "left_hip", "right_hip",
    "left_knee", "right_knee", "left_ankle", "right_ankle",
]
# COCO 번호 ↔ VICON Bone (교과 10 팀 매핑 그대로. 어깨는 쇄골이 아니라 LeftArm)
COCO_TO_VICON = {
    5: "LeftArm", 6: "RightArm", 7: "LeftForeArm", 8: "RightForeArm",
    9: "LeftHand", 10: "RightHand", 11: "LeftUpLeg", 12: "RightUpLeg",
    13: "LeftLeg", 14: "RightLeg", 15: "LeftFoot", 16: "RightFoot",
}
HEAD_BONE = "Head"  # 화면 표시용으로만 nose 자리에 넣음 (2D 비교에는 쓰지 않음)
LEFT_HIP, RIGHT_HIP = 11, 12


def to_coco(names, bones):
    """VICON Bone 좌표 (frames, bones, 3)를 COCO 17점 (frames, 17, 3)으로 바꾼다. 없는 관절은 NaN."""
    out = np.full((len(bones), 17, 3), np.nan)
    for cid, bone in COCO_TO_VICON.items():
        out[:, cid] = bones[:, names.index(bone)]
    return out


def project_2d(coco, deg):
    """VICON 좌표를 카메라 각도 deg로 2D 투영한다. (VICON 축: z=좌우, x=앞뒤, y=위)"""
    th = np.radians(deg)
    x = coco[..., 2] * np.cos(th) + coco[..., 0] * np.sin(th)
    y = -coco[..., 1]
    return np.stack([x, y], axis=-1)


def to_three(coco):
    """VICON 좌표를 Three.js 좌표(x=좌우, y=위, z=앞뒤)로 바꾼다. 회전만 하므로 좌우가 뒤집히지 않는다."""
    return np.stack([coco[..., 2], coco[..., 1], -coco[..., 0]], axis=-1)


def center_on_floor(p3):
    """첫 프레임 골반 중심을 수평 원점으로, 가장 낮은 발 높이를 0으로 옮긴다."""
    hip = (p3[0, LEFT_HIP] + p3[0, RIGHT_HIP]) / 2
    p3 = p3 - np.array([hip[0], 0.0, hip[2]])
    p3[..., 1] -= np.nanmin(p3[..., 1])
    return p3


def add_head(p3, names, bones):
    """VICON Head Bone이 있으면 화면 표시용으로 nose 자리에 넣는다."""
    if HEAD_BONE in names:
        p3[:, 0] = to_three(bones[:, names.index(HEAD_BONE)])
    return p3


def to_list(arr, digits):
    """numpy 배열을 JSON용 리스트로 바꾼다. NaN은 null."""
    return [[None if np.isnan(v).any() else [round(float(c), digits) for c in v] for v in frame] for frame in arr]


def build_reference(action_id, glb_path):
    """동작 하나의 기준 JSON 딕셔너리를 만든다."""
    names, bones = evaluate(glb_path, fps=FPS)
    coco = to_coco(names, bones)
    p3 = center_on_floor(add_head(to_three(coco), names, bones))
    return {
        "action_id": action_id,
        "label": ACTIONS[action_id]["label"],
        "glb": Path(glb_path).name,
        "fps": FPS,
        "n_frames": len(coco),
        "joints": COCO_NAMES,
        "frames3d": to_list(p3, 3),
        "views": {v: to_list(project_2d(coco, d), 4) for v, d in VIEWS_DEG.items()},
    }


def save_reference(ref, out_dir):
    """기준 JSON을 reference/<action>.json으로 저장한다."""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{ref['action_id']}.json"
    path.write_text(json.dumps(ref, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--glb-dir", required=True, help="VICON GLB 파일이 있는 폴더")
    parser.add_argument("--out", default=str(ROOT / "reference"))
    args = parser.parse_args()
    for aid, a in ACTIONS.items():
        glb = Path(args.glb_dir) / a["glb"]
        if not glb.exists():
            print(f"[{aid}] GLB 없음: {glb}")
            continue
        path = save_reference(build_reference(aid, glb), Path(args.out))
        print(f"[{aid}] {a['label']} → {path}")


if __name__ == "__main__":
    main()
