"""Supabase Storage service for generating direct signed upload URLs."""

import threading
import uuid
from dataclasses import dataclass
from typing import Literal

import httpx
from django.conf import settings
from storage3.exceptions import StorageException
from supabase import Client, create_client

UploadBucket = Literal["coffee-bags", "brew-logs"]
ALLOWED_BUCKETS: frozenset[str] = frozenset({"coffee-bags", "brew-logs"})

UploadContentType = Literal["image/jpeg", "image/png", "image/webp"]
CONTENT_TYPE_EXTENSIONS: dict[str, str] = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}


class StorageServiceError(Exception):
    """Base error raised when Supabase Storage operations fail."""


class StorageConfigurationError(StorageServiceError):
    """Raised when required Supabase Storage credentials are missing."""


@dataclass(frozen=True, slots=True)
class SignedUploadResult:
    """Result payload for a generated Supabase signed upload URL."""

    signed_url: str
    token: str
    object_path: str
    path: str


_supabase_client_lock = threading.Lock()
_supabase_client: Client | None = None
_supabase_client_credentials: tuple[str, str] | None = None


def reset_supabase_client() -> None:
    """Clear the cached Supabase client instance (intended for tests)."""
    global _supabase_client, _supabase_client_credentials
    with _supabase_client_lock:
        _supabase_client = None
        _supabase_client_credentials = None


def get_supabase_client() -> Client:
    """Return a cached Supabase client keyed by configured URL and service role key."""
    global _supabase_client, _supabase_client_credentials

    supabase_url = (getattr(settings, "SUPABASE_URL", "") or "").strip()
    service_role_key = (getattr(settings, "SUPABASE_SERVICE_ROLE_KEY", "") or "").strip()
    if not supabase_url or not service_role_key:
        raise StorageConfigurationError("Supabase storage credentials are not configured")

    credentials = (supabase_url, service_role_key)
    with _supabase_client_lock:
        if _supabase_client is not None and _supabase_client_credentials == credentials:
            return _supabase_client

        client = create_client(supabase_url, service_role_key)
        _supabase_client = client
        _supabase_client_credentials = credentials
        return client


def build_object_path(content_type: str) -> str:
    """Generate a flat server-side UUID object path derived from a validated MIME type."""
    normalized = content_type.strip().lower()
    ext = CONTENT_TYPE_EXTENSIONS.get(normalized)
    if ext is None:
        raise ValueError(f"Unsupported content_type: {content_type!r}")
    return f"{uuid.uuid4()}.{ext}"


def create_signed_upload_url(
    *,
    bucket: str,
    content_type: str,
    filename: str | None = None,
) -> SignedUploadResult:
    """Create a short-lived Supabase Storage signed upload URL for a validated image upload."""
    if bucket not in ALLOWED_BUCKETS:
        raise ValueError(f"Unsupported bucket: {bucket!r}")

    # Intentionally ignore client-supplied filename/path segments to prevent traversal or spoofing.
    _ = filename
    object_path = build_object_path(content_type)
    client = get_supabase_client()

    try:
        raw_response = client.storage.from_(bucket).create_signed_upload_url(object_path)
    except (StorageException, httpx.HTTPError) as exc:
        raise StorageServiceError("Failed to generate signed upload URL") from exc

    if not isinstance(raw_response, dict):
        raise StorageServiceError("Invalid response from storage service")

    signed_url = raw_response.get("signed_url") or raw_response.get("signedUrl")
    token = raw_response.get("token")
    if (
        not isinstance(signed_url, str)
        or not signed_url.strip()
        or not isinstance(token, str)
        or not token.strip()
    ):
        raise StorageServiceError("Invalid response from storage service")

    return SignedUploadResult(
        signed_url=signed_url,
        token=token,
        object_path=object_path,
        path=f"{bucket}/{object_path}",
    )
