"""정석 규칙 판정: 정석 기준에서 하나라도 벗어나면 NG (교과 10 팀 규칙 제안값)."""
import numpy as np

from session import standing_leg

SCORE_MIN = 40.0  # 기준 동작 유사도 최소 점수 = 평균 차 30° 이내 (교과 10 팀 규칙 curve_dist ≤ 30°와 같은 기준)
SHIN_MIN_RATIO = 0.35  # 무릎 각도를 잰 프레임·다리의 정강이가 평소의 35% 미만 → 무릎점 오검출 → CHECK (교과 10: 오검출 시 10~30%)

# (측정값, 하한, 상한, 적용 시점, 하한 미만 메시지, 상한 초과 메시지)
RULES = {
    "A008": [("depth", None, 0.55, ("front", "diag", "side"), None, "몸을 더 낮게 내리세요")],
    "A004": [("knee_min", 60, 115, ("side",), "앞무릎을 너무 깊게 굽혔습니다", "앞무릎을 약 90°까지 굽히세요"),
             ("hip_min", 60, None, ("side",), "상체를 너무 숙이지 마세요", None),
             ("depth", None, 0.55, ("side",), None, "몸을 더 낮게 내리세요")],
    "A001": [],  # 버피는 기준 동작 유사도(동작 흐름)로만 판정
}


def knee_min_frame(rep):
    """무릎 각도가 가장 작은 프레임과 그 다리 ("l" / "r")."""
    best, side = None, None
    for f in rep:
        for s in ("l", "r"):
            k = f[f"knee_{s}"]
            if np.isfinite(k) and (best is None or k < best[f"knee_{side}"]):
                best, side = f, s
    return best, side


def shin_ratio(rep, frames):
    """무릎 각도를 잰 프레임·다리의 정강이 길이 ÷ 그 다리의 평소(세션 중앙값) 정강이 길이."""
    f, side = knee_min_frame(rep)
    if f is None:
        return np.nan
    med = np.nanmedian([x.get(f"shin_{side}", np.nan) for x in frames])
    return float(f[f"shin_{side}"] / med) if med else np.nan


def rep_metrics(rep, frames):
    """1회 구간 측정값: 깊이(최저 다리 높이 비율), 최소 무릎·고관절 각도, 정강이 길이 비율."""
    stand = standing_leg(frames)
    knees = [min(f["knee_l"], f["knee_r"]) for f in rep]
    hips = [min(f["hip_l"], f["hip_r"]) for f in rep]
    return {
        "depth": round(float(np.nanmin([f["leg"] for f in rep]) / stand), 3),
        "knee_min": round(float(np.nanmin(knees)), 1),
        "hip_min": round(float(np.nanmin(hips)), 1),
        "shin_ratio": round(shin_ratio(rep, frames), 2),
    }


def check_rule(value, lo, hi, msg_lo, msg_hi):
    """범위를 벗어나면 해당 메시지, 안이면 None. 측정 불가(NaN)는 판정하지 않음."""
    if not np.isfinite(value):
        return None
    if lo is not None and value < lo:
        return msg_lo
    if hi is not None and value > hi:
        return msg_hi
    return None


def judge_rep(action, score, metrics, view):
    """회차 판정 → ("OK" | "NG" | "CHECK", 사유 목록). 인식 동작은 화면 표시용이고 판정에는 유사도로 반영된다."""
    if metrics["shin_ratio"] < SHIN_MIN_RATIO:
        return "CHECK", ["관절이 잘못 찍혀 측정할 수 없습니다 (카메라 위치·조명 확인)"]
    reasons = []
    if score < SCORE_MIN:
        reasons.append("기준 동작과 움직임 흐름이 다릅니다")
    for key, lo, hi, views, msg_lo, msg_hi in RULES[action]:
        msg = check_rule(metrics[key], lo, hi, msg_lo, msg_hi) if view in views else None
        if msg:
            reasons.append(msg)
    return ("OK" if not reasons else "NG"), reasons
