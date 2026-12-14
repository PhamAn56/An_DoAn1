"""Django settings for CCES Modular Monolith Backend (Task 14).

Reads secrets from environment variables (never hard-codes production SECRET_KEY
or LLM API keys). Stores private KG/report artifacts outside static/media URLs.
"""
from __future__ import annotations

import os
from pathlib import Path
import secrets

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DEBUG = os.getenv("DJANGO_DEBUG", "true").strip().lower() in ("1", "true", "yes")

_env_secret = os.getenv("DJANGO_SECRET_KEY", "").strip()
if _env_secret:
    SECRET_KEY = _env_secret
elif DEBUG:
    # Ephemeral dev-only key when DJANGO_SECRET_KEY is not set in local .env
    SECRET_KEY = "dev-ephemeral-" + secrets.token_hex(24)
else:
    raise RuntimeError("DJANGO_SECRET_KEY must be set when DJANGO_DEBUG is false")

ALLOWED_HOSTS = [
    h.strip()
    for h in os.getenv("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost,testserver").split(",")
    if h.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "cces_app.apps.CcesAppConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.contrib.staticfiles.middleware.StaticFilesMiddleware"
    if False
    else "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "cces_backend.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "cces_backend.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.getenv("CCES_DB_PATH", str(BASE_DIR / "db.sqlite3")),
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
LOGIN_URL = "/login/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Private local artifact root (NEVER exposed via static/media URLs)
CCES_ARTIFACT_ROOT = Path(
    os.getenv("CCES_ARTIFACT_ROOT", str(BASE_DIR / "private_artifacts"))
).resolve()
CCES_EXTRACTION_CACHE_DIR = Path(
    os.getenv("CCES_EXTRACTION_CACHE_DIR", str(CCES_ARTIFACT_ROOT / "extraction_cache"))
).resolve()
CCES_WORKBOOK_PATH = Path(
    os.getenv("CCES_WORKBOOK_PATH", str(BASE_DIR / "data" / "input" / "Legal_Compliance_Dataset_v2.xlsx"))
).resolve()
CCES_TBOX_PATH = (
    BASE_DIR / "ontology" / "cces_tbox_v1" / "generated" / "cces_tbox.owl"
).resolve()
