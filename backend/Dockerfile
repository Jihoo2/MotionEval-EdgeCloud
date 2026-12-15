# Django · Celery 공용 이미지 (같은 코드, 실행 명령만 다름). 빌드: 프로젝트 루트에서
#   docker build -t motioneval-backend:0.1 -f backend/Dockerfile .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    REFERENCE_DIR=/app/reference MEDIA_ROOT=/app/media
WORKDIR /app/backend

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn==23.*

COPY backend/ .
COPY reference/*.json /app/reference/
RUN python manage.py collectstatic --noinput

EXPOSE 8000 9101
# 기본 = Django. Celery는 K8s에서 command로 바꿔 실행
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "2", "--access-logfile", "-"]
