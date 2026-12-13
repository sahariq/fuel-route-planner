"""Settings. Everything that can differ between machines is read from environment variables."""

import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = os.environ.get("DJANGO_DEBUG", "false").lower() == "true"
# Nothing that outlives a restart is signed with the key, so a random one per start is safe.
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY") or secrets.token_urlsafe(50)
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

INSTALLED_APPS = ["planner"]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.gzip.GZipMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "APP_DIRS": True}]
DATABASES = {}  # The station list is read-only and small, so it lives in memory.
USE_TZ = True

# Turn on when the site is served over HTTPS. Off by default, or http://localhost would not open.
HTTPS = os.environ.get("DJANGO_HTTPS", "false").lower() == "true"
SECURE_SSL_REDIRECT = HTTPS
SECURE_HSTS_SECONDS = 30 * 24 * 60 * 60 if HTTPS else 0
CSRF_COOKIE_SECURE = HTTPS
if HTTPS:  # the usual header from a proxy or load balancer that handles the certificate
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# OpenStreetMap's tile server refuses requests that carry no Referer header.
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

# Routes and geocoding answers are kept in memory, which also keeps us polite to the free APIs.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
CACHE_SECONDS = int(os.environ.get("CACHE_SECONDS", 24 * 60 * 60))

# Data files
PRICES_CSV = BASE_DIR / "data" / "fuel-prices-for-be-assessment.csv"
STATIONS_CSV = BASE_DIR / "data" / "stations.csv"
UNMATCHED_CSV = BASE_DIR / "data" / "stations_unmatched.csv"
PLACES_CSV = BASE_DIR / "data" / "us_places.csv"

# Free services, no key needed
OSRM_URL = os.environ.get("OSRM_URL", "https://router.project-osrm.org")
NOMINATIM_URL = os.environ.get("NOMINATIM_URL", "https://nominatim.openstreetmap.org")
HTTP_USER_AGENT = os.environ.get("HTTP_USER_AGENT", "fuel-route-planner/1.0")
HTTP_TIMEOUT_SECONDS = float(os.environ.get("HTTP_TIMEOUT_SECONDS", 15))

# The vehicle, from the brief
MAX_RANGE_MILES = 500
MILES_PER_GALLON = 10
# One more stop has to save at least this much money to be worth making.
STOP_COST_USD = float(os.environ.get("STOP_COST_USD", 5))
# How far from the route a station may be. See "Assumptions" in the README.
STATION_RADIUS_MILES = float(os.environ.get("STATION_RADIUS_MILES", 10))

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
