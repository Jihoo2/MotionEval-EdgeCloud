"""동작 분류: 학습 없이, 3개 기준 동작과의 DTW 거리가 가장 작은 동작을 고른다."""
from similarity import best_match


def classify_action(curve, all_templates):
    """비교용 곡선 → (인식 동작 ID, 거리)."""
    scores = {aid: best_match(curve, tpl)[0] for aid, tpl in all_templates.items()}
    action = min(scores, key=scores.get)
    return action, scores[action]
