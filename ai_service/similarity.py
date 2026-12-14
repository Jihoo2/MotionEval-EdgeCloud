"""1회 구간끼리 비교: 각도 + 다리 높이 곡선 → 48점 리샘플 → DTW 거리(평균 각도 차) → 유사도 점수."""
import warnings

import numpy as np

# 관절이 모두 안 보이는 프레임의 nanmin/nanmean 경고: NaN으로 처리되고 fill_nan()이 보간하므로 결과에 영향 없음
warnings.filterwarnings("ignore", message="All-NaN slice encountered")
warnings.filterwarnings("ignore", message="All-NaN axis encountered")
warnings.filterwarnings("ignore", message="Mean of empty slice")

TEMPLATE_LEN = 48  # 교과 10과 같은 길이
SCORE_PER_DEG = 2.0  # 평균 1° 차이마다 2점 감점 (30° 차이 → 40점)


def leg_ratio_deg(rep):
    """다리 높이 비율(서 있을 때 = 1)을 0~180 범위로 바꾼다. 시점 영향을 거의 받지 않는 특징."""
    legs = np.array([f["leg"] for f in rep], dtype=float)
    stand = np.nanmax(legs) if np.isfinite(legs).any() else np.nan
    return legs / stand * 180


def angle_curve(rep):
    """1회 구간 → (프레임, 6) 곡선 = 무릎 작은값·큰값, 고관절 작은값·큰값, 팔꿈치 평균, 다리 높이.
    좌우는 작은 값/큰 값으로 정렬해 카메라 좌우 반전에 영향받지 않게 한다."""
    rows = []
    for f in rep:
        knee, hip = [f["knee_l"], f["knee_r"]], [f["hip_l"], f["hip_r"]]
        rows.append([np.nanmin(knee), np.nanmax(knee), np.nanmin(hip), np.nanmax(hip),
                     np.nanmean([f["elbow_l"], f["elbow_r"]])])
    return np.column_stack([np.array(rows, dtype=float), leg_ratio_deg(rep)])


def fill_nan(curve):
    """빠진 값(NaN)을 열마다 앞뒤 값으로 선형 보간한다. 전부 없으면 180°(편 자세)."""
    out = curve.copy()
    idx = np.arange(len(out))
    for j in range(out.shape[1]):
        ok = np.isfinite(out[:, j])
        out[:, j] = np.interp(idx, idx[ok], out[ok, j]) if ok.any() else 180.0
    return out


def resample(curve, n=TEMPLATE_LEN):
    """곡선을 n개 시점으로 맞춘다."""
    src = np.linspace(0, 1, len(curve))
    dst = np.linspace(0, 1, n)
    return np.stack([np.interp(dst, src, curve[:, j]) for j in range(curve.shape[1])], axis=1)


def to_curve(rep):
    """1회 구간을 비교용 곡선(48, 6)으로 바꾼다."""
    return resample(fill_nan(angle_curve(rep)))


def dtw_distance(a, b):
    """두 곡선의 DTW 거리 = 정렬 경로의 평균 각도 차(도)."""
    n, m = len(a), len(b)
    cost = np.abs(a[:, None, :] - b[None, :, :]).mean(axis=2).tolist()
    acc = [[float("inf")] * (m + 1) for _ in range(n + 1)]
    steps = [[0] * (m + 1) for _ in range(n + 1)]
    acc[0][0] = 0.0
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            pi, pj = min(((i - 1, j - 1), (i - 1, j), (i, j - 1)), key=lambda p: acc[p[0]][p[1]])
            acc[i][j] = cost[i - 1][j - 1] + acc[pi][pj]
            steps[i][j] = steps[pi][pj] + 1
    return float(acc[n][m] / steps[n][m])


def best_match(curve, templates):
    """시점별 템플릿 {view: 곡선} 중 가장 가까운 것의 (거리, 시점)을 반환한다."""
    dists = {view: dtw_distance(curve, tpl) for view, tpl in templates.items()}
    view = min(dists, key=dists.get)
    return dists[view], view


def calc_similarity(distance):
    """DTW 거리(도) → 유사도 점수 0~100."""
    return round(float(np.clip(100 - SCORE_PER_DEG * distance, 0, 100)), 1)
