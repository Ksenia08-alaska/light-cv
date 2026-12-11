"""
Настройки Light CV.

Все секреты и параметры окружения читаются из переменных окружения / файла .env.
Локально (Windows) по умолчанию: SQLite, письма в консоль, фоновые задачи в отдельном потоке.
В продакшене: PostgreSQL (DATABASE_URL), Redis + Celery (REDIS_URL), SMTP (EMAIL_URL-переменные).
"""

from datetime import timedelta
from pathlib import Path
import os
import sys

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def env_bool(name: str, default: bool = False) -> bool:
    return env(name, str(default)).lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    return [x.strip() for x in env(name, default).split(",") if x.strip()]


DEBUG = env_bool("DEBUG", True)
SECRET_KEY = env("SECRET_KEY", "dev-insecure-change-me")
if not DEBUG and SECRET_KEY.startswith("dev-"):
    raise RuntimeError("Задайте SECRET_KEY в .env для продакшена")

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1")
# localhost нужен для проверки здоровья контейнера (docker healthcheck)
ALLOWED_HOSTS += [h for h in ("localhost", "127.0.0.1") if h not in ALLOWED_HOSTS]

# Адреса фронтендов — нужны для ссылок в письмах и CORS
APP_URL = env("APP_URL", "http://localhost:5173").rstrip("/")
SITE_URL = env("SITE_URL", "http://localhost:4321").rstrip("/")
API_URL = env("API_URL", "http://localhost:8000").rstrip("/")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "corsheaders",
    "apps.accounts",
    "apps.audit",
    "apps.leads",
    "apps.recruiting",
    "apps.ai",
    "apps.health",
    "apps.billing",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.accounts.admin_guard.AdminGuardMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.accounts.security.AdminLoginGuard",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]

DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
    )
}

AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "ru"
LANGUAGES = [("ru", "Русский"), ("en", "English")]
TIME_ZONE = env("TIME_ZONE", "Europe/Minsk")
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
                    if not DEBUG else "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
MEDIA_URL = "/media/"
MEDIA_ROOT = Path(env("MEDIA_ROOT", str(BASE_DIR / "media")))
DATA_UPLOAD_MAX_MEMORY_SIZE = 12 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 12 * 1024 * 1024
MAX_CV_SIZE = 10 * 1024 * 1024

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- API ---
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.accounts.jwt.DeviceJWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.AnonRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {"anon": "600/hour", "auth": "20/min", "authpoll": "40/min", "candidate": "1200/hour"},
    "EXCEPTION_HANDLER": "apps.accounts.exceptions.exception_handler",
}
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=30),  # продлевается при каждом заходе (ROTATE)
    "ROTATE_REFRESH_TOKENS": True,
    "UPDATE_LAST_LOGIN": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", f"{APP_URL},{SITE_URL}")
CORS_ALLOW_HEADERS = ["accept", "authorization", "content-type", "x-candidate-token", "accept-language"]
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", API_URL)

# --- Безопасность в продакшене ---
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
    SECURE_CONTENT_TYPE_NOSNIFF = True
    X_FRAME_OPTIONS = "DENY"
    SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

