"""Tests for Supabase Storage upload signing service and /api/v1/uploads/signed-url."""

from typing import Any
from unittest.mock import MagicMock, patch
from uuid import UUID

import httpx
import pytest
from firebase_admin import auth as firebase_auth
from storage3.exceptions import StorageApiError, StorageException

from coffee.services.storage import (
    StorageConfigurationError,
    create_signed_upload_url,
    get_supabase_client,
    reset_supabase_client,
)


class MockBucketClient:
    """In-memory mock for Supabase Storage bucket actions."""

    def __init__(self, bucket: str, controller: "MockSupabaseClient") -> None:
        self.bucket = bucket
        self._controller = controller

    def create_signed_upload_url(self, object_path: str) -> Any:
        self._controller.calls.append((self.bucket, object_path))
        if self._controller.error is not None:
            raise self._controller.error
        if self._controller.custom_response is not None:
            return self._controller.custom_response
        token = f"signed-token-{len(self._controller.calls)}"
        signed_url = (
            f"https://test-project.supabase.co/storage/v1/upload/sign/"
            f"{self.bucket}/{object_path}?token={token}"
        )
        if self._controller.use_camel_case_only:
            return {
                "signedUrl": signed_url,
                "token": token,
                "path": object_path,
            }
        return {
            "signed_url": signed_url,
            "signedUrl": signed_url,
            "token": token,
            "path": object_path,
        }


class MockStorageClient:
    """Mock for client.storage."""

    def __init__(self, controller: "MockSupabaseClient") -> None:
        self._controller = controller

    def from_(self, bucket: str) -> MockBucketClient:
        return MockBucketClient(bucket, self._controller)


class MockSupabaseClient:
    """Configurable test double for supabase.Client."""

    def __init__(self) -> None:
        self.storage = MockStorageClient(self)
        self.calls: list[tuple[str, str]] = []
        self.error: Exception | None = None
        self.custom_response: Any = None
        self.use_camel_case_only: bool = False


@pytest.fixture(autouse=True)
def _reset_cached_supabase_client():
    """Ensure cached Supabase client state never leaks between tests."""
    reset_supabase_client()
    yield
    reset_supabase_client()


@pytest.fixture
def mock_supabase(monkeypatch: pytest.MonkeyPatch) -> MockSupabaseClient:
    """Patch get_supabase_client to return an in-memory MockSupabaseClient."""
    client = MockSupabaseClient()
    monkeypatch.setattr("coffee.services.storage.get_supabase_client", lambda: client)
    return client


@pytest.mark.django_db
def test_signed_upload_requires_authentication(client):
    response = client.post(
        "/api/v1/uploads/signed-url",
        data={
            "bucket": "coffee-bags",
            "filename": "ethiopia.jpg",
            "content_type": "image/jpeg",
        },
        content_type="application/json",
    )
    assert response.status_code == 401


