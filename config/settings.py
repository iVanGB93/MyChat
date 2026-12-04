"""
Django settings for config project — ChatConnect.
Real-time chat, voice call, and video call application.
"""

import json
import os
from datetime import timedelta
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv
from .runtime_config import resolve_broker_url

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

AXONIC_PEER_DIRECTORY_FILE = os.getenv("AXONIC_PEER_DIRECTORY_FILE", "").strip()
AXONIC_PEER_DIRECTORY_DOCUMENT = os.getenv("AXONIC_PEER_DIRECTORY_DOCUMENT", "").strip()
AXONIC_PEER_DIRECTORY_PUBLIC_KEY = os.getenv("AXONIC_PEER_DIRECTORY_PUBLIC_KEY", "").strip()
AXONIC_PEER_ADVERTISEMENT_AUDIENCE = os.getenv("AXONIC_PEER_ADVERTISEMENT_AUDIENCE", "").strip()
AXONIC_PEER_ADVERTISEMENT_DB = os.getenv("AXONIC_PEER_ADVERTISEMENT_DB", "").strip()
AXONIC_PEER_ADVERTISEMENT_ACCOUNTS = frozenset(os.getenv("AXONIC_PEER_ADVERTISEMENT_ACCOUNTS", "").split())

# Public OAuth client ID (type Web), never the client secret.
GOOGLE_SIGNIN_WEB_CLIENT_ID = os.getenv(
    "GOOGLE_SIGNIN_WEB_CLIENT_ID",
    "515455178402-2p2uhhhdei7dfbgppfuphb6cg6qgadj2.apps.googleusercontent.com",
).strip()

SECRET_KEY = os.getenv("SECRET_KEY")

DEBUG = os.getenv("DEBUG", "True").lower() in ("true", "1", "yes")

ALLOWED_HOSTS = ['*']

# ---- Mobile app version gating (see config.views.app_version_view) ----
# LATEST_VERSION: newest version in the store — clients below it are offered an
#   optional update. MIN_SUPPORTED_VERSION: clients below it are FORCED to update
#   (e.g. after a breaking WS/protocol change). Bump these on release; overridable
#   via env on Railway without a code deploy.
# Google Play is authoritative for available Android updates. Keep the response
# field empty for older clients, which safely fall back to their installed version.
APP_LATEST_VERSION = ""
APP_MIN_SUPPORTED_VERSION = os.getenv("APP_MIN_SUPPORTED_VERSION", "1.0.0")
APP_STORE_URL_ANDROID = os.getenv(
    "APP_STORE_URL_ANDROID",
    "https://play.google.com/store/apps/details?id=com.axonic",
)
APP_STORE_URL_IOS = os.getenv("APP_STORE_URL_IOS", "")

CSRF_TRUSTED_ORIGINS = [
    origin.strip()
    for origin in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",")
    if origin.strip()
]

# Railway runs behind a proxy
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_SSL_REDIRECT = not DEBUG
# Railway probes reach the container over HTTP; public pages still redirect.
SECURE_REDIRECT_EXEMPT = [r"^health/$", r"^ready/$"]
SECURE_HSTS_SECONDS = 3600 if not DEBUG else 0
# Do not impose HTTPS on unrelated subdomains or opt into irreversible preload.
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False


# ---------------------------------------------------------------------------
# Application definition
# ---------------------------------------------------------------------------

