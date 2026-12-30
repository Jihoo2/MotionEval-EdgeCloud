# MotionEval-EdgeCloud

**VICON 모션캡처로 만든 전문가 기준 동작**과 **휴대폰 카메라로 찍은 내 동작**을 실시간으로 비교해, 운동 1회마다 **OK / NG / CHECK와 이유**를 알려 주는 시스템입니다.
추론 서버는 PC(GPU) · Cloud(AWS EC2) · Edge(Jetson) 중 하나를 골라 붙이고, 웹 · DB · 비동기 저장은 Kubernetes에서 운영합니다.

> 개인 프로젝트 (교과 15 · 1인 개발) · 2026.12

## 1. 프로젝트 소개 및 해결하려는 문제

| 항목 | 내용 |
|---|---|
| 문제 | 혼자 운동하면 자세가 맞는지 알기 어렵고, 전문가 기준과 비교해 줄 사람이 없다 |
| 해결 | 카메라 영상만으로 회차를 나누고, 전문가 기준 동작과의 유사도 + 정석 규칙으로 판정 |
| 기준 데이터 | 교과 10에서 VICON 스튜디오로 촬영한 맨몸운동 GLB → COCO 17점 3D · 방향별(정면·대각·측면) 2D 기준 |
| AI 적용 이유 | 자세 추정(YOLO11n-pose)으로 관절 좌표를 얻고, 학습 없이 기준 템플릿 비교(DTW)로 동작 인식·평가 |
| 대상 동작 | 버피(A001) · 스쿼트 점프(A008) · 런지(A004) |

## 2. 주요 기능 및 시연

| ID | 기능 | 내용 |
|---|---|---|
| B1 | 추론 서버 선택 | PC / Jetson / AWS 중 선택, 연결 상태·모델 이름 표시 |
| B2 | 기준 동작 재생 | 선택한 동작의 VICON 기준 동작을 3D(Three.js)로 반복 재생 |
| B3 | 실시간 분석 | IP Webcam 영상 → 관절선 표시, 회차가 끝날 때마다 OK/NG/CHECK · 점수 · 이유 |
| B4 | 저장 · 장비 연동 | 중지하면 Celery가 회차 결과·대표 프레임을 저장 / 운동 중 회차마다 **라즈베리파이에 자세 알림** |
| B5 | 이력 · 통계 · NG 리뷰 | 서버·모델별 FPS·판정시간 비교, NG 회차의 내 자세와 기준 자세를 나란히 비교 |

| 실시간 분석 · NG 리뷰 | 모니터링 (Grafana) |
|---|---|
| ![card](docs/images/k8s_history_card.png) | ![grafana](docs/images/grafana_dashboard.png) |

[![시연 영상](docs/demo/demo_preview.gif)](docs/demo/MotionEval_demo.mp4)

▶ 전체 시연 영상 (31초, 자막 포함): [docs/demo/MotionEval_demo.mp4](docs/demo/MotionEval_demo.mp4)

## 3. 기술 스택 및 시스템 아키텍처

![architecture](docs/images/architecture.png)

| 영역 | 기술 |
|---|---|
| AI | YOLO11n-pose (ultralytics), DTW 유사도, 규칙 판정 — 추가 학습 없음 |
| 기준 데이터 | VICON GLB → 순기구학(FK) → COCO 17점, Three.js |
| 추론 서버 | FastAPI · uvicorn (PC RTX 3060 · AWS EC2 `c7i-flex.large` CPU / 향후 Jetson TensorRT) |
| 웹 · API | Django 5.2 · DRF, HTML/JS (캔버스 오버레이) |
| DB · 비동기 | PostgreSQL 16, Redis 7, Celery 5.5 |
| 장비 | IP Webcam(휴대폰) + OpenCV 캡처 에이전트, Raspberry Pi 자세 알림 (SSH 터널, 회차별 OK·자세 오류·판정 보류) |
| 모니터링 | Prometheus · Grafana · Discord 알림 |
| 배포 | Docker, Kubernetes(minikube) — Deployment · StatefulSet · PVC · HPA, AWS EC2 |
| CI/CD | GitHub Actions (빌드 · 자동 검사 · Artifact) → `deploy/watch.sh`로 EC2 자동 배포 |

## 4. 핵심 성능 및 개선 결과

