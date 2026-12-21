# 추론 서버(FastAPI) CPU 이미지 — CI 자동 검사 · 클라우드(CPU) 배포용
# GPU(PC · Jetson)에서는 지금처럼 uvicorn을 직접 실행한다 (CUDA · TensorRT 이미지는 장비마다 다름)
# 빌드 (프로젝트 루트에서): docker build -t motioneval-ai:ci -f ai_service/Dockerfile .
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    REFERENCE_DIR=/app/reference YOLO_CONFIG_DIR=/tmp/Ultralytics
# OpenCV(ultralytics 의존)가 쓰는 시스템 라이브러리
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app/ai_service

# CPU 전용 PyTorch를 먼저 설치 → ultralytics가 CUDA 버전(수 GB)을 받지 않게 함
RUN pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu
COPY ai_service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# 모델 가중치를 이미지에 포함 (실행할 때마다 내려받지 않게)
RUN python -c "from ultralytics import YOLO; YOLO('yolo11n-pose.pt')"

COPY reference/*.json /app/reference/
COPY ai_service/*.py ./

EXPOSE 8001
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8001"]
