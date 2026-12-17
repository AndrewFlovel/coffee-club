"""Tests for unauthenticated health probes and OpenAPI mount."""

from unittest.mock import patch

import pytest
from django.db import InterfaceError, OperationalError


def test_health_liveness_returns_ok_without_database(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "no-store" in response.headers.get("Cache-Control", "")


@pytest.mark.django_db
def test_health_readiness_returns_ok_when_database_reachable(client):
    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


@pytest.mark.parametrize("error_cls", [OperationalError, InterfaceError])
def test_health_readiness_returns_503_on_database_error(client, error_cls):
    with patch("coffee.health.connection.cursor", side_effect=error_cls("db down")):
        response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unavailable"}


def test_health_endpoints_reject_non_get_methods(client):
    assert client.post("/health").status_code == 405
    assert client.post("/health/ready").status_code == 405


def test_openapi_docs_and_schema_are_mounted_at_api_v1(client):
    docs_response = client.get("/api/v1/docs")
    schema_response = client.get("/api/v1/openapi.json")

    assert docs_response.status_code == 200
    assert schema_response.status_code == 200
    payload = schema_response.json()
    assert payload["info"]["title"] == "Specialty Coffee Group Tracker API"
    assert payload["info"]["version"] == "1.0.0"
