"""Group context resolution, active-group fallback, and invite code helpers."""

import re
from uuid import UUID

from django.http import HttpRequest

from coffee.errors import ApiError
from coffee.i18n import get_error_message
from coffee.models import (
    INVITE_CODE_ALPHABET,
    INVITE_CODE_RAW_LENGTH,
    Group,
    GroupInvite,
    GroupMembership,
    UserProfile,
    generate_invite_code,
)

__all__ = [
    "INVITE_CODE_ALPHABET",
    "INVITE_CODE_RAW_LENGTH",
    "fallback_active_group",
    "generate_invite_code",
    "generate_unique_invite_code",
    "normalize_invite_code",
    "resolve_active_membership",
]

_INVITE_CODE_CLEAN_RE = re.compile(r"[\s-]+")
_INVITE_CODE_CHARSET = frozenset(INVITE_CODE_ALPHABET)


def generate_unique_invite_code(*, max_attempts: int = 10) -> str:
    """Generate an unambiguous invite code guaranteed unused in GroupInvite."""
    for _ in range(max_attempts):
        candidate = generate_invite_code()
        if not GroupInvite.objects.filter(code=candidate).exists():
            return candidate
    raise RuntimeError(f"Failed to generate a unique invite code after {max_attempts} attempts.")


def normalize_invite_code(raw_code: str) -> str | None:
    """Normalize user input to canonical XXXX-XXXX-XXXX format, or None if invalid."""
    if not isinstance(raw_code, str):
        return None
    cleaned = _INVITE_CODE_CLEAN_RE.sub("", raw_code).upper()
    if len(cleaned) != INVITE_CODE_RAW_LENGTH:
        return None
    if any(ch not in _INVITE_CODE_CHARSET for ch in cleaned):
        return None
    return f"{cleaned[0:4]}-{cleaned[4:8]}-{cleaned[8:12]}"


def fallback_active_group(
    user: UserProfile,
    *,
    exclude_group_id: UUID | None = None,
) -> Group | None:
    """Select and persist the user's fallback active group (preferring active groups)."""
    memberships = GroupMembership.objects.select_related("group").filter(user=user)
    if exclude_group_id is not None:
        memberships = memberships.exclude(group_id=exclude_group_id)

    membership = (
        memberships.filter(group__is_active=True).order_by("joined_at", "id").first()
        or memberships.order_by("joined_at", "id").first()
    )
    next_group = membership.group if membership is not None else None
    next_group_id = next_group.id if next_group is not None else None

    if user.active_group_id != next_group_id:
        user.active_group = next_group
        user.save(update_fields=["active_group", "updated_at"])

    return next_group


def resolve_active_membership(
    request: HttpRequest,
    *,
    require_active: bool = True,
) -> GroupMembership:
    """Resolve the caller's target GroupMembership via X-Group-Id or UserProfile.active_group."""
    user: UserProfile = request.auth
    raw_group_id = (request.headers.get("X-Group-Id") or "").strip()

    if raw_group_id:
        try:
            parsed_group_id = UUID(raw_group_id)
        except ValueError as exc:
            raise ApiError(
                422,
                get_error_message("invalid_group_id_header", request=request),
                code="invalid_group_id",
            ) from exc

        membership = (
            GroupMembership.objects.select_related("group", "user")
            .filter(group_id=parsed_group_id, user=user)
            .first()
        )
        if membership is None:
            raise ApiError(
                403,
                get_error_message("group_membership_required", request=request),
                code="group_membership_required",
            )
    else:
        if user.active_group_id is None:
            raise ApiError(
                403,
                get_error_message("no_active_group", request=request),
                code="no_active_group",
            )

        membership = (
            GroupMembership.objects.select_related("group", "user")
            .filter(group_id=user.active_group_id, user=user)
            .first()
        )
        if membership is None:
            fallback_active_group(user, exclude_group_id=user.active_group_id)
            raise ApiError(
                403,
                get_error_message("no_active_group", request=request),
                code="no_active_group",
            )

    if require_active and not membership.group.is_active:
        raise ApiError(
            403,
            get_error_message("group_archived", request=request),
            code="group_archived",
        )

    return membership
