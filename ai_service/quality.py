"""회차 데이터 품질: 1회 구간에서 분석에 쓰지 못한 프레임이 많으면 판정을 믿을 수 없다 → CHECK (IMP-1).

근거: 실험 D (docs/10 6장) — 프레임 약 30%가 빠지자 같은 영상의 OK 회차 수가 2 → 3으로 바뀜.
가장 깊이 앉은 순간의 프레임이 빠지면 깊이 · 무릎 각도 최솟값이 달라지기 때문.

프레임 번호(seq): 캡처 쪽이 보낸 순서 번호 (헤더 X-Frame-Seq, 실패한 전송도 번호를 씀).
1회 구간 안의 번호가 비어 있으면 그만큼 빠진 것 = 전송 실패(503 · 네트워크) + 사람 미검출.
번호가 없는 입력(영상 일괄 평가 eval_videos.py)은 손실 0으로 보고 판정을 바꾸지 않는다.
"""
MAX_FRAME_LOSS = 0.2  # 1회 구간 프레임의 20% 이상이 빠지면 CHECK (임의 설정값 → 실험 D-2로 확인)


def frame_loss(rep):
    """1회 구간에서 빠진 프레임 비율 (0~1). 번호가 없으면 0."""
    seqs = [f["seq"] for f in rep if f.get("seq") is not None]
    if len(seqs) < 2:
        return 0.0
    expected = seqs[-1] - seqs[0] + 1
    return round(1 - len(seqs) / expected, 3)


def apply_quality(judge, reasons, loss):
    """손실이 기준 이상이면 OK/NG를 CHECK로 바꾸고 사유를 맨 앞에 붙인다."""
    if loss < MAX_FRAME_LOSS:
        return judge, reasons
    return "CHECK", [f"프레임이 {loss:.0%} 빠져 판정을 믿기 어렵습니다 (네트워크 · 서버 상태 확인)"] + reasons
