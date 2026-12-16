"""실험 C · D 전용 장애 주입 스위치 (수업 12-5 실험 구조). 판정 로직은 건드리지 않는다.

환경변수 (추론 서버 시작 시 1회 읽음 · 기본값 0 = 끔)
    AI_DELAY_MS=40      실험 C: 프레임마다 40ms를 더 기다린 뒤 원래대로 분석 (느린 장비 흉내)
    AI_ERROR_RATE=0.3   실험 D: 프레임의 약 30%를 503으로 실패시킴 (난수라 실제 개수는 매번 다름)
"""
import asyncio
import os
import random

from fastapi import HTTPException

from metrics import ERRORS, timed

FAULTS = {
    "delay_ms": int(os.getenv("AI_DELAY_MS", "0")),
    "error_rate": float(os.getenv("AI_ERROR_RATE", "0")),
}


async def inject_delay():
    """실험 C: 설정한 시간만큼 기다린다 (stage="delay"로 기록). 다른 요청을 막지 않게 asyncio.sleep 사용."""
    if FAULTS["delay_ms"] > 0:
        with timed("delay"):
            await asyncio.sleep(FAULTS["delay_ms"] / 1000)


def inject_error():
    """실험 D: 설정한 확률로 503을 낸다 (reason="simulated"로 기록)."""
    if FAULTS["error_rate"] > 0 and random.random() < FAULTS["error_rate"]:
        ERRORS.labels("simulated").inc()
        raise HTTPException(503, "실험 D: 의도적인 분석 실패")
