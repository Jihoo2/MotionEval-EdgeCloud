"""Django 설정. 환경마다 달라지는 값은 환경변수로 받는다 (없으면 로컬 개발 기본값)."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BASE_DIR.parent


def load_env_file(path):
    """프로젝트 루트 .env를 읽어 환경변수로 넣는다 (이미 있는 값은 덮어쓰지 않음)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


load_env_file(PROJECT_DIR / ".env")

SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")
DEBUG = os.getenv("DEBUG", "1") == "1"
ALLOWED_HOSTS = os.getenv("ALLOWED_HOSTS", "*").split(",")

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.staticfiles",
    "rest_framework",
    "motion",
]

MIDDLEWARE = [
    "motion.metrics.HttpMetricsMiddleware",  # /api/ 요청 수·응답 시간 (모니터링)
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",  # gunicorn(컨테이너)에서 정적 파일 제공
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": False,
    "OPTIONS": {"context_processors": []},
}]

# DB: POSTGRES_DB가 있으면 PostgreSQL, 없으면 로컬 SQLite (B4부터 PostgreSQL 사용)
if os.getenv("POSTGRES_DB"):
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.getenv("POSTGRES_DB"),
        "USER": os.getenv("POSTGRES_USER"),
        "PASSWORD": os.getenv("POSTGRES_PASSWORD"),
        "HOST": os.getenv("DB_HOST", "localhost"),
        "PORT": os.getenv("DB_PORT", "5432"),
    }}
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

LANGUAGE_CODE = "ko-kr"
TIME_ZONE = "Asia/Seoul"
USE_TZ = True

STATIC_URL = "static/"
MEDIA_URL = "media/"
MEDIA_ROOT = Path(os.getenv("MEDIA_ROOT", PROJECT_DIR / "media"))  # 회차 대표 프레임 이미지
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"  # collectstatic 결과 (Docker 이미지 빌드 때 생성)
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# 로그인 없는 로컬 서비스: DRF 인증·권한 끔
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "UNAUTHENTICATED_USER": None,
}

# ---- 프로젝트 설정 ----
REFERENCE_DIR = Path(os.getenv("REFERENCE_DIR", PROJECT_DIR / "reference"))

ACTIONS = {
    "A001": "버피",
    "A008": "스쿼트 점프",
    "A004": "런지",
}


def parse_servers(text):
    """"pc=http://localhost:8001,jetson=http://192.168.0.20:8001" → {"pc": "...", "jetson": "..."}"""
    return dict(item.strip().split("=", 1) for item in text.split(",") if "=" in item)


# 추론 서버 목록 (B1). 브라우저와 캡처 에이전트 둘 다 이 주소로 접속한다.
INFER_SERVERS = parse_servers(os.getenv("INFER_SERVERS", "pc=http://localhost:8001"))
# 서버(Celery)가 추론 서버에 접속할 주소. K8s Pod 안에서는 localhost가 Pod 자신이라 따로 지정
# 예: pc=http://host.minikube.internal:8001 (없으면 INFER_SERVERS와 같음)
INFER_SERVERS_INTERNAL = {**INFER_SERVERS, **parse_servers(os.getenv("INFER_SERVERS_INTERNAL", ""))}

# ---- B4: Celery · 라즈베리파이 ----
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
CELERY_TASK_IGNORE_RESULT = True
RPI_URL = os.getenv("RPI_URL", "")  # 비어 있으면 LED 전송을 건너뜀
SAVE_DELAY_S = 1.5  # [중지] 후 에이전트가 마지막 프레임을 보낼 시간을 주고 저장 시작