| 구분 | 결과 | 문서 |
|---|---|---|
| 판정 정확도 (조정용 val) | 97.6% (42회), 정석 오판정 0% | [09](docs/09_AI실험및성능개선보고서.md) |
| 판정 정확도 (**처음 보는 test, 1회 실행**) | **65.5% (19/29)** — 촬영 조건이 바뀌면 크게 떨어짐 | [09](docs/09_AI실험및성능개선보고서.md) |
| 실패 원인 분석 | ① 걷는 장면이 서 있는 기준을 부풀림(잘라 재실행으로 확인: 회차 18→26) ② 대각 런지를 측면으로 오인식 ③ 착지 오검출 ④ 엎드린 자세 관절 오인식 | [09](docs/09_AI실험및성능개선보고서.md), [06](docs/06_실행검증및연결도.md) |
| 실시간 처리 | 29.9 FPS, 프레임 처리 평균 14.7 ms / p95 26.4 ms (30fps 한계 33 ms) | [10](docs/10_시스템모니터링및최적화보고서.md) |
| 병목 | YOLO 추론(pose)이 프레임 처리의 84% | [10](docs/10_시스템모니터링및최적화보고서.md) |
| 최적화 실험 | FP16 추론 → 평균 +1.9 ms로 오히려 느려져 **미채택** (작은 모델은 고정 비용이 큼 → TensorRT로 이어감) | [10](docs/10_시스템모니터링및최적화보고서.md) |
| 자동 확장 | HPA: 부하 15초 만에 Django 1 → 4 Pod, 부하 중지 5분 후 1 Pod. 확장 시 다음 병목은 PostgreSQL | [12](docs/12_서비스배포및운영보고서.md) |
| 장애 복구 | Django Pod 강제 삭제 → 6초 만에 자동 복구, PostgreSQL Pod 삭제 → 데이터 유지, Celery Pod 삭제 → 2초 복구 (K8S-E) · 수동 확장 1→2→1 (K8S-F) | [12](docs/12_서비스배포및운영보고서.md) |
| CI | push마다 GitHub Actions가 추론 서버 CPU 이미지 빌드 → `ci/probe.py` 자동 검사 (CPU도 GPU와 같은 판정: 4회 · OK 2회) | [12](docs/12_서비스배포및운영보고서.md) |
| CD (AWS EC2) | push만으로 EC2 추론 서버 자동 교체 (push → 새 버전 실행 약 12분), 배포 실패 시 이전 버전 자동 복원 | [12](docs/12_서비스배포및운영보고서.md) |
| Edge vs Cloud | AWS(시드니) 프레임 왕복 0.91초 → 원인은 CPU(78ms)가 아니라 **프레임마다 새 TCP 연결 × 거리** → 연결 재사용(OPT-5)으로 **0.30초 (처리량 3배)**, 판정은 PC와 같음 (4회 · OK 2회) | [10](docs/10_시스템모니터링및최적화보고서.md) |
| 알림 | 추론 서버 다운 → Discord FIRING · RESOLVED 확인 | [10](docs/10_시스템모니터링및최적화보고서.md) |
| 장비 연동 | 운동 중 회차마다 Raspberry Pi에 판정 알림 (자세 오류 빨강 · 이유 표시), PC 판정과 4회 · OK 2회 일치 | [11](docs/11_EdgeAI및장비연동보고서.md) |

## 5. 역할 및 개인 기여도

1인 프로젝트로 기획 · 설계 · 구현 · 평가 · 배포를 모두 직접 수행했습니다.

| 영역 | 직접 한 일 |
|---|---|
| 기준 데이터 | VICON GLB 순기구학 · COCO 매핑 · 방향별 2D 투영 (Maya 3D 강사 경력의 리깅 지식 활용) |
| AI 판정 | 회차 분할, DTW 유사도, 학습 없는 동작 인식, 규칙·CHECK 판정 설계 |
| 평가 | val/test 분리, 판정 실행 **전에** 정답표 커밋, 테스트 1회 실행, 원인 분석 (실패 결과도 그대로 기록) |
| 서비스 | FastAPI 추론 서버, Django·DRF·Celery 파이프라인, 화면 2개, 캡처 에이전트, Raspberry Pi 알림 |
| 운영 | Prometheus·Grafana 지표 설계, Discord 알림, Docker 이미지, K8s 매니페스트·HPA·장애 복구 검증 |
| 문제 해결 예 | 관절선이 영상보다 늦게 보임 → 분석한 프레임 자체를 화면에 표시 / K8s 자동 환경변수(`CELERY_METRICS_PORT`) 충돌 → `enableServiceLinks: false` |

## 6. 실행 방법

### 6-1. 로컬 (개발)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt -r ai_service/requirements.txt -r capture/requirements.txt
cp .env.example .env                       # 비밀번호만 바꾸기
python tools/build_reference.py --glb-dir reference/glb   # 기준 JSON (최초 1회, GLB는 Git 제외)
docker compose up -d                       # PostgreSQL · Redis · Prometheus · Grafana

# 터미널별 실행
cd backend && python manage.py migrate && python manage.py runserver 0.0.0.0:8000   # django
cd backend && celery -A config worker -l info --pool=solo                            # celery
cd ai_service && SERVER_NAME=pc uvicorn main:app --host 0.0.0.0 --port 8001          # ai
python capture/capture.py                                                            # capture
```

브라우저 http://localhost:8000 → IP Webcam 주소 입력 → [분석 시작]
휴대폰 없이: `python tools/fake_ipcam.py --video <영상.mp4>` → IP `127.0.0.1`, 포트 `8090`

### 6-2. Kubernetes (minikube)

```bash
minikube start --driver=docker --cpus=4 --memory=6g && minikube addons enable metrics-server
docker build -t motioneval-backend:0.4 -f backend/Dockerfile . && minikube image load motioneval-backend:0.4
kubectl apply -f deploy/k8s/00-namespace.yaml
kubectl -n motioneval create secret generic motioneval-secret \
  --from-literal=POSTGRES_PASSWORD="$(grep ^POSTGRES_PASSWORD= .env | cut -d= -f2-)" \
  --from-literal=SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(40))')"
