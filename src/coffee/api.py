"""Django Ninja API configuration and endpoints for the coffee app."""

from datetime import date
from uuid import UUID

from django.db.models import ProtectedError, QuerySet
from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from ninja import NinjaAPI, Status
from ninja.errors import HttpError

from coffee.auth import FirebaseBearerAuth
from coffee.models import CoffeeOfTheWeek, UserProfile
from coffee.schemas import (
    CoffeeDateRangeOut,
    CoffeeDetailOut,
    CoffeeFiltersAppliedOut,
    CoffeeFiltersOut,
    CoffeeIn,
    CoffeeOut,
    CoffeePatchIn,
    ErrorOut,
    SignedUploadIn,
    SignedUploadOut,
    UserProfileOut,
    UserProfileUpdateIn,
    UserSummaryOut,
)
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


def _normalize_query_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _get_group_coffee_or_404(request: HttpRequest, coffee_id: UUID) -> CoffeeOfTheWeek:
    return get_object_or_404(
        CoffeeOfTheWeek.objects.select_related("created_by"),
        id=coffee_id,
        group_id=request.auth.default_group_id,
    )


@api.get("/coffees", response=list[CoffeeOut], tags=["Coffees"])
def list_coffees(request: HttpRequest, is_active: bool | None = None) -> QuerySet[CoffeeOfTheWeek]:
    """List coffees for the authenticated user's group, optionally filtered by active status."""
    queryset = CoffeeOfTheWeek.objects.select_related("created_by").filter(
        group_id=request.auth.default_group_id
    )
    if is_active is not None:
        queryset = queryset.filter(is_active=is_active)
    return queryset.order_by("-roast_date", "-created_at")


@api.post("/coffees", response={201: CoffeeOut}, tags=["Coffees"])
def create_coffee(request: HttpRequest, payload: CoffeeIn) -> Status[CoffeeOfTheWeek]:
    """Create a new Coffee of the Week entry in the authenticated user's group."""
    coffee = CoffeeOfTheWeek.objects.create(
        group=request.auth.default_group,
        created_by=request.auth,
        origin=payload.origin,
        roaster=payload.roaster,
        varietal_or_process=payload.varietal_or_process,
        roast_date=payload.roast_date,
        bag_image_path=payload.bag_image_path,
        is_active=payload.is_active,
    )
    return Status(201, coffee)


@api.get("/coffees/{coffee_id}", response=CoffeeDetailOut, tags=["Coffees"])
def get_coffee_detail(
    request: HttpRequest,
    coffee_id: UUID,
    search: str | None = None,
    method_name: str | None = None,
    grind_size: str | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
) -> CoffeeDetailOut:
    """Retrieve a coffee's details, filter facets, and user-participated brew rounds."""
    coffee = _get_group_coffee_or_404(request, coffee_id)
    brew_count = 0

    return CoffeeDetailOut(
        id=coffee.id,
        group_id=coffee.group_id,
        origin=coffee.origin,
        roaster=coffee.roaster,
        varietal_or_process=coffee.varietal_or_process,
        roast_date=coffee.roast_date,
        bag_image_path=coffee.bag_image_path,
        is_active=coffee.is_active,
        created_by=UserSummaryOut.model_validate(coffee.created_by),
        created_at=coffee.created_at,
        updated_at=coffee.updated_at,
        brew_count=brew_count,
        can_delete=(coffee.created_by_id == request.auth.id and brew_count == 0),
        filters=CoffeeFiltersOut(
            applied=CoffeeFiltersAppliedOut(
                search=_normalize_query_text(search),
                method_name=_normalize_query_text(method_name),
                grind_size=_normalize_query_text(grind_size),
                from_date=from_date,
                to_date=to_date,
            ),
            available_methods=[],
            available_grind_sizes=[],
            date_range=CoffeeDateRangeOut(min_date=None, max_date=None),
        ),
        participated_brews=[],
    )


@api.patch("/coffees/{coffee_id}", response=CoffeeOut, tags=["Coffees"])
def update_coffee(request: HttpRequest, coffee_id: UUID, payload: CoffeePatchIn) -> CoffeeOfTheWeek:
    """Partially update a coffee entry (creator only)."""
    coffee = _get_group_coffee_or_404(request, coffee_id)
    if coffee.created_by_id != request.auth.id:
        raise HttpError(403, "Only the coffee creator can update this coffee")

    updatable_fields = (
        "origin",
        "roaster",
        "varietal_or_process",
        "roast_date",
        "bag_image_path",
        "is_active",
    )
    changed_fields: list[str] = []
    for field_name in updatable_fields:
        if field_name in payload.model_fields_set:
            setattr(coffee, field_name, getattr(payload, field_name))
            changed_fields.append(field_name)

    if changed_fields:
        coffee.save(update_fields=[*changed_fields, "updated_at"])

    return coffee


@api.delete("/coffees/{coffee_id}", response={204: None, 409: ErrorOut}, tags=["Coffees"])
def delete_coffee(request: HttpRequest, coffee_id: UUID) -> Status[None]:
    """Delete a coffee entry (creator only; returns 409 if protected by brew rounds)."""
    coffee = _get_group_coffee_or_404(request, coffee_id)
    if coffee.created_by_id != request.auth.id:
        raise HttpError(403, "Only the coffee creator can delete this coffee")

    try:
        coffee.delete()
    except ProtectedError as exc:
        raise HttpError(
            409,
            "Cannot delete coffee with existing brew rounds; "
            "archive it by setting is_active=false instead",
        ) from exc

    return Status(204, None)
