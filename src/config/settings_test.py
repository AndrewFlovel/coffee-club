"""Test settings isolating pytest runs from local .env production databases."""

import os

from .settings import *  # noqa: F403
from .settings import env

SECRET_KEY = "test-only-secret-key"
DEBUG = False
ALLOWED_HOSTS = ["testserver", "localhost", "127.0.0.1"]

# Disable HTTPS redirects / secure cookie enforcement for Django's HTTP test client.
SECURE_SSL_REDIRECT = False
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SECURE_HSTS_SECONDS = 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False

# Avoid WhiteNoise manifest/directory warnings when running isolated pytest runs.
STATIC_ROOT = None
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}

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
ENFORCE_EMAIL_VERIFICATION = True
SUPABASE_URL = "https://test-project.supabase.co"
SUPABASE_SERVICE_ROLE_KEY = "test-service-role-key"
GEMINI_API_KEY = ""
ADK_MODEL = "gemini-2.5-flash"
GOOGLE_GENAI_USE_VERTEXAI = False
GOOGLE_CLOUD_PROJECT = "test-gcp-project"
GOOGLE_CLOUD_LOCATION = "us-central1"