INSTALLED_APPS = [
    "daphne",  # ASGI server — must be before django apps
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third party
    "rest_framework",
    "rest_framework_simplejwt",
    "corsheaders",
    "channels",
    # Local apps
    "users",
    "chat",
    "calls",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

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
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"


# ---------------------------------------------------------------------------
# Database — PostgreSQL (falls back to SQLite for quick local dev)
# ---------------------------------------------------------------------------

if os.getenv("DATABASE_URL"):
    # Railway / production: parse DATABASE_URL automatically
    DATABASES = {
        "default": dj_database_url.config(
            default=os.getenv("DATABASE_URL"),
            conn_max_age=600,
            conn_health_checks=True,
        )
    }
elif os.getenv("DB_NAME"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.getenv("DB_NAME", "chatconnect"),
            "USER": os.getenv("DB_USER", "postgres"),
            "PASSWORD": os.getenv("DB_PASSWORD", "postgres"),
            "HOST": os.getenv("DB_HOST", "localhost"),
            "PORT": os.getenv("DB_PORT", "5432"),
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------

AUTH_USER_MODEL = "users.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# ---------------------------------------------------------------------------
# Django REST Framework
# ---------------------------------------------------------------------------

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": (
        "users.auth.AxonicJWTAuthentication",
    ),
    "DEFAULT_PERMISSION_CLASSES": (
        "rest_framework.permissions.IsAuthenticated",
    ),
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 50,
    # Named throttles consumed by individual views (e.g. UserSearchView).
    # Defaults are intentionally conservative; tune per-environment via env
    # if abuse is observed.
    "DEFAULT_THROTTLE_CLASSES": (),
    "DEFAULT_THROTTLE_RATES": {
        "user_search": "30/min",
        "easy_auth": "20/hour",
        "easy_auth_verify": "60/hour",
        "register_request": "5/hour",
        "register_resend": "5/hour",
        "register_verify": "10/hour",
        "password_reset_request": "5/hour",
        "password_reset_resend": "5/hour",
        "password_reset_verify": "10/hour",
        "password_reset_confirm": "10/hour",
    },
}


# ---------------------------------------------------------------------------
# Simple JWT
# ---------------------------------------------------------------------------

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
}


# ---------------------------------------------------------------------------
# Django Channels — Redis channel layer
# ---------------------------------------------------------------------------

# Prefer Railway's private Redis URL when available (no proxy, lower latency,
# fewer dropped connections). Falls back to the public REDIS_URL otherwise.
_REDIS_URL = (
    os.getenv("REDIS_PRIVATE_URL")
    or os.getenv("REDISCLOUD_URL")
    or os.getenv("REDIS_URL")
)

if _REDIS_URL:
    # Use the PubSub backend instead of the default RedisChannelLayer:
    #   - No BRPOP polling loop, so transient TCP read timeouts don't kill the
    #     consumer with "Exception inside application: Timeout reading from ...".
    #   - No DB-1 state to expire / leak.
    #   - Recommended by django-channels for new deployments.
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels_redis.pubsub.RedisPubSubChannelLayer",
            "CONFIG": {
                "hosts": [{
                    "address": _REDIS_URL,
                    # Keep the TCP socket alive across long idle periods so the
                    # Railway proxy doesn't silently reap it.
                    "socket_keepalive": True,
                    "socket_keepalive_options": {},
                    "retry_on_timeout": True,
                    "health_check_interval": 30,
                }],
            },
        },
    }
else:
    # In-memory channel layer for local dev without Redis
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels.layers.InMemoryChannelLayer",
        },
    }


# ---------------------------------------------------------------------------
# CORS — allow React / React Native dev servers
# ---------------------------------------------------------------------------

CORS_ALLOW_ALL_ORIGINS = DEBUG  # restrict in production
CORS_ALLOW_CREDENTIALS = True

if not DEBUG:
    CORS_ALLOWED_ORIGINS = [
        origin.strip()
        for origin in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",")
        if origin.strip()
    ]


# ---------------------------------------------------------------------------
# Celery
# ---------------------------------------------------------------------------

CELERY_BROKER_URL = resolve_broker_url(
    os.getenv("CELERY_BROKER_URL"), _REDIS_URL, production=not DEBUG,
)
# Celery gives its environment variable precedence over Django's setting.
# Normalize that value too, otherwise an old localhost override still wins.
if not DEBUG:
    os.environ["CELERY_BROKER_URL"] = CELERY_BROKER_URL
