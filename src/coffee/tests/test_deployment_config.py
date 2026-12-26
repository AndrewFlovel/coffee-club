"""Tests for Phase 9 deployment configuration and MVP Acceptance Criteria (1-5)."""

from pathlib import Path
from unittest.mock import MagicMock

import pytest
from django.test import override_settings

import config.settings as prod_settings
from coffee.models import CupTasting, UserProfile


def test_configure_database_falls_back_to_sqlite_when_url_empty(tmp_path: Path):
    db_config = prod_settings.configure_database("   ", tmp_path)

    assert db_config["ENGINE"] == "django.db.backends.sqlite3"
    assert db_config["NAME"] == tmp_path / "db.sqlite3"


def test_configure_database_supavisor_port_6543_settings(tmp_path: Path):
    url = "postgresql://postgres.proj:secret@aws-0-us-east-1.pooler.supabase.com:6543/postgres"
    db_config = prod_settings.configure_database(url, tmp_path)

    assert "postgresql" in db_config["ENGINE"]
    assert db_config["CONN_MAX_AGE"] == 0
    assert db_config["DISABLE_SERVER_SIDE_CURSORS"] is True
    assert db_config["CONN_HEALTH_CHECKS"] is False
    assert db_config["OPTIONS"]["prepare_threshold"] is None


def test_configure_database_direct_or_session_port_5432_settings(tmp_path: Path):
    url = "postgresql://postgres:secret@db.internal:5432/coffee_club"
    db_config = prod_settings.configure_database(url, tmp_path)

    assert "postgresql" in db_config["ENGINE"]
    assert db_config["CONN_MAX_AGE"] == 60
    assert db_config["CONN_HEALTH_CHECKS"] is True
    assert db_config["DISABLE_SERVER_SIDE_CURSORS"] is False


def test_configure_database_postgres_without_explicit_port(tmp_path: Path):
    url = "postgresql://coffee:coffee@localhost/coffee_club"
    db_config = prod_settings.configure_database(url, tmp_path)

    assert "postgresql" in db_config["ENGINE"]
    assert db_config["CONN_MAX_AGE"] == 60
    assert db_config["CONN_HEALTH_CHECKS"] is True
    assert db_config["DISABLE_SERVER_SIDE_CURSORS"] is False


def test_production_settings_proxy_and_whitenoise_storage():
    assert prod_settings.SECURE_PROXY_SSL_HEADER == ("HTTP_X_FORWARDED_PROTO", "https")
    assert prod_settings.SECURE_CONTENT_TYPE_NOSNIFF is True
    assert prod_settings.ENFORCE_EMAIL_VERIFICATION is True
    assert (
        prod_settings.STORAGES["staticfiles"]["BACKEND"]
        == "whitenoise.storage.CompressedManifestStaticFilesStorage"
    )
    assert r"^health(?:/ready)?$" in prod_settings.SECURE_REDIRECT_EXEMPT

    security_idx = prod_settings.MIDDLEWARE.index("django.middleware.security.SecurityMiddleware")
    whitenoise_idx = prod_settings.MIDDLEWARE.index("whitenoise.middleware.WhiteNoiseMiddleware")
    assert whitenoise_idx == security_idx + 1


@override_settings(CORS_ALLOWED_ORIGINS=["http://localhost:5173"])
def test_cors_allows_accept_language_and_authorization_preflight(client):
    assert "accept-language" in prod_settings.CORS_ALLOW_HEADERS
    assert "x-group-id" in prod_settings.CORS_ALLOW_HEADERS

    preflight = client.options(
        "/api/v1/coffees",
        HTTP_ORIGIN="http://localhost:5173",
        HTTP_ACCESS_CONTROL_REQUEST_METHOD="GET",
        HTTP_ACCESS_CONTROL_REQUEST_HEADERS="authorization, accept-language, x-group-id",
    )
    assert preflight.status_code == 200
    assert preflight.headers.get("Access-Control-Allow-Origin") == "http://localhost:5173"
    allowed_headers = {
        header.strip().lower()
        for header in (preflight.headers.get("Access-Control-Allow-Headers") or "").split(",")
        if header.strip()
    }
    assert "authorization" in allowed_headers
    assert "accept-language" in allowed_headers
    assert "x-group-id" in allowed_headers


