# 04. API 명세서

서버 2개: **Django** (`:8000`, 화면·DB) / **FastAPI 추론 서버** (`:8001`, 자세 추정·판정)

## 1. 인증 및 접근 권한

| 항목 | 현재 | 외부 공개 시 |
|---|---|---|
| 인증 | 없음 (학원 내부망·로컬 시연) | DRF Token 또는 세션 로그인 |
| CORS | 추론 서버 `*` 허용 (브라우저가 직접 `/latest` 조회) | Django 주소만 허용 |
| DB·Redis 포트 | `127.0.0.1`에만 바인딩 | 동일 |
| 비밀값 | `.env` (깃 제외) | 동일 |

## 2. Django API (`/api/`)

| 버튼 | 메서드 | 경로 | 요청 | 응답 |
|---|---|---|---|---|
| B1 | GET | `/api/servers/` | — | `[{"name": "pc", "url": "http://localhost:8001"}]` |
| B2 | GET | `/api/actions/` | — | `[{"id": "A008", "label": "스쿼트 점프"}, …]` |
| B2 | GET | `/api/references/{action_id}/` | — | 기준 동작 JSON / 404 |
| B3 | POST | `/api/sessions/` | `{"server": "pc", "action": "A008", "camera_url": "http://…/video"}` | 201 세션 (이전 RUNNING은 DONE 처리) / 400 알 수 없는 서버 |
| B3 | GET | `/api/sessions/active/` | — | 200 세션 + `server_url` / 204 없음 (캡처 에이전트용) |
| B4 | POST | `/api/sessions/{id}/stop/` | — | 202 STOPPING (저장 작업 등록) / 404 |
| B4·B5 | GET | `/api/sessions/{id}/` | — | 세션 + `reps[]` |
| B5 | GET | `/api/sessions/?limit=50` | — | DONE·FAILED 세션 목록 (최신순) |
| B5 | GET | `/api/sessions/stats/` | — | `[{"server", "model", "sessions", "reps", "ok", "fps", "infer_ms", "latency_ms"}]` |

화면: `GET /` (분석), `GET /history/` (이력)

상태 확인: `GET /health/` → 200 `{"status": "ok", "postgres": "ok", "redis": "ok"}` / 하나라도 실패하면 503 `"error"` (K8s readinessProbe · `tools/smoke_test.py`가 사용. 추론 서버는 확인하지 않음 — 추론 서버가 꺼져도 이력 조회는 되어야 하므로)

### 예시 — 세션 상세 (형식 설명용, 숫자는 예시 값)

```json
{
  "id": 7, "server": "pc", "model": "yolo11n-pose.pt", "action": "A008", "status": "DONE",
  "rep_count": 7, "ok_count": 7, "avg_fps": 29.6, "avg_infer_ms": 15.1, "avg_latency_ms": 2.0,
  "reps": [{"rep_no": 1, "recognized": "A008", "score": 72.4, "view": "side", "judge": "OK",
            "reasons": [], "metrics": {"depth": 0.48, "knee_min": 76.0, "hip_min": 70.2, "shin_ratio": 0.98},
            "start_s": 3.1, "end_s": 4.4, "keyframe": "/media/keyframes/s7_r1.jpg", "keypoints": [[0.51, 0.22, 0.93], "…"]}]
}
```

## 3. FastAPI 추론 서버

| 메서드 | 경로 | 호출하는 곳 | 요청 | 응답 |
|---|---|---|---|---|
| GET | `/health` | 브라우저 (B1, 3초마다) | — | `{"ready", "server", "model", "templates", "faults"}` (`faults`: 실험 C·D 장애 스위치, 평소 0) |
| POST | `/sessions/{sid}/start` | 캡처 에이전트 | `{"action": "A008"}` | 세션 생성 |
| POST | `/analyze/{sid}` | 캡처 에이전트 (프레임마다) | body: JPEG 바이트, 헤더 `X-Prev-Rtt-Ms` · `X-Frame-Seq`(보낸 순서 번호, 프레임 손실 계산용) | 관절·회차·판정 요약 / 503 실험 D 의도적 실패 (에이전트는 그 프레임만 버림) |
| GET | `/sessions/{sid}/latest` | 브라우저 (계속) | — | 최신 프레임(base64 JPEG) + 관절 + 회차 결과 + `seq` |
| GET | `/sessions/{sid}/summary` | Celery (B4) | — | 회차 결과(대표 프레임 포함) + 평균 성능 (삭제하지 않음) |
| DELETE | `/sessions/{sid}` | Celery (저장 성공 후) / 파일 모드 | — | 메모리에서 세션 삭제 |

## 4. 기타 연동

| 대상 | 방식 | 내용 |
|---|---|---|
| Raspberry Pi LED | `POST {RPI_URL}/led` `{"result": "success" \| "fail"}` | GPIO17 초록 / GPIO27 빨강 2초 |
| 캡처 에이전트 | Django `/api/sessions/active/`를 1초마다 확인 | RUNNING 세션이 있으면 카메라 열고 전송, 없으면 멈춤 |

## 5. 오류 코드

| 코드 | 상황 |
|---|---|
| 400 | 알 수 없는 추론 서버, 필수값 누락 |
| 404 | 없는 세션 / 기준 동작 파일 없음 / RUNNING이 아닌 세션 중지 |
| 204 | 실행 중 세션 없음 (정상) |
