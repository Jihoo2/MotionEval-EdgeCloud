"""관절 좌표(COCO 17점) → 프레임 특징 (관절 각도 + 다리 높이)."""
import numpy as np

L_SH, R_SH, L_EL, R_EL, L_WR, R_WR = 5, 6, 7, 8, 9, 10
L_HIP, R_HIP, L_KN, R_KN, L_AN, R_AN = 11, 12, 13, 14, 15, 16
CONF_MIN = 0.5  # 이보다 낮은 관절은 쓰지 않음 (교과 10과 같은 기준)


def mask_low_conf(xy, conf):
    """Confidence가 낮은 관절 좌표를 NaN으로 바꾼다."""
    xy = np.array(xy, dtype=float)
    xy[np.asarray(conf) < CONF_MIN] = np.nan
    return xy


def angle3(a, b, c):
    """세 점 a-b-c에서 b의 각도(도)를 구한다. 점이 없으면 NaN."""
    ba, bc = a - b, c - b
    norm = np.linalg.norm(ba) * np.linalg.norm(bc)
    if not np.isfinite(norm) or norm == 0:
        return np.nan
    return float(np.degrees(np.arccos(np.clip(np.dot(ba, bc) / norm, -1, 1))))


def calc_joint_angles(xy):
    """무릎·고관절·팔꿈치 좌우 각도를 구한다."""
    return {
        "knee_l": angle3(xy[L_HIP], xy[L_KN], xy[L_AN]),
        "knee_r": angle3(xy[R_HIP], xy[R_KN], xy[R_AN]),
        "hip_l": angle3(xy[L_SH], xy[L_HIP], xy[L_KN]),
        "hip_r": angle3(xy[R_SH], xy[R_HIP], xy[R_KN]),
        "elbow_l": angle3(xy[L_SH], xy[L_EL], xy[L_WR]),
        "elbow_r": angle3(xy[R_SH], xy[R_EL], xy[R_WR]),
    }


def leg_height(xy):
    """골반–발목 세로 거리 (좌우 평균). 앉으면 작아진다."""
    h = [xy[a, 1] - xy[h, 1] for h, a in ((L_HIP, L_AN), (R_HIP, R_AN))]
    return float(np.nanmean(h)) if np.isfinite(h).any() else np.nan


def shin_lengths(xy):
    """좌우 정강이(무릎–발목) 길이. 관절 오검출(무릎점이 발목에 찍힘) 확인용."""
    return {"shin_l": float(np.linalg.norm(xy[L_KN] - xy[L_AN])),
            "shin_r": float(np.linalg.norm(xy[R_KN] - xy[R_AN]))}


def frame_features(xy, conf):
    """한 프레임의 특징 = 관절 각도 6개 + 다리 높이 + 정강이 길이."""
    xy = mask_low_conf(xy, conf)
    return {**calc_joint_angles(xy), "leg": leg_height(xy), **shin_lengths(xy)}