CELERY_RESULT_BACKEND = CELERY_BROKER_URL
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = "UTC"
CELERY_IMPORTS = ("chat.backup_tasks",)
DATABASE_BACKUPS_ENABLED = os.getenv("DATABASE_BACKUPS_ENABLED", "false").lower() == "true"
MESSAGE_ACK_TIMEOUT_SECONDS = int(os.getenv("MESSAGE_ACK_TIMEOUT_SECONDS", "8"))
PRESENCE_STALE_SECONDS = int(os.getenv("PRESENCE_STALE_SECONDS", "70"))
MESSAGE_DELIVERY_SWEEP_INTERVAL_SECONDS = int(
    os.getenv("MESSAGE_DELIVERY_SWEEP_INTERVAL_SECONDS", "15")
)
MESSAGE_DELIVERY_PUSH_RETRY_SECONDS = int(
    os.getenv("MESSAGE_DELIVERY_PUSH_RETRY_SECONDS", "300")
)
MESSAGE_DELIVERY_PUSH_MAX_ATTEMPTS = int(
    os.getenv("MESSAGE_DELIVERY_PUSH_MAX_ATTEMPTS", "3")
)
MESSAGE_DELIVERY_RETENTION_DAYS = int(
    os.getenv("MESSAGE_DELIVERY_RETENTION_DAYS", "30")
)
MESSAGE_RECEIPT_CONFIRMED_RETENTION_DAYS = max(1, int(os.getenv("MESSAGE_RECEIPT_CONFIRMED_RETENTION_DAYS", "7")))
MESSAGE_DELIVERY_CLEANUP_INTERVAL_SECONDS = int(
    os.getenv("MESSAGE_DELIVERY_CLEANUP_INTERVAL_SECONDS", "21600")
)
CALL_INVITE_ACK_TIMEOUT_SECONDS = int(os.getenv("CALL_INVITE_ACK_TIMEOUT_SECONDS", "12"))
CALL_INVITE_RETRY_INTERVAL_SECONDS = int(os.getenv("CALL_INVITE_RETRY_INTERVAL_SECONDS", "20"))

# ---------------------------------------------------------------------------
# Media blob storage (out-of-band image / voice / video)
# ---------------------------------------------------------------------------
# Production media can be stored in an S3-compatible DigitalOcean Space. The
# database backend remains available for local development and legacy rows.
MEDIA_MAX_UPLOAD_BYTES = int(os.getenv("MEDIA_MAX_UPLOAD_BYTES", str(250 * 1024 * 1024)))
MEDIA_DELETE_GRACE_HOURS = int(os.getenv("MEDIA_DELETE_GRACE_HOURS", "48"))
MEDIA_HARD_TTL_DAYS = int(os.getenv("MEDIA_HARD_TTL_DAYS", "30"))
MEDIA_CLEANUP_INTERVAL_SECONDS = int(os.getenv("MEDIA_CLEANUP_INTERVAL_SECONDS", "3600"))
MEDIA_STORAGE_BACKEND = os.getenv("MEDIA_STORAGE_BACKEND", "database").strip().lower()
PROFILE_MEDIA_STORAGE_BACKEND = os.getenv("PROFILE_MEDIA_STORAGE_BACKEND", MEDIA_STORAGE_BACKEND).strip().lower()
SPACES_BUCKET = os.getenv("SPACES_BUCKET", "").strip()
SPACES_REGION = os.getenv("SPACES_REGION", "nyc3").strip()
SPACES_ENDPOINT = os.getenv(
    "SPACES_ENDPOINT", f"https://{SPACES_REGION}.digitaloceanspaces.com"
).strip()
SPACES_ACCESS_KEY = os.getenv("SPACES_ACCESS_KEY", "").strip()
SPACES_SECRET_KEY = os.getenv("SPACES_SECRET_KEY", "").strip()
MEDIA_PRESIGNED_UPLOAD_SECONDS = int(os.getenv("MEDIA_PRESIGNED_UPLOAD_SECONDS", "900"))
MEDIA_PRESIGNED_DOWNLOAD_SECONDS = int(os.getenv("MEDIA_PRESIGNED_DOWNLOAD_SECONDS", "300"))
MEDIA_MULTIPART_THRESHOLD_BYTES = int(os.getenv("MEDIA_MULTIPART_THRESHOLD_BYTES", str(16 * 1024 * 1024)))
MEDIA_MULTIPART_PART_BYTES = max(5 * 1024 * 1024, int(os.getenv("MEDIA_MULTIPART_PART_BYTES", str(8 * 1024 * 1024))))
CELERY_BEAT_SCHEDULE = {
    "sweep-stale-message-deliveries": {
        "task": "chat.tasks.sweep_stale_message_deliveries",
        "schedule": MESSAGE_DELIVERY_SWEEP_INTERVAL_SECONDS,
    },
    "sweep-stale-call-invites": {
        "task": "calls.tasks.sweep_stale_call_invites",
        "schedule": CALL_INVITE_RETRY_INTERVAL_SECONDS,
    },
    "cleanup-expired-media": {
        "task": "chat.tasks.cleanup_expired_media",
        "schedule": MEDIA_CLEANUP_INTERVAL_SECONDS,
    },
    "cleanup-signin-challenges": {
        "task": "users.tasks.cleanup_signin_challenges",
        "schedule": 86400,
    },
    "cleanup-message-delivery-metadata": {
        "task": "chat.tasks.cleanup_message_delivery_metadata",
        "schedule": MESSAGE_DELIVERY_CLEANUP_INTERVAL_SECONDS,
    },
}
if DATABASE_BACKUPS_ENABLED:
    from celery.schedules import crontab
    CELERY_BEAT_SCHEDULE["daily-database-backup"] = {
        "task": "chat.backup_tasks.backup_database",
        "schedule": crontab(hour=8, minute=0),
        "options": {"expires": 3600},
    }

