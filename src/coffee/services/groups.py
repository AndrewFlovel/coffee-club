"""Group context resolution, RBAC guards, serializers, and invite lifecycle helpers."""

import re
from typing import Literal
from uuid import UUID

from django.db.models import Count, Exists, F, OuterRef, Q, QuerySet
from django.http import HttpRequest
from django.utils import timezone

from coffee.errors import ApiError
from coffee.i18n import get_error_message
from coffee.models import (
    INVITE_CODE_ALPHABET,
    INVITE_CODE_RAW_LENGTH,
    BrewRound,
    CoffeeOfTheWeek,
    CoffeeRole,
    Group,
    GroupInvite,
    GroupMembership,
    GroupRole,
    InviteType,
    Language,
    UserProfile,
    generate_invite_code,
)
from coffee.schemas import (
    GroupDetailOut,
    GroupInviteOut,
    GroupMemberOut,
    GroupOut,
    MyGroupMembershipOut,
    PendingInviteOut,
    UserProfileOut,
    UserSummaryOut,
)
from coffee.services.storage import UploadBucket

__all__ = [
    "INVITE_CODE_ALPHABET",
    "INVITE_CODE_RAW_LENGTH",
    "assert_invite_actionable",
    "assert_not_last_owner",
    "can_mutate_brew",
    "can_mutate_coffee",
    "fallback_active_group",
    "generate_invite_code",
    "generate_unique_invite_code",
    "get_pending_invites_queryset",
    "get_user_memberships_queryset",
    "is_group_moderator",
    "normalize_invite_code",
    "require_can_mutate_brew",
    "require_can_mutate_coffee",
    "require_can_upload_bucket",
    "require_coffee_role",
    "require_group_membership",
    "require_group_role",
    "require_platform_admin",
    "resolve_active_membership",
    "serialize_group_detail",
    "serialize_group_invite",
    "serialize_group_member",
    "serialize_my_membership",
    "serialize_pending_invite",
    "serialize_user_profile",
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


def require_platform_admin(request: HttpRequest) -> UserProfile:
    """Ensure the authenticated user holds is_platform_admin=True."""
    user: UserProfile = request.auth
    if not user.is_platform_admin:
        raise ApiError(
            403,
            get_error_message("platform_admin_required", request=request),
            code="platform_admin_required",
        )
    return user


def require_group_membership(
    request: HttpRequest,
    group_id: UUID,
    *,
    require_active: bool = False,
    allowed_roles: tuple[GroupRole, ...] | None = None,
) -> GroupMembership:
    """Ensure the caller belongs to group_id, holds an allowed role, and group is active."""
    membership = (
        GroupMembership.objects.select_related("group", "user")
        .filter(group_id=group_id, user=request.auth)
        .first()
    )
    if membership is None:
        raise ApiError(
            403,
            get_error_message("group_membership_required", request=request),
            code="group_membership_required",
        )

    if allowed_roles is not None and membership.group_role not in allowed_roles:
        raise ApiError(
            403,
            get_error_message("insufficient_group_role", request=request),
            code="insufficient_group_role",
        )

    if require_active and not membership.group.is_active:
        raise ApiError(
            403,
            get_error_message("group_archived", request=request),
            code="group_archived",
        )

    return membership


def get_user_memberships_queryset(user: UserProfile) -> QuerySet[GroupMembership]:
    """Return a user's memberships annotated with group member_count."""
    return (
        GroupMembership.objects.select_related("group")
        .filter(user=user)
        .annotate(member_count=Count("group__memberships", distinct=True))
        .order_by("joined_at", "id")
    )


def get_pending_invites_queryset(user: UserProfile) -> QuerySet[GroupInvite]:
    """Return active email-targeted invites pending acceptance for user."""
    now = timezone.now()
    existing_membership = GroupMembership.objects.filter(
        group_id=OuterRef("group_id"),
        user=user,
    )
    return (
        GroupInvite.objects.select_related("group", "created_by")
        .filter(
            invite_type=InviteType.EMAIL,
            invited_email=user.email,
            revoked_at__isnull=True,
            declined_at__isnull=True,
            group__is_active=True,
        )
        .filter(Q(max_uses__isnull=True) | Q(use_count__lt=F("max_uses")))
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        .exclude(Exists(existing_membership))
        .order_by("-created_at", "id")
    )


def _serialize_user_summary(user: UserProfile | None) -> UserSummaryOut | None:
    if user is None:
        return None
    return UserSummaryOut(
        id=user.id,
        display_name=user.display_name,
        avatar_url=user.avatar_url,
    )


def serialize_my_membership(
    membership: GroupMembership,
    *,
    member_count: int,
) -> MyGroupMembershipOut:
    """Serialize a GroupMembership into MyGroupMembershipOut."""
    return MyGroupMembershipOut(
        group_id=membership.group_id,
        group=GroupOut.model_validate(membership.group),
        group_role=GroupRole(membership.group_role),
        coffee_roles=[CoffeeRole(role) for role in (membership.coffee_roles or [])],
        member_count=member_count,
        joined_at=membership.joined_at,
    )


def serialize_user_profile(user: UserProfile) -> UserProfileOut:
    """Serialize UserProfile with memberships, active_membership, and pending invite count."""
    annotated_memberships = list(get_user_memberships_queryset(user))
    serialized_memberships = [
        serialize_my_membership(m, member_count=m.member_count) for m in annotated_memberships
    ]

    active_membership = next(
        (m for m in serialized_memberships if m.group_id == user.active_group_id),
        None,
    )
    active_group = active_membership.group if active_membership is not None else None
    if active_group is None and user.active_group_id is not None:
        active_group = GroupOut.model_validate(user.active_group)

    pending_invites_count = get_pending_invites_queryset(user).count()

    return UserProfileOut(
        id=user.id,
        firebase_uid=user.firebase_uid,
        email=user.email,
        display_name=user.display_name,
        avatar_url=user.avatar_url,
        preferred_language=Language(user.preferred_language),
        knowledge_level=user.knowledge_level,
        is_platform_admin=user.is_platform_admin,
        active_group=active_group,
        active_membership=active_membership,
        memberships=serialized_memberships,
        pending_invites_count=pending_invites_count,
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def serialize_group_detail(group: Group, *, viewer: UserProfile) -> GroupDetailOut:
    """Serialize GroupDetailOut using a single membership aggregate query."""
    counts = GroupMembership.objects.filter(group_id=group.id).aggregate(
        member_count=Count("id"),
        owner_count=Count("id", filter=Q(group_role=GroupRole.OWNER)),
    )
    member_count = counts["member_count"] or 0
    owner_count = counts["owner_count"] or 0

    viewer_membership = (
        GroupMembership.objects.select_related("group")
        .filter(group_id=group.id, user=viewer)
        .first()
    )
    my_membership = (
        serialize_my_membership(viewer_membership, member_count=member_count)
        if viewer_membership is not None
        else None
    )

    return GroupDetailOut(
        id=group.id,
        name=group.name,
        slug=group.slug,
        description=group.description,
        is_active=group.is_active,
        member_count=member_count,
        owner_count=owner_count,
        created_by=_serialize_user_summary(group.created_by),
        my_membership=my_membership,
        created_at=group.created_at,
        updated_at=group.updated_at,
    )


def serialize_group_member(membership: GroupMembership) -> GroupMemberOut:
    """Serialize a GroupMembership into GroupMemberOut."""
    return GroupMemberOut(
        id=membership.id,
        group_id=membership.group_id,
        user=UserSummaryOut(
            id=membership.user.id,
            display_name=membership.user.display_name,
            avatar_url=membership.user.avatar_url,
        ),
        email=membership.user.email,
        group_role=GroupRole(membership.group_role),
        coffee_roles=[CoffeeRole(role) for role in (membership.coffee_roles or [])],
        invited_by=_serialize_user_summary(membership.invited_by),
        joined_at=membership.joined_at,
        updated_at=membership.updated_at,
    )


def serialize_group_invite(invite: GroupInvite) -> GroupInviteOut:
    """Serialize a GroupInvite into GroupInviteOut."""
    return GroupInviteOut(
        id=invite.id,
        group_id=invite.group_id,
        code=invite.code,
        join_path=f"/join/{invite.code}",
        invite_type=InviteType(invite.invite_type),
        invited_email=invite.invited_email,
        assigned_group_role=GroupRole(invite.assigned_group_role),
        assigned_coffee_roles=[CoffeeRole(role) for role in (invite.assigned_coffee_roles or [])],
        max_uses=invite.max_uses,
        use_count=invite.use_count,
        status=invite.status,
        expires_at=invite.expires_at,
        revoked_at=invite.revoked_at,
        declined_at=invite.declined_at,
        created_by=_serialize_user_summary(invite.created_by),
        created_at=invite.created_at,
    )


def serialize_pending_invite(invite: GroupInvite) -> PendingInviteOut:
    """Serialize an active email GroupInvite into PendingInviteOut."""
    return PendingInviteOut(
        id=invite.id,
        code=invite.code,
        join_path=f"/join/{invite.code}",
        group=GroupOut.model_validate(invite.group),
        assigned_group_role=GroupRole(invite.assigned_group_role),
        assigned_coffee_roles=[CoffeeRole(role) for role in (invite.assigned_coffee_roles or [])],
        expires_at=invite.expires_at,
        invited_by=_serialize_user_summary(invite.created_by),
        created_at=invite.created_at,
    )


def assert_not_last_owner(
    request: HttpRequest,
    group_id: UUID,
    target_membership: GroupMembership,
) -> None:
    """Guard inside transaction.atomic() so a group always keeps at least one owner."""
    if target_membership.group_role != GroupRole.OWNER:
        return

    owner_ids = list(
        GroupMembership.objects.select_for_update()
        .filter(group_id=group_id, group_role=GroupRole.OWNER)
        .order_by("id")
        .values_list("id", flat=True)
    )
    if len(owner_ids) <= 1 or owner_ids == [target_membership.id]:
        raise ApiError(
            409,
            get_error_message("last_owner_required", request=request),
            code="last_owner_required",
        )


def assert_invite_actionable(
    request: HttpRequest,
    invite: GroupInvite,
    *,
    user: UserProfile,
    check_already_member: bool = False,
    require_active_group: bool = True,
) -> None:
    """Validate invite ownership, lifecycle status, membership, and group active state."""
    if invite.invite_type == InviteType.EMAIL and invite.invited_email != user.email:
        raise ApiError(
            403,
            get_error_message("invite_email_mismatch", request=request),
            code="invite_email_mismatch",
        )

    if invite.revoked_at is not None:
        raise ApiError(
            410,
            get_error_message("invite_revoked", request=request),
            code="invite_revoked",
        )

    if invite.declined_at is not None:
        raise ApiError(
            410,
            get_error_message("invite_declined", request=request),
            code="invite_declined",
        )

    if (
        check_already_member
        and GroupMembership.objects.filter(group_id=invite.group_id, user=user).exists()
    ):
        raise ApiError(
            409,
            get_error_message("already_group_member", request=request),
            code="already_group_member",
        )

    if invite.max_uses is not None and invite.use_count >= invite.max_uses:
        raise ApiError(
            410,
            get_error_message("invite_exhausted", request=request),
            code="invite_exhausted",
        )

    if invite.expires_at is not None and invite.expires_at <= timezone.now():
        raise ApiError(
            410,
            get_error_message("invite_expired", request=request),
            code="invite_expired",
        )

    if require_active_group and not invite.group.is_active:
        raise ApiError(
            403,
            get_error_message("group_archived", request=request),
            code="group_archived",
        )


def is_group_moderator(membership: GroupMembership) -> bool:
    """Return True when the membership holds Owner or Admin governance authority."""
    return membership.group_role in (GroupRole.OWNER, GroupRole.ADMIN)


def require_group_role(
    request: HttpRequest,
    membership: GroupMembership,
    allowed_roles: tuple[GroupRole, ...],
) -> None:
    """Ensure the membership holds one of the allowed governance roles."""
    if membership.group_role not in allowed_roles:
        raise ApiError(
            403,
            get_error_message("insufficient_group_role", request=request),
            code="insufficient_group_role",
        )


def require_coffee_role(
    request: HttpRequest,
    membership: GroupMembership,
    role: CoffeeRole,
) -> None:
    """Ensure the membership holds the required functional CoffeeRole."""
    if not membership.has_coffee_role(role):
        raise ApiError(
            403,
            get_error_message("missing_coffee_role", request=request),
            code="missing_coffee_role",
        )


def can_mutate_coffee(membership: GroupMembership, coffee: CoffeeOfTheWeek) -> bool:
    """Return True if the caller may edit the coffee (moderators or creator dealer)."""
    if not membership.group.is_active:
        return False
    if is_group_moderator(membership):
        return True
    return coffee.created_by_id == membership.user_id and membership.has_coffee_role(
        CoffeeRole.COFFEE_DEALER
    )


def require_can_mutate_coffee(
    request: HttpRequest,
    membership: GroupMembership,
    coffee: CoffeeOfTheWeek,
    *,
    action: Literal["update", "delete"] = "update",
) -> None:
    """Enforce Owner/Admin moderation or creator-with-coffee_dealer guard on a coffee."""
    if is_group_moderator(membership):
        return
    if coffee.created_by_id != membership.user_id:
        key = "coffee_update_forbidden" if action == "update" else "coffee_delete_forbidden"
        raise ApiError(
            403,
            get_error_message(key, request=request),
            code="insufficient_group_role",
        )
    if not membership.has_coffee_role(CoffeeRole.COFFEE_DEALER):
        raise ApiError(
            403,
            get_error_message("missing_coffee_role", request=request),
            code="missing_coffee_role",
        )


def can_mutate_brew(membership: GroupMembership, brew_round: BrewRound) -> bool:
    """Return True if the caller may edit/delete the brew (moderators or logger brewer)."""
    if not membership.group.is_active:
        return False
    if is_group_moderator(membership):
        return True
    return brew_round.logged_by_id == membership.user_id and membership.has_coffee_role(
        CoffeeRole.COFFEE_BREWER
    )


def require_can_mutate_brew(
    request: HttpRequest,
    membership: GroupMembership,
    brew_round: BrewRound,
    *,
    action: Literal["update", "delete"] = "update",
) -> None:
    """Enforce Owner/Admin moderation or logger-with-coffee_brewer guard on a brew round."""
    if is_group_moderator(membership):
        return
    if brew_round.logged_by_id != membership.user_id:
        key = "brew_update_forbidden" if action == "update" else "brew_delete_forbidden"
        raise ApiError(
            403,
            get_error_message(key, request=request),
            code="insufficient_group_role",
        )
    if not membership.has_coffee_role(CoffeeRole.COFFEE_BREWER):
        raise ApiError(
            403,
            get_error_message("missing_coffee_role", request=request),
            code="missing_coffee_role",
        )


def require_can_upload_bucket(
    request: HttpRequest,
    membership: GroupMembership,
    bucket: UploadBucket,
) -> None:
    """Enforce bucket-specific upload permissions (moderators or matching CoffeeRole)."""
    if is_group_moderator(membership):
        return
    required_role = (
        CoffeeRole.COFFEE_DEALER if bucket == "coffee-bags" else CoffeeRole.COFFEE_BREWER
    )
    require_coffee_role(request, membership, required_role)