def test_configure_cors_allowed_origins_appends_dev_origins_in_debug_mode():
    origins = prod_settings.configure_cors_allowed_origins(
        [" http://localhost:3000 ", " ", "https://app.example.com"],
        debug=True,
    )

    assert origins == [
        "http://localhost:3000",
        "https://app.example.com",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:3000",
    ]


def test_configure_cors_allowed_origins_is_strict_when_debug_false():
    origins = prod_settings.configure_cors_allowed_origins(
        [" http://localhost:3000 ", "", "https://app.example.com"],
        debug=False,
    )

    assert origins == ["http://localhost:3000", "https://app.example.com"]


@pytest.mark.django_db
@override_settings(
    SECURE_SSL_REDIRECT=True,
    SECURE_REDIRECT_EXEMPT=[r"^health(?:/ready)?$"],
    SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https"),
)
def test_ssl_redirect_exempts_health_probes_and_honors_forwarded_proto(client):
    liveness = client.get("/health")
    readiness = client.get("/health/ready")
    meta_http = client.get("/api/v1/meta")
    meta_https = client.get("/api/v1/meta", HTTP_X_FORWARDED_PROTO="https")

    assert liveness.status_code == 200
    assert readiness.status_code == 200
    assert meta_http.status_code == 301
    assert meta_http.headers["Location"].startswith("https://")
    assert meta_https.status_code == 200


