"""FastAPI 추론 서버 (Jetson · AWS G5 공통). 라우팅만 하고 처리는 각 모듈에 맡긴다."""
import base64
import os
import time
from contextlib import asynccontextmanager

import numpy as np
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from angles import frame_features
from evaluate import evaluate_rep
from faults import FAULTS, inject_delay, inject_error
from metrics import ERRORS, FRAMES, LATENCY, REPS, SESSIONS, init_metrics, metrics_body, timed
from pose import MODEL_TAG, decode_jpeg, extract_keypoints, load_model
from reference import load_all_templates
from session import append_frame, is_rep_done, new_session, save_rep

STATE = {"model": None, "templates": {}, "sessions": {}}
SERVER_NAME = os.getenv("SERVER_NAME", "local")  # 예: pc, jetson, aws-g5
VERSION = os.getenv("APP_VERSION", "dev")[:7]  # 배포 버전 (커밋 앞 7자리). EC2 update.sh가 넣어 줌, 로컬은 dev
MODEL_NAME = MODEL_TAG  # 예: yolo11n-pose.pt / yolo11n-pose.pt fp16 / yolo11n-pose.engine (TensorRT)


@asynccontextmanager
async def lifespan(app):
    """서버 시작 시 모델과 기준 템플릿을 1회 준비한다."""
    STATE["model"] = load_model()
    STATE["templates"] = load_all_templates()
    init_metrics(SERVER_NAME, MODEL_NAME, STATE["templates"])
    yield


