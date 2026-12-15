"""YOLO11n-pose로 프레임에서 사람 1명의 관절 17점을 추출한다."""
import os

import cv2
import numpy as np
from ultralytics import YOLO

MODEL_PATH = os.getenv("POSE_MODEL", "yolo11n-pose.pt")  # Jetson에서는 TensorRT .engine 경로
HALF = os.getenv("POSE_HALF", "0") == "1"  # 1이면 FP16 추론 (GPU 전용, 최적화 실험 OPT-1)
MODEL_TAG = os.path.basename(MODEL_PATH) + (" fp16" if HALF else "")  # B5 통계·Grafana에서 구분


def load_model():
    """포즈 모델을 불러오고 빈 이미지로 한 번 예열한다."""
    model = YOLO(MODEL_PATH)
    model(np.zeros((480, 640, 3), np.uint8), verbose=False, half=HALF)
    return model


def decode_jpeg(data):
    """JPEG 바이트 → BGR 이미지."""
    return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)


def extract_keypoints(model, frame):
    """가장 큰 사람의 (xy (17,2), conf (17,))를 반환한다. 사람이 없으면 None."""
    r = model(frame, verbose=False, half=HALF)[0]
    if r.keypoints is None or r.boxes is None or len(r.boxes) == 0:
        return None
    wh = r.boxes.xywh[:, 2:].cpu().numpy()
    i = int(np.argmax(wh[:, 0] * wh[:, 1]))
    xy = r.keypoints.xy[i].cpu().numpy()
    conf = r.keypoints.conf[i].cpu().numpy() if r.keypoints.conf is not None else np.ones(17)
    return xy, conf