@pytest.mark.django_db
def test_mvp_acceptance_criteria_end_to_end(
    client,
    alice_headers,
    bob_headers,
    monkeypatch: pytest.MonkeyPatch,
):
    """Exercise MVP Acceptance Criteria 1-5 in a single multi-user API flow."""
    # Criterion 1: Unauthenticated -> 401; first auth call provisions profile, second reuses it.
    unauth = client.get("/api/v1/me")
    assert unauth.status_code == 401

    first_me = client.get("/api/v1/me", **alice_headers)
    second_me = client.get("/api/v1/me", **alice_headers)
    assert first_me.status_code == 200
    assert second_me.status_code == 200
    assert first_me.json()["id"] == second_me.json()["id"]
    assert UserProfile.objects.filter(firebase_uid="uid-alice").count() == 1

    # Provision Bob as a second member in the same default group.
    bob_me = client.get("/api/v1/me", **bob_headers)
    assert bob_me.status_code == 200

    # Criterion 5: Signed upload URL returns {bucket}/{object_path}.
    fake_client = MagicMock()

    def _create_signed(object_path: str) -> dict[str, str]:
        return {
            "signed_url": f"https://test-project.supabase.co/storage/v1/upload/{object_path}",
            "token": "tok-mvp-1",
            "path": object_path,
        }

    fake_client.storage.from_.return_value.create_signed_upload_url.side_effect = _create_signed
    monkeypatch.setattr("coffee.services.storage.get_supabase_client", lambda: fake_client)

    upload_resp = client.post(
        "/api/v1/uploads/signed-url",
        data={
            "bucket": "coffee-bags",
            "filename": "../unsafe/bag.jpg",
            "content_type": "image/jpeg",
        },
        content_type="application/json",
        **alice_headers,
    )
    assert upload_resp.status_code == 200
    upload_data = upload_resp.json()
    assert upload_data["path"] == f"coffee-bags/{upload_data['object_path']}"
    assert upload_data["object_path"].endswith(".jpg")
    assert ".." not in upload_data["object_path"]

    # Create a Coffee of the Week using the uploaded bag path.
    coffee_resp = client.post(
        "/api/v1/coffees",
        data={
            "origin": "Huila, Colombia",
            "roaster": "Finca El Paraíso",
            "varietal_or_process": "Pink Bourbon / Washed",
            "roast_date": "2026-12-10",
            "bag_image_path": upload_data["path"],
            "is_active": True,
        },
        content_type="application/json",
        **alice_headers,
    )
    assert coffee_resp.status_code == 201
    coffee_id = coffee_resp.json()["id"]
    assert coffee_resp.json()["bag_image_path"] == upload_data["path"]

    # Criterion 2: Invalid grind_size -> 422; ratio auto-calculated on create and PATCH.
    bad_brew = client.post(
        "/api/v1/brews",
        data={
            "coffee_id": coffee_id,
            "brew_date": "2026-12-16",
            "method_name": "Hario V60",
            "grind_size": "ultra_quantum",
            "dose_grams": 15.0,
            "yield_grams": 240.0,
        },
        content_type="application/json",
        **alice_headers,
    )
    assert bad_brew.status_code == 422

    brew_resp = client.post(
        "/api/v1/brews",
        data={
            "coffee_id": coffee_id,
            "brew_date": "2026-12-16",
            "method_name": "Hario V60",
            "grind_size": "medium_fine",
            "dose_grams": 15.0,
            "yield_grams": 240.0,
        },
        content_type="application/json",
        **alice_headers,
    )
    assert brew_resp.status_code == 201
    brew_id = brew_resp.json()["id"]
    assert brew_resp.json()["dose_yield_ratio"] == "1:16"

    patch_brew = client.patch(
        f"/api/v1/brews/{brew_id}",
        data={"yield_grams": 232.5},
        content_type="application/json",
        **alice_headers,
    )
    assert patch_brew.status_code == 200
    assert patch_brew.json()["dose_yield_ratio"] == "1:15.5"

    # Criterion 3: Idempotent PUT tasting upsert + invalid rating bounds -> 422.
    bad_rating_low = client.put(
        f"/api/v1/brews/{brew_id}/tastings/me",
        data={"cup_count": 1, "rating": 0, "flavor_notes": [], "comments": ""},
        content_type="application/json",
        **bob_headers,
    )
    bad_rating_high = client.put(
        f"/api/v1/brews/{brew_id}/tastings/me",
        data={"cup_count": 1, "rating": 6, "flavor_notes": [], "comments": ""},
        content_type="application/json",
        **bob_headers,
    )
    assert bad_rating_low.status_code == 422
    assert bad_rating_high.status_code == 422

    tasting_1 = client.put(
        f"/api/v1/brews/{brew_id}/tastings/me",
        data={"cup_count": 1, "rating": 4, "flavor_notes": ["citrus"], "comments": "First"},
        content_type="application/json",
        **bob_headers,
    )
    tasting_2 = client.put(
        f"/api/v1/brews/{brew_id}/tastings/me",
        data={
            "cup_count": 3,
            "rating": 5,
            "flavor_notes": ["jasmine", "peach"],
            "comments": "Updated",
        },
        content_type="application/json",
        **bob_headers,
    )
    assert tasting_1.status_code == 200
    assert tasting_2.status_code == 200
    assert tasting_1.json()["id"] == tasting_2.json()["id"]
    assert CupTasting.objects.filter(brew_round_id=brew_id).count() == 1

    # Criterion 4: Non-owner PATCH/DELETE -> 403; owner DELETE coffee with brews -> 409.
    assert (
        client.patch(
            f"/api/v1/coffees/{coffee_id}",
            data={"origin": "Unauthorized"},
            content_type="application/json",
            **bob_headers,
        ).status_code
        == 403
    )
    assert client.delete(f"/api/v1/coffees/{coffee_id}", **bob_headers).status_code == 403
    assert (
        client.patch(
            f"/api/v1/brews/{brew_id}",
            data={"method_name": "Unauthorized"},
            content_type="application/json",
            **bob_headers,
        ).status_code
        == 403
    )
    assert client.delete(f"/api/v1/brews/{brew_id}", **bob_headers).status_code == 403
    assert client.delete(f"/api/v1/coffees/{coffee_id}", **alice_headers).status_code == 409

    # Group summary reflects the final aggregated state.
    summary = client.get("/api/v1/summary", **alice_headers)
    assert summary.status_code == 200
    summary_data = summary.json()
    assert summary_data["cups_per_user"][0]["total_cups"] == 3
    assert summary_data["favorite_methods"][0]["method_name"] == "Hario V60"
    assert summary_data["top_rated_coffees"][0]["average_rating"] == 5.0