app = FastAPI(title="MotionEval AI Service", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class StartBody(BaseModel):
    action: str


def get_session(sid):
    """세션을 찾는다. 없으면 404."""
    if sid not in STATE["sessions"]:
        raise HTTPException(404, "세션이 없습니다.")
    return STATE["sessions"][sid]


def record_stats(sess, infer_ms, prev_rtt_ms):
    """프레임 도착 시각·판정시간·네트워크 지연(직전 왕복시간 − 직전 판정시간)을 기록한다."""
    st = sess.stats
    if prev_rtt_ms is not None and st["infer_ms"]:
        st["latency_ms"].append(max(0.0, prev_rtt_ms - st["infer_ms"][-1]))
        LATENCY.observe(st["latency_ms"][-1] / 1000)
    st["arrivals"].append(time.perf_counter())
    st["infer_ms"].append(infer_ms)


def recent_fps(arrivals, n=30):
    """최근 n프레임의 도착 간격으로 FPS를 계산한다."""
    a = arrivals[-n:]
    return round((len(a) - 1) / (a[-1] - a[0]), 1) if len(a) > 1 and a[-1] > a[0] else 0.0


def latest_view(sess, keypoints=None):
    """화면 표시용 최신 상태."""
    st = sess.stats
    return {
        "server": SERVER_NAME,
        "keypoints": keypoints,
        "fps": recent_fps(st["arrivals"]),
        "infer_ms": round(st["infer_ms"][-1], 1) if st["infer_ms"] else None,
        "latency_ms": round(st["latency_ms"][-1], 1) if st["latency_ms"] else None,
        "rep_count": len(sess.reps),
        "last_rep": sess.reps[-1] if sess.reps else None,
    }


@app.get("/health")
def health():
    """B1. 모델·템플릿 준비 상태."""
    return {"ready": STATE["model"] is not None, "server": SERVER_NAME, "version": VERSION, "model": MODEL_NAME,
            "templates": {a: list(t) for a, t in STATE["templates"].items()}, "faults": FAULTS}


@app.post("/sessions/{sid}/start")
def start_session(sid: str, body: StartBody):
    """B3-4. 세션 시작 (선택한 동작 지정)."""
    if body.action not in STATE["templates"]:
        raise HTTPException(400, "알 수 없는 동작입니다.")
    STATE["sessions"][sid] = new_session(body.action)
    SESSIONS.set(len(STATE["sessions"]))
    return {"session": sid, "action": body.action}


@app.post("/analyze/{sid}")
async def analyze(sid: str, request: Request):
    """B3-7. 프레임 1장 분석: 관절 추출 → 각도 → 누적 → (1회 끝나면) 분류·비교·판정."""
    sess = get_session(sid)
    t0 = time.perf_counter()
    data = await request.body()
    with timed("frame"):
        await inject_delay()  # 실험 C (AI_DELAY_MS) · 평소에는 아무것도 안 함
        inject_error()        # 실험 D (AI_ERROR_RATE) · 평소에는 아무것도 안 함
        keypoints = detect_and_analyze(sess, data, frame_seq(request))
    rtt = request.headers.get("x-prev-rtt-ms")
    record_stats(sess, (time.perf_counter() - t0) * 1000, float(rtt) if rtt else None)
    sess.latest = latest_view(sess, keypoints)
    sess.latest_jpg = data  # 화면에는 분석한 바로 그 프레임을 보여 줌 (관절과 영상 시점 일치)
    return sess.latest


def frame_seq(request):
    """캡처 쪽이 보낸 프레임 번호 (헤더 X-Frame-Seq). 없으면 None → 프레임 손실 검사 생략."""
    seq = request.headers.get("x-frame-seq")
    return int(seq) if seq and seq.isdigit() else None


def detect_and_analyze(sess, data, seq):
    """디코드 → 관절 추출 → (사람이 있으면) 분석. 예상 못 한 오류는 세어 두고 500으로 알린다."""
    try:
        with timed("decode"):
            frame = decode_jpeg(data)
        with timed("pose"):
            kp = extract_keypoints(STATE["model"], frame)
        FRAMES.labels("yes" if kp is not None else "no").inc()
        if kp is None:
            return None
        with timed("analyze"):
            return analyze_frame(sess, frame, kp, data, seq)
    except Exception:
        ERRORS.labels("exception").inc()
        raise


def analyze_frame(sess, frame, kp, data, seq=None):
    """관절 정규화 → 특징 누적 → 1회가 끝났으면 판정·저장. 화면용 관절 좌표를 반환한다."""
    xy, conf = kp
    h, w = frame.shape[:2]
    keypoints = np.round(np.column_stack([xy[:, 0] / w, xy[:, 1] / h, conf]), 3).tolist()
    append_frame(sess, frame_features(xy, conf), time.perf_counter(), data, keypoints, seq)
    rep = is_rep_done(sess)
    if rep:
        result = evaluate_rep(sess, rep, STATE["templates"])
        save_rep(sess, result, rep)
        REPS.labels(sess.action, result["judge"]).inc()
    return keypoints


@app.get("/sessions/{sid}/latest")
def latest(sid: str):
    """B3-8. 브라우저가 계속 가져가는 최신 결과 + 그 결과를 낸 프레임(JPEG base64)."""
    sess = get_session(sid)
    jpg = base64.b64encode(sess.latest_jpg).decode() if sess.latest_jpg else None
    return {**(sess.latest or latest_view(sess)), "seq": len(sess.stats["arrivals"]), "jpg": jpg}


def with_keyframe(sess, rep):
    """회차 결과에 대표 프레임(JPEG base64 + 관절)을 붙인다."""
    kf = sess.keyframes.get(rep["rep_no"])
    if not kf:
        return {**rep, "keyframe": None, "keypoints": None}
    return {**rep, "keyframe": base64.b64encode(kf["jpg"]).decode(), "keypoints": kf["keypoints"]}


@app.get("/sessions/{sid}/summary")
def summary(sid: str):
    """B4. 세션 요약(회차별 대표 프레임 포함). 저장이 실패해도 다시 가져갈 수 있게 지우지 않는다."""
    sess = get_session(sid)
    st = sess.stats
    out = {
        "server": SERVER_NAME, "model": MODEL_NAME, "action": sess.action, "reps": [with_keyframe(sess, r) for r in sess.reps],
        "rep_count": len(sess.reps), "ok_count": sum(r["judge"] == "OK" for r in sess.reps),
        "avg_fps": recent_fps(st["arrivals"], n=len(st["arrivals"])),
        "avg_infer_ms": round(float(np.mean(st["infer_ms"])), 1) if st["infer_ms"] else None,
        "avg_latency_ms": round(float(np.mean(st["latency_ms"])), 1) if st["latency_ms"] else None,
    }
    return out


@app.delete("/sessions/{sid}")
def delete_session(sid: str):
    """B4. DB 저장이 성공한 세션만 메모리에서 지운다."""
    STATE["sessions"].pop(sid, None)
    SESSIONS.set(len(STATE["sessions"]))
    return {"deleted": sid}


@app.get("/metrics")
def metrics():
    """Prometheus 수집 주소."""
    body, ctype = metrics_body()
    return Response(body, media_type=ctype)
