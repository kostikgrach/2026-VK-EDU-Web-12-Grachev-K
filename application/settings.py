"""Настройки учебного проекта. Локальные переменные читаются из .env."""
import os
import sys
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / os.getenv("DJANGO_ENV_FILE", ".env.local"))
DEBUG = os.getenv("DJANGO_DEBUG", "1").lower() in {"1", "true", "yes"}
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    raise ImproperlyConfigured("Укажите DJANGO_SECRET_KEY в .env.local или переменных окружения.")
if not DEBUG and SECRET_KEY.startswith("django-insecure-"):
    raise ImproperlyConfigured("Укажите DJANGO_SECRET_KEY при отключённом DEBUG.")
ALLOWED_HOSTS = [host.strip() for host in os.getenv(
    "DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]"
).split(",") if host.strip()]

INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "core", "questions",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "application.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "core.context_processors.community",
    ]},
}]
WSGI_APPLICATION = "application.wsgi.application"
ASGI_APPLICATION = "application.asgi.application"
DATABASES = {'default': {
    'ENGINE': 'django.db.backends.postgresql',
    'NAME': os.getenv('DB_NAME', 'neuroforum'),
    'USER': os.getenv('DB_USER', 'neuroforum'),
    'PASSWORD': os.getenv('DB_PASSWORD', ''),
    'HOST': os.getenv('DB_HOST', '127.0.0.1'),
    'PORT': os.getenv('DB_PORT', '5432'),
    'CONN_MAX_AGE': 60,
}}
LANGUAGE_CODE = "ru-ru"
TIME_ZONE = "Europe/Moscow"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "static"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Toolbar подключается исключительно в режиме разработки.
if DEBUG:
    INSTALLED_APPS.append('debug_toolbar')
    MIDDLEWARE.insert(0, 'debug_toolbar.middleware.DebugToolbarMiddleware')
    INTERNAL_IPS = ['127.0.0.1', '::1']
    DEBUG_TOOLBAR_CONFIG = {'IS_RUNNING_TESTS': False}

LOGIN_URL = 'core:login'
LOGIN_REDIRECT_URL = 'questions:index'
CSRF_FAILURE_VIEW = 'core.views.csrf_failure'
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# Redis: отдельные логические БД для кеша, очереди, расписания и результатов.
REDIS_HOST = os.getenv('REDIS_HOST', '127.0.0.1')
REDIS_PORT = int(os.getenv('REDIS_PORT', '56379'))
REDIS_CACHE_DB = int(os.getenv('REDIS_CACHE_DB', '0'))
REDIS_BROKER_DB = int(os.getenv('REDIS_BROKER_DB', '1'))
REDIS_BEAT_DB = int(os.getenv('REDIS_BEAT_DB', '2'))
REDIS_RESULT_DB = int(os.getenv('REDIS_RESULT_DB', '3'))

def redis_url(db):
    return f'redis://{REDIS_HOST}:{REDIS_PORT}/{db}'

CACHES = {'default': {
    'BACKEND': 'django_redis.cache.RedisCache',
    'LOCATION': redis_url(REDIS_CACHE_DB),
    'TIMEOUT': 600,
    'OPTIONS': {'CLIENT_CLASS': 'django_redis.client.DefaultClient',
                'IGNORE_EXCEPTIONS': True, 'SOCKET_CONNECT_TIMEOUT': 1, 'SOCKET_TIMEOUT': 1},
}}
CELERY_BROKER_URL = redis_url(REDIS_BROKER_DB)
CELERY_RESULT_BACKEND = redis_url(REDIS_RESULT_DB)
CELERY_BEAT_SCHEDULER = 'redbeat.RedBeatScheduler'
CELERY_REDBEAT_REDIS_URL = redis_url(REDIS_BEAT_DB)
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_SERIALIZER = 'json'
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_PUBLISH_RETRY = False
CELERY_BROKER_TRANSPORT_OPTIONS = {'socket_connect_timeout': 2, 'socket_timeout': 2}
SIDEBAR_REFRESH_SECONDS = int(os.getenv('SIDEBAR_REFRESH_SECONDS', '300'))
CELERY_BEAT_SCHEDULE = {
    'popular-tags': {'task': 'core.tasks.refresh_popular_tags', 'schedule': SIDEBAR_REFRESH_SECONDS},
    'best-members': {'task': 'core.tasks.refresh_best_members', 'schedule': SIDEBAR_REFRESH_SECONDS},
}
CENTRIFUGO_API_URL = os.getenv('CENTRIFUGO_API_URL', 'http://127.0.0.1:58000/api/publish')
CENTRIFUGO_API_KEY = os.getenv('CENTRIFUGO_API_KEY', '')
CENTRIFUGO_TOKEN_SECRET = os.getenv('CENTRIFUGO_TOKEN_SECRET', '')
CENTRIFUGO_WS_PATH = os.getenv('CENTRIFUGO_WS_PATH', '/connection/websocket')
EMAIL_BACKEND = os.getenv('EMAIL_BACKEND', 'django.core.mail.backends.smtp.EmailBackend')
EMAIL_HOST = os.getenv('EMAIL_HOST', '127.0.0.1')
EMAIL_PORT = int(os.getenv('EMAIL_PORT', '11025'))
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = os.getenv('EMAIL_USE_TLS', '0').lower() in {'1', 'true', 'yes'}
EMAIL_TIMEOUT = 5
DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', 'forum@neuroforum.local')
SITE_URL = os.getenv('SITE_URL', 'http://127.0.0.1:8001').rstrip('/')
# Тесты не зависят от запущенных Redis и SMTP.
if 'test' in sys.argv:
    CACHES = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}
    EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'
