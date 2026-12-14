"""Django settings for the Weather-Aware Truck Routing API.

All deployment-specific values come from environment variables. A local
``.env`` file is loaded for development convenience only; production hosts
should inject real environment variables.
"""

from __future__ import annotations

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    raw = os.environ.get(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    return int(raw) if raw else default


DEBUG = env_bool("DJANGO_DEBUG", default=False)

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("DJANGO_SECRET_KEY must be set when DJANGO_DEBUG is False.")
    # Development-only key; never used when DEBUG is off.
    SECRET_KEY = "dev-only-insecure-key-do-not-use-in-production"

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1" if DEBUG else "")
# Render injects the service's public hostname; accept it without extra configuration.
RENDER_EXTERNAL_HOSTNAME = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "").strip()
if RENDER_EXTERNAL_HOSTNAME and RENDER_EXTERNAL_HOSTNAME not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(RENDER_EXTERNAL_HOSTNAME)

INSTALLED_APPS = [
    "corsheaders",
    "rest_framework",
    "routing",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

# The service is stateless: no models, sessions, or admin, so no database.
DATABASES: dict = {}

TEMPLATES: list = []

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = False
USE_TZ = True

# --- Request limits -------------------------------------------------------
# The analysis payload is a handful of short fields; reject anything large.
DATA_UPLOAD_MAX_MEMORY_SIZE = 16 * 1024
DATA_UPLOAD_MAX_NUMBER_FIELDS = 50

# --- CORS ------------------------------------------------------------------
CORS_ALLOWED_ORIGINS = env_list(
    "CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173" if DEBUG else ""
)
CORS_ALLOW_METHODS = ["GET", "POST", "OPTIONS"]
CORS_ALLOW_CREDENTIALS = False

# --- Security (effective when DEBUG is off and served over HTTPS) ----------
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", default=True)
    # Health checks from the hosting platform arrive over plain HTTP internally.
    SECURE_REDIRECT_EXEMPT = [r"^api/v1/health/$"]
    SECURE_HSTS_SECONDS = env_int("DJANGO_HSTS_SECONDS", 3600)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

SILENCED_SYSTEM_CHECKS = [
    # No cookies, sessions or authentication exist: requests carry no ambient
    # credentials, so CSRF protection has nothing to protect.
    "security.W003",
    # HSTS subdomain/preload policies belong to the owner of the apex domain,
    # not to an app deployed on a platform subdomain such as *.onrender.com.
    "security.W005",
    "security.W021",
]

# --- Cache -------------------------------------------------------------------
REDIS_URL = os.environ.get("REDIS_URL", "").strip()
if REDIS_URL:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
            "TIMEOUT": 900,
        }
    }
else:
    # Per-process in-memory cache: fine for development and single-instance hosting.
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "truck-routing",
            "TIMEOUT": 900,
            "OPTIONS": {"MAX_ENTRIES": 5000},
        }
    }

# --- Django REST Framework ---------------------------------------------------
REST_FRAMEWORK = {
    # Public, anonymous API: no sessions, users, or auth backends are involved.
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_THROTTLE_CLASSES": [],
    "DEFAULT_THROTTLE_RATES": {
        "route_analysis": os.environ.get("ANALYSIS_THROTTLE_RATE", "12/min"),
    },
    "EXCEPTION_HANDLER": "routing.exceptions.api_exception_handler",
    "NUM_PROXIES": env_int("DJANGO_NUM_PROXIES", 1 if not DEBUG else 0),
}

# --- External providers ------------------------------------------------------
ROUTING_PROVIDER = os.environ.get("ROUTING_PROVIDER", "valhalla").strip().lower()
WEATHER_PROVIDER = os.environ.get("WEATHER_PROVIDER", "open_meteo").strip().lower()
GEOCODING_PROVIDER = os.environ.get("GEOCODING_PROVIDER", "nominatim").strip().lower()

VALHALLA_BASE_URL = os.environ.get("VALHALLA_BASE_URL", "https://valhalla1.openstreetmap.de")
OSRM_BASE_URL = os.environ.get("OSRM_BASE_URL", "https://router.project-osrm.org")
NOMINATIM_BASE_URL = os.environ.get("NOMINATIM_BASE_URL", "https://nominatim.openstreetmap.org")
OPEN_METEO_BASE_URL = os.environ.get("OPEN_METEO_BASE_URL", "https://api.open-meteo.com")
# Optional key for Open-Meteo's commercial endpoint (customer-api.open-meteo.com).
OPEN_METEO_API_KEY = os.environ.get("OPEN_METEO_API_KEY", "").strip()

# Public OSM services require an identifying User-Agent (Nominatim usage policy).
PROVIDER_USER_AGENT = os.environ.get(
    "PROVIDER_USER_AGENT",
    "weather-aware-truck-routing/1.0 (+https://github.com/ari2612sarkar/test_full)",
)

WEATHER_CACHE_TTL_SECONDS = env_int("WEATHER_CACHE_TTL_SECONDS", 900)
GEOCODE_CACHE_TTL_SECONDS = env_int("GEOCODE_CACHE_TTL_SECONDS", 86400)
ROUTE_CACHE_TTL_SECONDS = env_int("ROUTE_CACHE_TTL_SECONDS", 900)

# --- Logging -----------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": os.environ.get("LOG_LEVEL", "INFO")},
    "loggers": {"httpx": {"level": "WARNING"}, "httpcore": {"level": "WARNING"}},
}
