# MotionEval-EdgeCloud

VICON 모션캡처로 만든 **정석 기준 동작**과 웹캠으로 찍은 **실제 동작**을 비교해 OK/NG를 판정하는 시스템입니다.
같은 추론 서버를 **Edge(Jetson Orin Nano Super)** 와 **Cloud(AWS EC2 G5)** 에 올려 FPS·판정시간·네트워크 지연을 비교합니다.

## 1. 프로젝트 소개

| 항목 | 내용 |
|---|---|
| 판정 동작 | 버피(A001) · 스쿼트 점프(A008) · 런지(A004) |
| 기준 데이터 | VICON GLB (B001 · B008 · B014) → COCO 17점 3D/2D 기준 JSON |
| 포즈 모델 | YOLO11n-pose |
| 판정 방식 | 정석 기준에서 벗어나면 NG (기준 동작과 DTW 유사도 + 정석 규칙) |

## 2. 주요 기능 (화면 버튼)

| ID | 버튼 | 상태 |
|---|---|---|
| B1 | 추론 서버 선택 (Jetson / AWS G5) | ✅ 구현 (PC 서버 · Jetson 배포 진행 중: [edge/JETSON.md](edge/JETSON.md)) |
| B2 | 동작 선택 · 기준 동작 3D 재생 | ✅ 구현 |
| B3 | 분석 시작 (실시간 판정 · 회차 기록 · OK/NG 표시) | ✅ 구현 (IP Webcam · 영상 파일) |
| B4 | 중지 · 저장 · 라즈베리파이 LED | ✅ 구현 (Celery · PostgreSQL · 가상 LED) |
| B5 | 판정 이력 · 서버별 비교 · NG 회차 리뷰 (내 자세 vs 기준 자세) | ✅ 구현 |

버튼별 파이프라인: [docs/06_실행검증및연결도.md](docs/06_실행검증및연결도.md)

## 3. 시스템 아키텍처

![architecture](docs/images/architecture.png)

## 4. 폴더 구조

```text
MotionEval-EdgeCloud/
├── tools/          # 오프라인 도구: GLB → 기준 JSON, 가짜 IP Webcam(영상 파일 → MJPEG)
├── reference/      # 기준 동작 JSON (A001 · A004 · A008)
├── backend/        # Django · DRF · 화면 (templates, static/js)
├── ai_service/     # FastAPI 추론 서버 (pose → angles → session → classify · similarity → judge)
├── capture/        # 영상(IP Webcam · 파일) → 추론 서버 전송
├── edge/           # Raspberry Pi LED 서버 (rpi_led.py) · Jetson 배포 안내 (JETSON.md)
├── monitoring/     # Prometheus · Grafana (예정)
├── deploy/         # Docker · Kubernetes (예정)
├── compose.yaml    # PostgreSQL · Redis
├── .env.example    # 환경변수 양식 (.env는 Git 제외)
└── docs/           # 산출물 문서 · 이미지
```

## 5. 실행 방법 (현재: B1 ~ B4)

```bash
# 0) 가상환경
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt numpy

# 1) 기준 JSON 만들기 (VICON GLB가 있는 폴더 지정, 최초 1회)
mkdir -p reference/glb   # GLB 3개(B001_T002 · B008_T002 · B014_T001) 복사, Git 제외
python tools/build_reference.py --glb-dir reference/glb

# 2) PostgreSQL · Redis (Docker) + 환경변수
cp .env.example .env          # 비밀번호만 바꾸기
docker compose up -d
docker compose ps             # postgres · redis 모두 healthy

# 3) Django (터미널: django)
cd backend
python manage.py migrate
python manage.py runserver 0.0.0.0:8000

# 4) Celery Worker (터미널: celery)
cd backend && celery -A config worker -l info

# 5) 라즈베리파이 LED 서버 — 라즈베리파이 연결 전에는 PC에서 가상 LED (터미널: led, .env에 RPI_URL=http://localhost:5000)
python edge/rpi_led.py
```

브라우저: http://localhost:8000/

```bash
# 6) 추론 서버 (터미널: ai)
pip install -r ai_service/requirements.txt -r capture/requirements.txt
cd ai_service && SERVER_NAME=pc uvicorn main:app --host 0.0.0.0 --port 8001

# 7) 캡처 에이전트 (터미널: capture, 프로젝트 루트) → 화면에서 [분석 시작]
python capture/capture.py

# (화면 없이) 영상 파일로 테스트
python capture/capture.py --video <영상.mp4> --action A008
```

- 추론 서버 목록: `INFER_SERVERS="pc=http://localhost:8001,jetson=http://<Jetson IP>:8001"` 환경변수로 Django 실행
- 휴대폰 IP Webcam 앱 → 서버 시작 → 화면의 IP·포트 칸에 입력 (PC와 같은 와이파이)
- 휴대폰 없이 기존 영상으로 화면 테스트: `python tools/fake_ipcam.py --video <영상.mp4>` → IP 칸 `127.0.0.1`, 포트 `8090`

- VICON 원본(GLB·FBX)은 Git에 올리지 않습니다. 기준 JSON만 `reference/`에 커밋합니다.
- Three.js는 CDN(jsdelivr)에서 불러오므로 인터넷 연결이 필요합니다.

## 6. 설계 문서

| 문서 | 내용 |
|---|---|
| [06_실행검증및연결도.md](docs/06_실행검증및연결도.md) | 버튼별 파이프라인 · 파일·함수 · 검증 |
