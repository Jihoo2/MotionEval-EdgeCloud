"""회차 판정 1건 → Pi 알림 (단계, 제목, 안내). 화면 색은 단계로 정한다."""

LEVELS = {
    "OK": ("ok", "정확한 자세"),
    "NG": ("ng", "자세 오류"),
    "CHECK": ("check", "판정 보류"),
}


def classify(rep):
    """회차 결과(rep) → (단계, 제목, 안내 목록). 회차가 없으면 대기."""
    if not rep:
        return "idle", "운동을 시작하세요", []
    level, title = LEVELS.get(rep.get("judge"), ("check", "판정 보류"))
    return level, f"{rep.get('rep_no', '?')}회차 · {title}", rep.get("reasons") or []