# Reliability monitor thresholds (ops-tunable via environment)
MONITOR_MSG_ACK_RATE_HEALTHY = float(os.getenv("MONITOR_MSG_ACK_RATE_HEALTHY", "0.99"))
MONITOR_MSG_ACK_RATE_DEGRADED = float(os.getenv("MONITOR_MSG_ACK_RATE_DEGRADED", "0.95"))
MONITOR_CALL_ACK_RATE_HEALTHY = float(os.getenv("MONITOR_CALL_ACK_RATE_HEALTHY", "0.98"))
MONITOR_CALL_ACK_RATE_DEGRADED = float(os.getenv("MONITOR_CALL_ACK_RATE_DEGRADED", "0.90"))
MONITOR_MSG_PENDING_OVERDUE_WARN = int(os.getenv("MONITOR_MSG_PENDING_OVERDUE_WARN", "1"))
MONITOR_MSG_PENDING_OVERDUE_CRIT = int(os.getenv("MONITOR_MSG_PENDING_OVERDUE_CRIT", "10"))
MONITOR_CALL_PENDING_OVERDUE_WARN = int(os.getenv("MONITOR_CALL_PENDING_OVERDUE_WARN", "1"))
MONITOR_CALL_PENDING_OVERDUE_CRIT = int(os.getenv("MONITOR_CALL_PENDING_OVERDUE_CRIT", "5"))
MONITOR_MSG_PUSH_FALLBACK_WARN = int(os.getenv("MONITOR_MSG_PUSH_FALLBACK_WARN", "1"))
MONITOR_MSG_PUSH_FALLBACK_CRIT = int(os.getenv("MONITOR_MSG_PUSH_FALLBACK_CRIT", "20"))
MONITOR_MSG_ACK_AVG_MS_HEALTHY = int(os.getenv("MONITOR_MSG_ACK_AVG_MS_HEALTHY", "1200"))
MONITOR_MSG_ACK_AVG_MS_DEGRADED = int(os.getenv("MONITOR_MSG_ACK_AVG_MS_DEGRADED", "3500"))


# ---------------------------------------------------------------------------
# Email (SMTP) — used by the email-verification registration flow
# ---------------------------------------------------------------------------
# In production set EMAIL_HOST / EMAIL_HOST_USER / EMAIL_HOST_PASSWORD via env.
# In dev (DEBUG=True) without EMAIL_HOST_USER configured we fall back to
# the console backend so verification codes are printed to the Django log.
#
# GoDaddy / Microsoft 365 SMTP defaults:
#   M365 (recommended — GoDaddy now provisions mailboxes on M365):
#     EMAIL_HOST=smtp.office365.com  EMAIL_PORT=587
#     EMAIL_USE_SSL=False            EMAIL_USE_TLS=True
#   Legacy GoDaddy Workspace Email:
#     EMAIL_HOST=smtpout.secureserver.net  EMAIL_PORT=465
#     EMAIL_USE_SSL=True                   EMAIL_USE_TLS=False
# ---------------------------------------------------------------------------

EMAIL_HOST = os.getenv("EMAIL_HOST", "smtp.office365.com")
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_SSL = os.getenv("EMAIL_USE_SSL", "False").lower() in ("true", "1", "yes")
EMAIL_USE_TLS = os.getenv("EMAIL_USE_TLS", "True").lower() in ("true", "1", "yes")
EMAIL_TIMEOUT = int(os.getenv("EMAIL_TIMEOUT", "15"))
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", EMAIL_HOST_USER or "noreply@axonic.app")
SERVER_EMAIL = DEFAULT_FROM_EMAIL

# Destination used by offline-message email nudges. Set this to your public
# landing/download page in production. It deliberately contains no room or
# message data, so it is safe to include in a notification email.
AXONIC_APP_DOWNLOAD_URL = os.getenv("AXONIC_APP_DOWNLOAD_URL", "https://chat.qbared.com")
OFFLINE_EMAIL_COOLDOWN_HOURS = int(os.getenv("OFFLINE_EMAIL_COOLDOWN_HOURS", "24"))