@pytest.mark.django_db
def test_signed_upload_rejects_invalid_firebase_token(client, mock_firebase_auth):
    mock_firebase_auth.register_error("expired", firebase_auth.InvalidIdTokenError("bad"))

    response = client.post(
        "/api/v1/uploads/signed-url",
        data={
            "bucket": "coffee-bags",
            "filename": "ethiopia.jpg",
            "content_type": "image/jpeg",
        },
        content_type="application/json",
        HTTP_AUTHORIZATION="Bearer expired",
    )

    assert response.status_code == 401
    assert response.json() == {
        "detail": "Token de Firebase inválido o expirado",
        "code": "invalid_firebase_token",
    }


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("bucket", "content_type", "expected_ext"),
    [
        ("coffee-bags", "image/jpeg", "jpg"),
        ("brew-logs", "image/png", "png"),
        ("brew-logs", "image/webp", "webp"),
        ("coffee-bags", " IMAGE/JPEG ", "jpg"),
    ],
)
def test_signed_upload_returns_expected_payload_and_uuid_path(
    client,
    alice_headers,
    mock_supabase,
    bucket,
    content_type,
    expected_ext,
):
    response = client.post(
        "/api/v1/uploads/signed-url",
        data={
            "bucket": bucket,
            "filename": "bag-photo.jpg",
            "content_type": content_type,
        },
        content_type="application/json",
        **alice_headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert set(payload.keys()) == {"signed_url", "token", "object_path", "path"}

    object_path = payload["object_path"]
    stem, ext = object_path.rsplit(".", 1)
    parsed_uuid = UUID(stem)
    assert parsed_uuid.version == 4
    assert ext == expected_ext

    assert payload["path"] == f"{bucket}/{object_path}"
    assert payload["token"] == "signed-token-1"
    assert payload["signed_url"] == (
        f"https://test-project.supabase.co/storage/v1/upload/sign/"
        f"{bucket}/{object_path}?token=signed-token-1"
    )
    assert mock_supabase.calls == [(bucket, object_path)]


@pytest.mark.django_db
def test_signed_upload_supports_camel_case_signed_url_fallback(
    client, alice_headers, mock_supabase
):
    mock_supabase.use_camel_case_only = True

    response = client.post(
        "/api/v1/uploads/signed-url",
        data={
            "bucket": "coffee-bags",
            "filename": "bag.png",
            "content_type": "image/png",
        },
        content_type="application/json",
        **alice_headers,
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["signed_url"].startswith(
        "https://test-project.supabase.co/storage/v1/upload/sign/coffee-bags/"
    )
    assert payload["token"] == "signed-token-1"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "malicious_filename",
    [
        "../../etc/passwd",
        "nested/dir/evil.php",
        r"C:\Windows\win.ini",
        "photo.png",
        "a..b/c.svg",
    ],
)
def test_signed_upload_ignores_untrusted_client_filename_and_extension(
    client, alice_headers, mock_supabase, malicious_filename
):
    response = client.post(
        "/api/v1/uploads/signed-url",
        data={
            "bucket": "coffee-bags",
            "filename": malicious_filename,
            "content_type": "image/jpeg",
        },
        content_type="application/json",
        **alice_headers,
    )

    assert response.status_code == 200
    payload = response.json()
    object_path = payload["object_path"]
    assert "/" not in object_path
    assert "\\" not in object_path
    assert ".." not in object_path
    assert object_path.endswith(".jpg")
    assert UUID(object_path.removesuffix(".jpg")).version == 4
    assert payload["path"] == f"coffee-bags/{object_path}"


@pytest.mark.django_db
def test_signed_upload_generates_unique_object_paths_for_same_filename(
    client, alice_headers, mock_supabase
):
    first = client.post(
        "/api/v1/uploads/signed-url",
        data={
            "bucket": "brew-logs",
            "filename": "v60.webp",
            "content_type": "image/webp",
        },
        content_type="application/json",
        **alice_headers,
    )
    second = client.post(
        "/api/v1/uploads/signed-url",
        data={
            "bucket": "brew-logs",
            "filename": "v60.webp",
            "content_type": "image/webp",
        },
        content_type="application/json",
        **alice_headers,
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["object_path"] != second.json()["object_path"]
    assert first.json()["path"] != second.json()["path"]


@pytest.mark.django_db
@pytest.mark.parametrize(
    "payload",
    [
        {"bucket": "avatars", "filename": "a.jpg", "content_type": "image/jpeg"},
        {"bucket": "coffee-bags/sub", "filename": "a.jpg", "content_type": "image/jpeg"},
        {"bucket": "COFFEE-BAGS", "filename": "a.jpg", "content_type": "image/jpeg"},
        {"bucket": "", "filename": "a.jpg", "content_type": "image/jpeg"},
        {"bucket": "coffee-bags", "filename": "a.gif", "content_type": "image/gif"},
        {"bucket": "coffee-bags", "filename": "a.svg", "content_type": "image/svg+xml"},
        {"bucket": "coffee-bags", "filename": "a.pdf", "content_type": "application/pdf"},
        {"bucket": "coffee-bags", "filename": "a.txt", "content_type": "text/plain"},
        {"bucket": "coffee-bags", "filename": "a.jpg", "content_type": ""},
        {"bucket": "coffee-bags", "filename": "", "content_type": "image/jpeg"},
        {"bucket": "coffee-bags", "filename": "   ", "content_type": "image/jpeg"},
        {"bucket": "coffee-bags", "filename": "a" * 256, "content_type": "image/jpeg"},
        {"filename": "a.jpg", "content_type": "image/jpeg"},
        {"bucket": "coffee-bags", "content_type": "image/jpeg"},
        {"bucket": "coffee-bags", "filename": "a.jpg"},
    ],
)
def test_signed_upload_rejects_invalid_inputs_with_422(client, alice_headers, payload):
    response = client.post(
        "/api/v1/uploads/signed-url",
        data=payload,
        content_type="application/json",
        **alice_headers,
    )
    assert response.status_code == 422


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("url", "key"),
    [
        ("", "test-service-role-key"),
        ("https://test-project.supabase.co", ""),
        ("   ", "   "),
    ],
)
def test_signed_upload_returns_503_when_supabase_credentials_missing(
    client, alice_headers, settings, url, key
):
    settings.SUPABASE_URL = url
    settings.SUPABASE_SERVICE_ROLE_KEY = key

    with pytest.raises(StorageConfigurationError):
        get_supabase_client()

    response = client.post(
        "/api/v1/uploads/signed-url",
        data={
            "bucket": "coffee-bags",
            "filename": "bag.jpg",
            "content_type": "image/jpeg",
        },
        content_type="application/json",
        **alice_headers,
    )

    assert response.status_code == 503
    assert response.json() == {"detail": "Servicio de carga de medios no disponible"}


@pytest.mark.django_db
@pytest.mark.parametrize(
    "error",
    [
        StorageApiError("Bucket not found", "NotFound", 404),
        StorageException("No token sent by the API"),
        httpx.ConnectError("connection refused"),
    ],
)
def test_signed_upload_returns_503_on_supabase_sdk_or_network_errors(
    client, alice_headers, mock_supabase, error
):
    mock_supabase.error = error

    response = client.post(
        "/api/v1/uploads/signed-url",
        data={
            "bucket": "coffee-bags",
            "filename": "bag.jpg",
            "content_type": "image/jpeg",
        },
        content_type="application/json",
        **alice_headers,
    )

    assert response.status_code == 503
    assert response.json() == {"detail": "Servicio de carga de medios no disponible"}


@pytest.mark.django_db
@pytest.mark.parametrize(
    "malformed_response",
    [
        {},
        {"signed_url": "https://example.com/upload"},
        {"token": "tok"},
        {"signed_url": "", "token": "tok"},
        {"signed_url": "https://example.com/upload", "token": "   "},
        None,
    ],
)
def test_signed_upload_returns_503_on_malformed_sdk_response(
    client, alice_headers, mock_supabase, malformed_response
):
    mock_supabase.custom_response = malformed_response

    # Ensure None is also returned verbatim by overriding create_signed_upload_url directly.
    with patch.object(
        MockBucketClient,
        "create_signed_upload_url",
        return_value=malformed_response,
    ):
        response = client.post(
            "/api/v1/uploads/signed-url",
            data={
                "bucket": "coffee-bags",
                "filename": "bag.jpg",
                "content_type": "image/jpeg",
            },
            content_type="application/json",
            **alice_headers,
        )

        en_response = client.post(
            "/api/v1/uploads/signed-url",
            data={
                "bucket": "coffee-bags",
                "filename": "bag.jpg",
                "content_type": "image/jpeg",
            },
            content_type="application/json",
            HTTP_ACCEPT_LANGUAGE="en",
            **alice_headers,
        )

    assert response.status_code == 503
    assert response.json() == {"detail": "Servicio de carga de medios no disponible"}
    assert en_response.status_code == 503
    assert en_response.json() == {"detail": "Media upload service unavailable"}


def test_storage_service_rejects_invalid_bucket_and_content_type():
    with pytest.raises(ValueError, match="Unsupported bucket"):
        create_signed_upload_url(bucket="avatars", content_type="image/jpeg")

    with pytest.raises(ValueError, match="Unsupported content_type"):
        create_signed_upload_url(bucket="coffee-bags", content_type="image/gif")


def test_get_supabase_client_caches_by_credentials_and_rebuilds_on_change(settings):
    settings.SUPABASE_URL = "https://one.supabase.co"
    settings.SUPABASE_SERVICE_ROLE_KEY = "key-one"

    client_one = MagicMock(name="client_one")
    client_two = MagicMock(name="client_two")

    with patch(
        "coffee.services.storage.create_client", side_effect=[client_one, client_two]
    ) as create_mock:
        assert get_supabase_client() is client_one
        assert get_supabase_client() is client_one
        assert create_mock.call_count == 1
        create_mock.assert_called_with("https://one.supabase.co", "key-one")

        settings.SUPABASE_URL = "https://two.supabase.co"
        settings.SUPABASE_SERVICE_ROLE_KEY = "key-two"
        assert get_supabase_client() is client_two
        assert create_mock.call_count == 2
        create_mock.assert_called_with("https://two.supabase.co", "key-two")


def test_openapi_schema_exposes_signed_upload_endpoint_and_schemas(client):
    schema = client.get("/api/v1/openapi.json").json()

    assert "/api/v1/uploads/signed-url" in schema["paths"]
    upload_op = schema["paths"]["/api/v1/uploads/signed-url"]["post"]
    assert "Uploads" in upload_op["tags"]
    assert "SignedUploadIn" in schema["components"]["schemas"]
    assert "SignedUploadOut" in schema["components"]["schemas"]
