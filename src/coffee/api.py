"""Django Ninja API configuration and endpoints for the coffee app."""

from django.http import HttpRequest
from ninja import NinjaAPI
from ninja.errors import HttpError

from coffee.auth import FirebaseBearerAuth
from coffee.models import UserProfile
from coffee.schemas import SignedUploadIn, SignedUploadOut, UserProfileOut, UserProfileUpdateIn
from coffee.services.storage import StorageServiceError, create_signed_upload_url

api = NinjaAPI(
    title="Specialty Coffee Group Tracker API",
    version="1.0.0",
    urls_namespace="api-v1",
    auth=FirebaseBearerAuth(),
)


@api.get("/me", response=UserProfileOut, tags=["Profile"])
def get_me(request: HttpRequest) -> UserProfile:
    """Return the authenticated user's profile."""
    return request.auth


@api.patch("/me", response=UserProfileOut, tags=["Profile"])
def update_me(request: HttpRequest, payload: UserProfileUpdateIn) -> UserProfile:
    """Update the authenticated user's display_name and/or avatar_url."""
    profile: UserProfile = request.auth
    changed_fields: list[str] = []

    if "display_name" in payload.model_fields_set and payload.display_name is not None:
        profile.display_name = payload.display_name
        changed_fields.append("display_name")

    if "avatar_url" in payload.model_fields_set:
        profile.avatar_url = str(payload.avatar_url) if payload.avatar_url is not None else None
        changed_fields.append("avatar_url")

    if changed_fields:
        profile.save(update_fields=[*changed_fields, "updated_at"])

    return profile


@api.post("/uploads/signed-url", response=SignedUploadOut, tags=["Uploads"])
def create_signed_upload(request: HttpRequest, payload: SignedUploadIn) -> SignedUploadOut:
    """Generate a short-lived signed upload URL for direct Supabase Storage uploads."""
    try:
        result = create_signed_upload_url(
            bucket=payload.bucket,
            content_type=payload.content_type,
            filename=payload.filename,
        )
    except StorageServiceError as exc:
        raise HttpError(503, "Media upload service unavailable") from exc

    return SignedUploadOut(
        signed_url=result.signed_url,
        token=result.token,
        object_path=result.object_path,
        path=result.path,
    )