# SendGrid Web API \u2014 used on hosts that block outbound SMTP (e.g. Railway).
# When SENDGRID_API_KEY is set, _send_verification_email uses the HTTPS API
# instead of SMTP. Local dev without an API key still uses SMTP/console.
SENDGRID_API_KEY = os.getenv("SENDGRID_API_KEY", "")

# Resend Web API \u2014 same use case as SendGrid; takes precedence when set.
# Sign up at https://resend.com, verify your domain or use the shared
# onboarding@resend.dev sender.
RESEND_API_KEY = os.getenv("RESEND_API_KEY", "")

if EMAIL_HOST_USER and EMAIL_HOST_PASSWORD:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
else:
    # No credentials configured — print emails to the log instead of failing.
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"


# ---------------------------------------------------------------------------
# LiveKit
# ---------------------------------------------------------------------------

LIVEKIT_API_KEY = os.getenv("LIVEKIT_API_KEY", "")
LIVEKIT_API_SECRET = os.getenv("LIVEKIT_API_SECRET", "")
LIVEKIT_URL = os.getenv("LIVEKIT_URL", "ws://localhost:7880")


# ---------------------------------------------------------------------------
# TURN / STUN — ICE server configuration for WebRTC P2P calls
#
# Set TURN_URLS to a comma-separated list of TURN URLs, e.g.:
#   TURN_URLS=turn:your-server.com:3478,turns:your-server.com:5349
#
# Credentials — two modes:
#   1. Static (simple):  set TURN_USERNAME + TURN_CREDENTIAL
#   2. HMAC time-limited (recommended for Coturn):  set TURN_SECRET only
#      Coturn must have `use-auth-secret` and `static-auth-secret=<TURN_SECRET>`
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Firebase Cloud Messaging (FCM v1) - data messages for WhatsApp-style
# background delivery. FCM_SERVICE_ACCOUNT_JSON accepts EITHER a filesystem
# path to the service-account JSON (local dev) OR the raw JSON contents
# (Railway / production, where there's no reliable filesystem to drop a file).
# ---------------------------------------------------------------------------

NEURON_CALL_PUSH_URL = os.getenv("NEURON_CALL_PUSH_URL", "").strip()
NEURON_MESSAGE_PUSH_URL = os.getenv("NEURON_MESSAGE_PUSH_URL", "").strip()
NEURON_PUSH_BRIDGE_SECRET = os.getenv("NEURON_PUSH_BRIDGE_SECRET", "").strip()
NEURON_PUSH_CA_BUNDLE = os.getenv("NEURON_PUSH_CA_BUNDLE", "").strip()
NEURON_REGISTERED_PUSH_ENABLED = os.getenv("NEURON_REGISTERED_PUSH_ENABLED", "false").lower() == "true"

FCM_SERVICE_ACCOUNT_INFO = None
_fcm_raw = os.getenv("FCM_SERVICE_ACCOUNT_JSON", "").strip()
if _fcm_raw:
    try:
        if _fcm_raw.startswith("{"):
            FCM_SERVICE_ACCOUNT_INFO = json.loads(_fcm_raw)
        elif os.path.exists(_fcm_raw):
            with open(_fcm_raw, "r", encoding="utf-8") as _fcm_file:
                FCM_SERVICE_ACCOUNT_INFO = json.load(_fcm_file)
    except Exception:  # never let a bad credential break boot
        FCM_SERVICE_ACCOUNT_INFO = None


TURN_URLS = [u.strip() for u in os.getenv("TURN_URLS", "").split(",") if u.strip()]
TURN_SECRET = os.getenv("TURN_SECRET", "")        # HMAC secret (Coturn REST API)
TURN_USERNAME = os.getenv("TURN_USERNAME", "")    # static username (alternative)
TURN_CREDENTIAL = os.getenv("TURN_CREDENTIAL", "") # static credential (alternative)
TURN_TTL = int(os.getenv("TURN_TTL", "86400"))    # credential lifetime in seconds


# ---------------------------------------------------------------------------
# Internationalization / Static / Media
# ---------------------------------------------------------------------------

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# ---------------------------------------------------------------------------
# Default primary key field type
# ---------------------------------------------------------------------------

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