kubectl apply -f deploy/k8s/
bash scripts/start_k8s.sh        # Ready 대기 + port-forward(8000 · 9101) + 상태 확인 — 다음부터는 이것만 (끄기: bash scripts/stop_k8s.sh)
```

추론 서버(ai)와 캡처 에이전트는 K8s 밖(PC)에서 6-1처럼 실행합니다. 자세한 내용: [12](docs/12_서비스배포및운영보고서.md)

### 시연 한 번에 켜기 · 끄기

```bash
bash scripts/start_all.sh    # K8s + 추론 서버 + Raspberry Pi 알림 (백그라운드)
bash scripts/stop_all.sh
```
Pi 최초 설정(SSH 키 · `edge/pi.env`): [edge/rpi_alert/README.md](edge/rpi_alert/README.md)

### 6-3. AWS EC2 추론 서버 (CI/CD)

```bash
cp deploy/ec2.env.example deploy/ec2.env       # EC2_IP · 키 파일 경로 (Git 제외)
DIR=$(bash deploy/fetch.sh) && bash deploy/send.sh "$DIR"   # 수동 배포: CI 통과 이미지 → EC2
bash deploy/watch.sh                           # 자동 배포: push → CI 성공 → EC2 교체
bash deploy/set_ip.sh <새 IP>                  # EC2 재시작 후 IP 반영 (ec2.env · K8s)
```

자세한 내용: [deploy/README.md](deploy/README.md)

### 6-4. 평가 · 지표

```bash
python tools/eval_videos.py --split val --video-dir <영상 폴더>    # 판정 정확도 (val / test / trim)
python tools/prom_report.py --window 1m --label baseline          # 처리시간 · 자원 사용량
python tools/smoke_test.py --video <영상> --action A008            # 전체 파이프라인 1회 점검 → PASS
python tools/load_test.py --label A --runs 1 --video <영상> --action A008   # 실험 A~D (docs/10 6장)
```

## 7. 산출물

| 번호 | 문서 | 상태 |
|---|---|---|
| 01 | [기능정의서](docs/01_기능정의서.md) — 기능, 업무 규칙, OK·NG·CHECK 기준 | ✅ |
| 02 | [ERD](docs/02_ERD.md) | ✅ |
| 03 | [테이블 명세서](docs/03_테이블명세서.md) — 컬럼, 데이터 매핑, KPI | ✅ |
| 04 | [API 명세서](docs/04_API명세서.md) — Django 9개 · FastAPI 6개 | ✅ |
| 05 | [화면 설계서](docs/05_화면설계서.md) | ✅ |
| 06 | [실행 검증 및 연결도](docs/06_실행검증및연결도.md) — 버튼별 파이프라인, 판정 조정·테스트 기록 | ✅ |
| 07 | [공통 개발 규약](docs/07_공통개발규약.md) | ✅ |
| 08 | [AI 모델 개발 계획 및 설계서](docs/08_AI모델개발계획및설계서.md) — 판정 구조, 데이터 분할, 실험계획 | ✅ |
| 09 | [AI 실험 및 성능 개선 보고서](docs/09_AI실험및성능개선보고서.md) | ✅ |
| 10 | [시스템 모니터링 및 최적화 보고서](docs/10_시스템모니터링및최적화보고서.md) | ✅ |
| 11 | [Edge AI 및 장비 연동 보고서](docs/11_EdgeAI및장비연동보고서.md) — Raspberry Pi 자세 알림 (Jetson은 3D_simul에서 수행) | ✅ |
| 12 | [서비스 배포 및 운영 보고서](docs/12_서비스배포및운영보고서.md) | ✅ |

## 폴더 구조

```text
MotionEval-EdgeCloud/
├── ai_service/   # FastAPI 추론 서버 (pose → angles → session → similarity · classify → judge, metrics)
├── backend/      # Django · DRF · Celery · 화면 (templates, static/js), Dockerfile
├── capture/      # IP Webcam · 영상 파일 → 추론 서버 전송
├── edge/         # Raspberry Pi 자세 알림(rpi_alert), Jetson 배포 안내
├── tools/        # GLB → 기준 JSON, 가짜 IP Webcam, 일괄 평가, Prometheus 지표 추출, smoke test, 실험 A~D
├── reference/    # 기준 동작 JSON
├── configs/      # 평가 정답표 (val · test · trim)
├── monitoring/   # Prometheus 설정, Grafana 데이터 소스 · 대시보드
├── deploy/k8s/   # Kubernetes 매니페스트
├── docs/         # 산출물 01~12, 증명 화면
├── compose.yaml · compose.override.yaml
└── .env.example  # 환경변수 양식 (.env는 Git 제외)
```

VICON 원본(GLB · FBX), 가중치(`*.pt`), 테스트 영상은 Git에 올리지 않습니다.
