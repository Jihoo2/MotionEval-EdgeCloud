# 02. ERD

## 1. 데이터 저장 위치

| 저장소 | 내용 | 수명 |
|---|---|---|
| PostgreSQL 16 (Docker, 포트 5433) | 세션 · 회차 결과 | 영구 |
| `media/keyframes/` | 회차 대표 프레임 JPEG | 영구 (DB에는 경로만) |
| `reference/*.json` | 기준 동작 (GLB → 3D 좌표 + 방향별 2D 투영) | 고정 (GLB에서 다시 만들 수 있음) |
| 추론 서버 메모리 | 진행 중 세션의 프레임 특징값, 최근 300프레임 JPEG | 저장 성공 후 삭제 |
| Redis | Celery 작업 큐 (저장 작업) | 처리 후 사라짐 |

> 산출물 양식의 Lakehouse · Data Mart는 이 프로젝트 규모(테이블 2개)에서는 쓰지 않는다.
> 대신 B5 통계 API가 세션 테이블을 서버·모델별로 묶어 **집계 뷰(Data Mart 역할)** 를 만든다.

## 2. ERD

```mermaid
erDiagram
    SESSION ||--o{ REP_RESULT : "회차 결과"
    SESSION {
        int id PK
        varchar server "pc / jetson / aws"
        varchar model "yolo11n-pose.pt / .engine"
        varchar action "A001 / A008 / A004"
        varchar camera_url
        varchar status "RUNNING / STOPPING / DONE / FAILED"
        datetime started_at
        datetime ended_at
        int rep_count
        int ok_count
        float avg_fps
        float avg_infer_ms
        float avg_latency_ms
    }
    REP_RESULT {
        int id PK
        int session_id FK
        int rep_no
        varchar recognized "인식 동작"
        float score "유사도 0~100"
        varchar view "front / diag / side"
        varchar judge "OK / NG / CHECK"
        json reasons
        json metrics "depth, knee_min, hip_min, shin_ratio"
        float start_s
        float end_s
        file keyframe "keyframes/sN_rM.jpg"
        json keypoints "17 x [x, y, conf]"
    }
    REFERENCE_JSON ||..o{ SESSION : "action으로 참조 (파일)"
    REFERENCE_JSON {
        varchar action_id
        varchar label
        int fps
        array frames3d
        object views "front / diag / side 2D"
    }
```

## 3. 관계 규칙

| 관계 | 규칙 |
|---|---|
| Session 1 : N RepResult | 세션을 지우면 회차도 같이 삭제 (CASCADE) |
| Session.action → reference JSON | DB 외래키가 아니라 파일 이름(`reference/<action>.json`)으로 연결 |
| Session.server → 추론 서버 주소 | DB가 아니라 `.env`의 `INFER_SERVERS`로 연결 |
| 정렬 | 세션은 최신순(-id), 회차는 세션 · 회차 번호순 |

## 4. 데이터 흐름

```
IP Webcam ─▶ 캡처 PC ─(JPEG)─▶ 추론 서버 메모리 ─(요약 JSON, [중지] 후)─▶ Celery ─▶ PostgreSQL + media/
                                                                                         │
                                       브라우저 ◀── Django API (이력·통계) ◀──────────────┘
```
