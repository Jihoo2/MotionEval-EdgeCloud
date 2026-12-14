"""1회 구간 평가 순서: 동작 분류 → 기준 비교 → 정석 규칙 판정."""
from classify import classify_action
from judge import judge_rep, rep_metrics
from similarity import best_match, calc_similarity, to_curve


def evaluate_rep(sess, rep, templates):
    """1회 구간 하나를 평가해 결과 딕셔너리를 만든다."""
    curve = to_curve(rep)
    recognized, _ = classify_action(curve, templates)
    distance, view = best_match(curve, templates[sess.action])
    score = calc_similarity(distance)
    metrics = rep_metrics(rep, sess.frames)
    judge, reasons = judge_rep(sess.action, score, metrics, view)
    t0 = sess.frames[0]["t"]
    return {"recognized": recognized, "score": score, "view": view, "judge": judge, "reasons": reasons,
            "metrics": metrics, "start_s": round(rep[0]["t"] - t0, 1), "end_s": round(rep[-1]["t"] - t0, 1)}
