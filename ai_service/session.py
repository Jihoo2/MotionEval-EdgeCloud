"""세션 버퍼: 프레임을 쌓고, 다리 높이 변화로 1회 동작 구간을 잘라낸다.

1회 구간 = 서 있다가(다리 높이 비율 ≥ EXIT) → 내려가고(< ENTER, 최저 < NEED) → 다시 서는(≥ EXIT) 구간.
버피·스쿼트 점프·런지 모두 골반이 내려갔다 올라오므로 같은 규칙을 쓴다 (교과 10 leg_ratio 방식).
"""
from dataclasses import dataclass, field

import numpy as np

ENTER, NEED, EXIT = 0.85, 0.80, 0.92
MIN_REP_S = 0.6  # 0.4 → 0.6: 일괄 평가에서 0.5초짜리 조각이 1회로 잡힘 (EXT_S08)
MIN_STAND_FRAMES = 15  # 서 있는 다리 길이를 추정하기 전 최소 프레임 수
KEEP_JPG_FRAMES = 300  # 대표 프레임을 고르기 위해 최근 10초(30fps) 프레임 이미지만 보관 (메모리 제한)


@dataclass
class Session:
    action: str
    frames: list = field(default_factory=list)
    reps: list = field(default_factory=list)
    state: dict = field(default_factory=lambda: new_rep_state())
    stats: dict = field(default_factory=lambda: {"arrivals": [], "infer_ms": [], "latency_ms": []})
    latest: dict | None = None  # 화면 표시용 최신 결과
    latest_jpg: bytes | None = None  # 최신 결과를 낸 프레임
    keyframes: dict = field(default_factory=dict)  # 회차 번호 → 대표 프레임 {jpg, keypoints}


def new_session(action):
    """새 세션을 만든다."""
    return Session(action=action)


def append_frame(sess, feat, t, jpg=None, keypoints=None, seq=None):
    """프레임 특징(+ 이미지·관절·전송 번호)을 세션에 쌓는다. 오래된 프레임의 이미지는 지운다."""
    sess.frames.append({**feat, "t": t, "jpg": jpg, "kp": keypoints, "seq": seq})
    if len(sess.frames) > KEEP_JPG_FRAMES:
        sess.frames[-KEEP_JPG_FRAMES - 1]["jpg"] = None


def standing_leg(frames):
    """서 있을 때 다리 길이 = 지금까지 다리 높이의 95% 값."""
    legs = [f["leg"] for f in frames if np.isfinite(f["leg"])]
    return float(np.percentile(legs, 95)) if len(legs) >= MIN_STAND_FRAMES else np.nan


def new_rep_state():
    """1회 구간 판단 상태. last_stand=None: 아직 서 있는 자세를 한 번도 못 봄."""
    return {"in_rep": False, "start": 0, "low": 1.0, "last_stand": None}


def update_rep_state(state, ratio, idx):
    """다리 높이 비율 하나를 넣어 상태를 갱신한다. 1회가 끝나면 (시작, 끝) 인덱스를 반환.
    서 있는 자세(≥ EXIT)를 본 뒤부터만 1회로 센다 → 앉은 채로 시작한 반쪽 회차는 버린다."""
    if not np.isfinite(ratio):
        return None
    if not state["in_rep"] and ratio < ENTER:
        if state["last_stand"] is not None:
            state.update(in_rep=True, start=state["last_stand"], low=ratio)
        return None
    if state["in_rep"]:
        state["low"] = min(state["low"], ratio)
        if ratio >= EXIT:
            state.update(in_rep=False, last_stand=idx)
            return (state["start"], idx) if state["low"] < NEED else None
        return None
    if ratio >= EXIT:
        state["last_stand"] = idx
    return None


def long_enough(frames, start, end):
    """1회 구간이 최소 길이 이상인지 확인한다."""
    return frames[end]["t"] - frames[start]["t"] >= MIN_REP_S


def is_rep_done(sess):
    """방금 들어온 프레임으로 1회가 끝났으면 그 구간 프레임 목록을 반환한다."""
    stand = standing_leg(sess.frames)
    idx = len(sess.frames) - 1
    span = update_rep_state(sess.state, sess.frames[idx]["leg"] / stand, idx)
    if span and long_enough(sess.frames, *span):
        return sess.frames[span[0]:span[1] + 1]
    return None


def split_reps(frames):
    """프레임 전체를 한 번에 1회 구간들로 나눈다 (기준 동작용). 실시간과 같은 규칙."""
    stand, state, reps = standing_leg(frames), new_rep_state(), []
    for i, f in enumerate(frames):
        span = update_rep_state(state, f["leg"] / stand, i)
        if span and long_enough(frames, *span):
            reps.append(frames[span[0]:span[1] + 1])
    return reps


def lowest_frame(rep):
    """1회 구간에서 가장 낮게 내려간 프레임 (다리 높이 최소) = 대표 프레임."""
    with_img = [f for f in rep if f.get("jpg") and np.isfinite(f["leg"])]
    return min(with_img, key=lambda f: f["leg"]) if with_img else None


def save_rep(sess, result, rep):
    """회차 판정 결과와 대표 프레임을 저장한다."""
    result["rep_no"] = len(sess.reps) + 1
    sess.reps.append(result)
    key = lowest_frame(rep)
    if key:
        sess.keyframes[result["rep_no"]] = {"jpg": key["jpg"], "keypoints": key["kp"]}
    return result
