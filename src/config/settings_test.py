"""Test settings isolating pytest runs from local .env production databases."""

import os

from .settings import *  # noqa: F403
from .settings import MIDDLEWARE as BASE_MIDDLEWARE
from .settings import env

SECRET_KEY = "test-only-secret-key"
DEBUG = False
ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]

MIDDLEWARE = [m for m in BASE_MIDDLEWARE if m != "whitenoise.middleware.WhiteNoiseMiddleware"]

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}

SECURE_HTTPS = False
SECURE_SSL_REDIRECT = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SECURE_HSTS_SECONDS = 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False

test_database_url = os.environ.get("TEST_DATABASE_URL", "").strip()
if test_database_url:
    DATABASES = {"default": env.db_url_config(test_database_url)}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": ":memory:",
        }
    }

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

FIREBASE_PROJECT_ID = "test-firebase-project"
GOOGLE_APPLICATION_CREDENTIALS = ""
SUPABASE_URL = "https://test-project.supabase.co"
SUPABASE_SERVICE_ROLE_KEY = "test-service-role-key"
