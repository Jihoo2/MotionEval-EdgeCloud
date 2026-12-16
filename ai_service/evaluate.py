"""1회 구간 평가 순서: 동작 분류 → 기준 비교 → 정석 규칙 판정 → 데이터 품질 확인 (프레임 손실 → CHECK)."""
from classify import classify_action
from judge import judge_rep, rep_metrics
from quality import apply_quality, frame_loss
from similarity import best_match, calc_similarity, to_curve


def evaluate_rep(sess, rep, templates):
    """1회 구간 하나를 평가해 결과 딕셔너리를 만든다."""
    curve = to_curve(rep)
    recognized, _ = classify_action(curve, templates)
    distance, view = best_match(curve, templates[sess.action])
    score = calc_similarity(distance)
    metrics = {**rep_metrics(rep, sess.frames), "frame_loss": frame_loss(rep)}
    judge, reasons = judge_rep(sess.action, score, metrics, view)
    judge, reasons = apply_quality(judge, reasons, metrics["frame_loss"])
    t0 = sess.frames[0]["t"]
    return {"recognized": recognized, "score": score, "view": view, "judge": judge, "reasons": reasons,
            "metrics": metrics, "start_s": round(rep[0]["t"] - t0, 1), "end_s": round(rep[-1]["t"] - t0, 1)}