# --- Почта ---
EMAIL_HOST = env("EMAIL_HOST", "")
# Если указан SMTP-сервер — письма уходят по-настоящему, иначе печатаются в терминал бэкенда
EMAIL_BACKEND = env("EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend" if EMAIL_HOST else "django.core.mail.backends.console.EmailBackend")
EMAIL_TIMEOUT = int(env("EMAIL_TIMEOUT", "20"))
# Подтверждение почты перед публикацией кампаний и приглашением коллег.
# По умолчанию включено, если настроен SMTP (без SMTP письмо с подтверждением некуда отправить).
SIGNUPS_PER_IP_DAY = int(env("SIGNUPS_PER_IP_DAY", "1000" if "test" in sys.argv else "10"))
REQUIRE_EMAIL_VERIFICATION = env_bool("REQUIRE_EMAIL_VERIFICATION", bool(EMAIL_HOST))
EMAIL_VERIFY_DAYS = 7
# Защита от подбора пароля: после N неудачных попыток вход по этому email закрывается на M минут
LOGIN_MAX_FAILS = 10
LOGIN_LOCK_MINUTES = 15
EMAIL_PORT = int(env("EMAIL_PORT", "587"))
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL", False)
# Отправитель: если DEFAULT_FROM_EMAIL не задан или без имени — берём адрес почтового ящика (EMAIL_HOST_USER)
# и имя «Light CV». Gmail всё равно подставляет адрес авторизованного ящика, поэтому они должны совпадать.
_from = env("DEFAULT_FROM_EMAIL", "").strip() or EMAIL_HOST_USER or "no-reply@localhost"
DEFAULT_FROM_EMAIL = _from if "<" in _from else f'{env("EMAIL_FROM_NAME", "Light CV")} <{_from}>'
SERVER_EMAIL = DEFAULT_FROM_EMAIL
PLATFORM_NOTIFY_EMAILS = env_list("PLATFORM_NOTIFY_EMAILS", "")
# вход без кода подтверждения — только для демо-кабинета (ящик не существует)
CODE_EXEMPT_EMAILS = env_list("CODE_EXEMPT_EMAILS", "demo@lightcv.local")

# --- Фоновые задачи ---
REDIS_URL = env("REDIS_URL", "")
CELERY_BROKER_URL = REDIS_URL or "memory://"
CELERY_RESULT_BACKEND = None
CELERY_TASK_IGNORE_RESULT = True
CELERY_TIMEZONE = TIME_ZONE
CELERY_BEAT_SCHEDULE = {
    "close-due-campaigns": {"task": "apps.recruiting.tasks.close_due_campaigns", "schedule": 600},
    "purge-expired-data": {"task": "apps.recruiting.tasks.purge_expired_data", "schedule": 60 * 60 * 6},
    "check-expiry": {"task": "apps.recruiting.tasks.check_trials", "schedule": 60 * 60},
    "retry-failed-ai": {"task": "apps.recruiting.tasks.retry_failed_ai", "schedule": 60 * 15},
    "billing-tick": {"task": "apps.recruiting.tasks.billing_tick", "schedule": 60 * 60},
    "pulse-tick": {"task": "apps.health.tasks.pulse_tick", "schedule": 60 * 60},
}
# Без Redis задачи выполняются в отдельном потоке внутри процесса (удобно для разработки на Windows)
TASKS_INLINE = not REDIS_URL
if REDIS_URL:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL}}

# --- ИИ (OpenRouter, OpenAI-совместимый API) ---
OPENROUTER_API_KEY = env("OPENROUTER_API_KEY", "").strip().strip("\"'").strip()  # лишние кавычки и пробелы убираем
OPENROUTER_MODEL = env("OPENROUTER_MODEL", "anthropic/claude-sonnet-4.5")
OPENROUTER_FALLBACK_MODEL = env("OPENROUTER_FALLBACK_MODEL", "")  # запасная модель на случай сбоя основной
OPENROUTER_BASE_URL = env("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
AI_TIMEOUT = float(env("AI_TIMEOUT", "90"))

# --- Продукт ---
TRIAL_DAYS = int(env("TRIAL_DAYS", "14"))  # больше не используется: пробный доступ — это бесплатные анкеты
FREE_APPLICATIONS = int(env("FREE_APPLICATIONS", "3"))
STRICT_GRACE_SECONDS = int(env("STRICT_GRACE_SECONDS", "90"))
EXPORT_LINK_HOURS = int(env("EXPORT_LINK_HOURS", "72"))

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
    "loggers": {"django.db.backends": {"level": "WARNING"}},
}

# --- Мониторинг ошибок (Sentry): включается переменной SENTRY_DSN в deploy/.env ---
SENTRY_DSN = env("SENTRY_DSN", "").strip()
if SENTRY_DSN and "test" not in sys.argv:
    from config.monitoring import init as _sentry_init

    _sentry_init(SENTRY_DSN, env("SENTRY_ENVIRONMENT", "production" if not DEBUG else "development"),
                 env("SENTRY_RELEASE", ""), float(env("SENTRY_TRACES_SAMPLE_RATE", "0")))
