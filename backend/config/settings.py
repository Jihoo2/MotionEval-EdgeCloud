"""Django 설정. 환경마다 달라지는 값은 환경변수로 받는다 (없으면 로컬 개발 기본값)."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BASE_DIR.parent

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
    "django.middleware.security.SecurityMiddleware",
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
STATICFILES_DIRS = [BASE_DIR / "static"]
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
