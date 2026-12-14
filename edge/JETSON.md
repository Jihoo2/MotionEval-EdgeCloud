# Jetson Orin Nano Super 배포 (추론 서버 TYPE A)

> 환경: JetPack 6.2.1 (L4T R36.4.4) · Ubuntu 22.04 · Python 3.10 · CUDA 12.6 · TensorRT 10.3
> 목표: PC와 **같은 `ai_service`** 를 Jetson에서 실행 → `.pt`(PyTorch) → `.engine`(TensorRT) 순서로 비교
> 참고: Ultralytics 공식 가이드 "NVIDIA Jetson — Run on JetPack 6.1" (JetPack 6.x 공통)

## 0. 확인 (Jetson 터미널 / SSH)

```bash
cat /etc/nv_tegra_release      # R36 (release), REVISION: 4.4
python3 --version              # 3.10.x
df -h /                        # 여유 4GB 이상 (torch 설치에 필요)
hostname -I                    # Jetson IP → PC에서 접속할 주소
```

PC와 Jetson은 같은 와이파이(공유기)에 있어야 한다.

## 1. 코드 받기 + 가상환경

```bash
git clone https://github.com/Jihoo2/MotionEval-EdgeCloud.git ~/MotionEval-EdgeCloud
cd ~/MotionEval-EdgeCloud
python3 -m venv --system-site-packages .venv   # JetPack의 TensorRT 파이썬 모듈을 그대로 쓰기 위해
source .venv/bin/activate
pip install -U pip
pip install -r ai_service/requirements.txt
```

## 2. Jetson용 PyTorch로 교체

`pip install ultralytics`가 깔아 준 torch는 Jetson GPU를 쓰지 못하므로 Jetson용 wheel로 바꾼다.

```bash
pip install https://github.com/ultralytics/assets/releases/download/v0.0.0/torch-2.10.0-cp310-cp310-linux_aarch64.whl
pip install https://github.com/ultralytics/assets/releases/download/v0.0.0/torchvision-0.25.0-cp310-cp310-linux_aarch64.whl

# torch 2.10 의존성 (cuDSS)
wget https://developer.download.nvidia.com/compute/cudss/0.7.1/local_installers/cudss-local-tegra-repo-ubuntu2204-0.7.1_0.7.1-1_arm64.deb
sudo dpkg -i cudss-local-tegra-repo-ubuntu2204-0.7.1_0.7.1-1_arm64.deb
sudo cp /var/cudss-local-tegra-repo-ubuntu2204-0.7.1/cudss-*-keyring.gpg /usr/share/keyrings/
sudo apt-get update && sudo apt-get -y install cudss

python -c "import torch, torchvision, tensorrt; print(torch.__version__, torch.cuda.is_available(), torchvision.__version__, tensorrt.__version__)"
```

`... True ... 10.3.0` 이 나오면 성공. 에러가 나면 출력 전체를 기록한다 (다른 버전 wheel로 바꿔야 할 수 있음).

## 3. PyTorch(.pt)로 먼저 실행

```bash
cd ~/MotionEval-EdgeCloud/ai_service
SERVER_NAME=jetson uvicorn main:app --host 0.0.0.0 --port 8001
```

PC 브라우저에서 `http://<Jetson IP>:8001/health` → `"ready": true, "model": "yolo11n-pose.pt"`

## 4. PC 쪽 연결

PC 프로젝트 루트 `.env`:

```text
INFER_SERVERS=pc=http://localhost:8001,jetson=http://<Jetson IP>:8001
```

django · celery 재시작 → 화면 추론 서버에서 `jetson` 선택 → 같은 테스트 영상(EXT_S06 스쿼트 점프)으로 분석 → [중지]
→ B5 비교표에 `jetson | yolo11n-pose.pt` 줄 추가

## 5. TensorRT 변환 후 실행

```bash
cd ~/MotionEval-EdgeCloud/ai_service
yolo export model=yolo11n-pose.pt format=engine half=True device=0   # 수 분 소요 → yolo11n-pose.engine
POSE_MODEL=yolo11n-pose.engine SERVER_NAME=jetson uvicorn main:app --host 0.0.0.0 --port 8001
```

- `.engine`은 만든 장비 전용이다 (PC·다른 Jetson에서 재사용 불가, Git 제외).
- 같은 영상으로 다시 분석 → B5 비교표에 `jetson | yolo11n-pose.engine` 줄 추가

## 6. 측정 조건 통일 (비교 실험)

| 항목 | 값 |
|---|---|
| 전원 모드 | `sudo nvpmodel -q` → 25W 확인, 측정 전 `sudo jetson_clocks` |
| 입력 | 가짜 IP Webcam (PC) · EXT_S06_A008 · 같은 길이 |
| 비교 대상 | PC(.pt) / Jetson(.pt) / Jetson(.engine) / (AWS G5) |
| 지표 | 평균 FPS · 판정시간 · 네트워크 지연 · OK 비율 (B5 비교표) |

결과는 `docs/11_EdgeAI및장비연동보고서.md`에 기록한다.
