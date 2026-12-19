"""Tests for production database, proxy, HTTPS, and WhiteNoise settings."""

from pathlib import Path

import pytest
from django.test import override_settings

from config import settings as prod_settings


def test_build_database_config_supavisor_transaction_pooler():
    config = prod_settings.build_database_config(
        "postgresql://postgres.ref:secret@aws-0-us-east-1.pooler.supabase.com:6543/postgres",
        Path("db.sqlite3"),
    )

    assert "postgresql" in config["ENGINE"]
    assert config["PORT"] == 6543
    assert config["CONN_MAX_AGE"] == 0
    assert config["DISABLE_SERVER_SIDE_CURSORS"] is True
    assert config["CONN_HEALTH_CHECKS"] is False


def test_build_database_config_direct_or_session_pooler():
    config = prod_settings.build_database_config(
        "postgresql://postgres:secret@db.example.supabase.co:5432/postgres",
        Path("db.sqlite3"),
    )

    assert "postgresql" in config["ENGINE"]
    assert config["PORT"] == 5432
    assert config["CONN_MAX_AGE"] == 60
    assert config["CONN_HEALTH_CHECKS"] is True
    assert config["DISABLE_SERVER_SIDE_CURSORS"] is False


def test_build_database_config_postgres_without_explicit_port():
    config = prod_settings.build_database_config(
        "postgresql://coffee:coffee@localhost/coffee_club",
        Path("db.sqlite3"),
    )

    assert "postgresql" in config["ENGINE"]
    assert config["CONN_MAX_AGE"] == 60
    assert config["CONN_HEALTH_CHECKS"] is True
    assert config["DISABLE_SERVER_SIDE_CURSORS"] is False


def test_build_database_config_sqlite_fallback_when_empty():
    fallback = Path("/tmp/fallback.sqlite3")
    config = prod_settings.build_database_config("   ", fallback)

    assert config == {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": fallback,
    }


def test_production_proxy_and_whitenoise_settings():
    assert prod_settings.SECURE_PROXY_SSL_HEADER == ("HTTP_X_FORWARDED_PROTO", "https")
    assert prod_settings.SECURE_CONTENT_TYPE_NOSNIFF is True
    assert prod_settings.SECURE_REDIRECT_EXEMPT == [r"^health(?:/ready)?$"]
    assert prod_settings.STORAGES["staticfiles"]["BACKEND"] == (
        "whitenoise.storage.CompressedManifestStaticFilesStorage"
    )

    security_idx = prod_settings.MIDDLEWARE.index("django.middleware.security.SecurityMiddleware")
    whitenoise_idx = prod_settings.MIDDLEWARE.index("whitenoise.middleware.WhiteNoiseMiddleware")
    assert whitenoise_idx == security_idx + 1


@pytest.mark.django_db
@override_settings(SECURE_SSL_REDIRECT=True)
def test_health_probes_exempt_from_ssl_redirect_while_api_redirects(client):
    liveness = client.get("/health")
    readiness = client.get("/health/ready")
    api_http = client.get("/api/v1/meta")
    api_https = client.get("/api/v1/meta", HTTP_X_FORWARDED_PROTO="https")

    assert liveness.status_code == 200
    assert liveness.json() == {"status": "ok"}

    assert readiness.status_code == 200
    assert readiness.json() == {"status": "ok", "database": "ok"}

    assert api_http.status_code == 301
    assert api_http.headers["Location"].startswith("https://")

    assert api_https.status_code == 200
    assert api_https.json()["language"] == "es"
