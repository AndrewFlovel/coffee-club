"""Django Ninja API configuration and endpoints for the coffee app."""

from datetime import date, timedelta
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import (
    Avg,
    BooleanField,
    Case,
    Count,
    Exists,
    F,
    IntegerField,
    Max,
    Min,
    OuterRef,
    Prefetch,
    ProtectedError,
    Q,
    QuerySet,
    Sum,
    Value,
    When,
)
from django.db.models.functions import Coalesce
from django.http import HttpRequest
from django.shortcuts import get_object_or_404
from django.utils import timezone, translation
from django.utils.text import slugify
from ninja import NinjaAPI, Status
from ninja.errors import HttpError

from coffee.auth import FirebaseBearerAuth
from coffee.errors import ApiError
from coffee.i18n import (
    DEFAULT_LANGUAGE,
    LANGUAGE_LABELS,
    SUPPORTED_LANGUAGES,
    get_coffee_role_description,
    get_drink_preparation_presets,
    get_error_message,
    get_group_role_description,
    get_knowledge_level_label,
    resolve_request_language,
)
from coffee.models import (
    BrewRound,
    CoffeeOfTheWeek,
    CoffeeRole,
    CupTasting,
    GrindSize,
    Group,
    GroupInvite,
    GroupMembership,
    GroupRole,
    InviteType,
    Language,
    MilkType,
    UserProfile,
    all_coffee_roles,
)
from coffee.schemas import (
    ApiMetaOut,
    AssignGroupOwnerIn,
    BrewRoundDetailOut,
    BrewRoundIn,
    BrewRoundOut,
    BrewRoundPatchIn,
    ChoiceOptionOut,
    CoffeeDateRangeOut,
    CoffeeDetailOut,
    CoffeeFiltersAppliedOut,
    CoffeeFiltersOut,
    CoffeeIn,
    CoffeeOut,
    CoffeePatchIn,
    CupTastingOut,
    CupTastingUpsertIn,
    DrinkPreparationOptionOut,
    ErrorOut,
    GrindSizeQuery,
    GroupCreateIn,
    GroupDetailOut,
    GroupInviteCreateIn,
    GroupInviteOut,
    GroupMemberOut,
    GroupMemberPatchIn,
    GroupOut,
    GroupPatchIn,
    GroupSummaryOut,
    InvitePreviewOut,
    InviteStatus,
    KnowledgeLevelOptionOut,
    LanguageOptionOut,
    MethodSummaryOut,
    MyGroupMembershipOut,
    PendingInviteOut,
    PlatformGroupSummaryOut,
    RoleOptionOut,
    SignedUploadIn,
    SignedUploadOut,
    TastingAgentQuestionsOut,
    TastingAgentSubmitIn,
    TopRatedCoffeeOut,
    UserCupSummaryOut,
    UserProfileOut,
    UserProfileUpdateIn,
    UserSummaryOut,
    resolve_knowledge_tier,
)
from coffee.services.groups import (
    assert_invite_actionable,
    assert_not_last_owner,
    can_mutate_brew,
    can_mutate_coffee,
    fallback_active_group,
    generate_unique_invite_code,
    get_pending_invites_queryset,
    get_user_memberships_queryset,
    is_group_moderator,
    normalize_invite_code,
    require_can_mutate_brew,
    require_can_mutate_coffee,
    require_can_upload_bucket,
    require_coffee_role,
    require_group_membership,
    require_group_role,
    require_platform_admin,
    resolve_active_membership,
    serialize_group_detail,
    serialize_group_invite,
    serialize_group_member,
    serialize_my_membership,
    serialize_pending_invite,
    serialize_user_profile,
)
from coffee.services.storage import StorageServiceError, create_signed_upload_url
from coffee.services.tasting_agent import (
    TastingAgentError,
    TastingAgentValidationError,
    build_taster_brew_context,
    format_tasting_submission,
    generate_tasting_questions,
)

api = NinjaAPI(
    title="Specialty Coffee Group Tracker API",
    version="1.0.0",
    urls_namespace="api-v1",
    auth=FirebaseBearerAuth(),
)


@api.exception_handler(ApiError)
def handle_api_error(request: HttpRequest, exc: ApiError):
    """Serialize structured ApiError responses with a machine-readable code."""
    return api.create_response(
        request,
        {"detail": exc.message, "code": exc.code},
        status=exc.status_code,
    )


@api.get("/meta", auth=None, response=ApiMetaOut, tags=["Meta"])
def get_api_meta(request: HttpRequest) -> ApiMetaOut:
    """Return active language, supported languages, and localized choice labels."""
    active_lang = resolve_request_language(request)
    with translation.override(active_lang):
        grind_sizes = [
            ChoiceOptionOut(value=value, label=str(label)) for value, label in GrindSize.choices
        ]
        milk_types = [
            ChoiceOptionOut(value=value, label=str(label)) for value, label in MilkType.choices
        ]
        group_roles = [
            RoleOptionOut(
                value=value,
                label=str(label),
                description=get_group_role_description(value, lang=active_lang),
            )
            for value, label in GroupRole.choices
        ]
        coffee_roles = [
            RoleOptionOut(
                value=value,
                label=str(label),
                description=get_coffee_role_description(value, lang=active_lang),
            )
            for value, label in CoffeeRole.choices
        ]

    drink_preparations = [
        DrinkPreparationOptionOut(**item)
        for item in get_drink_preparation_presets(lang=active_lang)
    ]

    knowledge_levels = [
        KnowledgeLevelOptionOut(
            level=level,
            tier=resolve_knowledge_tier(level),
            label=get_knowledge_level_label(level, lang=active_lang),
        )
        for level in range(6)
    ]

    return ApiMetaOut(
        language=Language(active_lang),
        default_language=Language(DEFAULT_LANGUAGE),
        supported_languages=[
            LanguageOptionOut(code=Language(code), label=LANGUAGE_LABELS[code])
            for code in SUPPORTED_LANGUAGES
        ],
        grind_sizes=grind_sizes,
        milk_types=milk_types,
        drink_preparations=drink_preparations,
        knowledge_levels=knowledge_levels,
        group_roles=group_roles,
        coffee_roles=coffee_roles,
    )


@api.get("/me", response=UserProfileOut, tags=["Profile"])
def get_me(request: HttpRequest) -> UserProfileOut:
    """Return the authenticated user's profile, memberships, and pending invite count."""
    return serialize_user_profile(request.auth)


@api.patch("/me", response=UserProfileOut, tags=["Profile"])
def update_me(request: HttpRequest, payload: UserProfileUpdateIn) -> UserProfileOut:
    """Update the authenticated user's profile fields and/or active group."""
    profile: UserProfile = request.auth
    changed_fields: list[str] = []

    if "display_name" in payload.model_fields_set and payload.display_name is not None:
        profile.display_name = payload.display_name
        changed_fields.append("display_name")

    if "avatar_url" in payload.model_fields_set:
        profile.avatar_url = str(payload.avatar_url) if payload.avatar_url is not None else None
        changed_fields.append("avatar_url")

    if "preferred_language" in payload.model_fields_set and payload.preferred_language is not None:
        profile.preferred_language = payload.preferred_language
        changed_fields.append("preferred_language")

    if "knowledge_level" in payload.model_fields_set and payload.knowledge_level is not None:
        profile.knowledge_level = payload.knowledge_level
        changed_fields.append("knowledge_level")

    if "active_group_id" in payload.model_fields_set and payload.active_group_id is not None:
        membership = (
            GroupMembership.objects.select_related("group")
            .filter(group_id=payload.active_group_id, user=profile)
            .first()
        )
        if membership is None:
            raise ApiError(
                403,
                get_error_message("group_membership_required", request=request),
                code="group_membership_required",
            )
        profile.active_group = membership.group
        changed_fields.append("active_group")

    if changed_fields:
        profile.save(update_fields=[*changed_fields, "updated_at"])

    return serialize_user_profile(profile)


# ---------------------------------------------------------------------------
# Group & Membership Management (/api/v1/groups/*)
# ---------------------------------------------------------------------------


@api.get("/groups", response=list[MyGroupMembershipOut], tags=["Groups"])
def list_my_groups(request: HttpRequest) -> list[MyGroupMembershipOut]:
    """List all groups the authenticated user belongs to."""
    return [
        serialize_my_membership(membership, member_count=membership.member_count)
        for membership in get_user_memberships_queryset(request.auth)
    ]


@api.post("/groups", response={201: GroupDetailOut}, tags=["Groups"])
def create_group(request: HttpRequest, payload: GroupCreateIn) -> Status[GroupDetailOut]:
    """Create a new group and assign its initial owner (Platform Admin only)."""
    caller = require_platform_admin(request)

    slug = payload.slug if payload.slug is not None else slugify(payload.name)[:140].strip("-")
    if not slug:
        raise ApiError(
            422,
            get_error_message("group_slug_invalid", request=request),
            code="group_slug_invalid",
        )

    if payload.owner_email is not None:
        owner = UserProfile.objects.filter(email=payload.owner_email).first()
        if owner is None:
            raise ApiError(
                404,
                get_error_message("user_not_found", request=request),
                code="user_not_found",
            )
    else:
        owner = caller

    owner_coffee_roles = (
        [role.value for role in payload.initial_owner_coffee_roles]
        if payload.initial_owner_coffee_roles is not None
        else all_coffee_roles()
    )

    try:
        with transaction.atomic():
            if Group.objects.filter(slug=slug).exists():
                raise ApiError(
                    409,
                    get_error_message("group_slug_exists", request=request),
                    code="group_slug_exists",
                )
            group = Group.objects.create(
                name=payload.name,
                slug=slug,
                description=payload.description,
                created_by=caller,
            )
            GroupMembership.objects.create(
                group=group,
                user=owner,
                group_role=GroupRole.OWNER,
                coffee_roles=owner_coffee_roles,
                invited_by=caller if owner.id != caller.id else None,
            )
            if owner.active_group_id is None:
                owner.active_group = group
                owner.save(update_fields=["active_group", "updated_at"])
    except IntegrityError as exc:
        raise ApiError(
            409,
            get_error_message("group_slug_exists", request=request),
            code="group_slug_exists",
        ) from exc

    return Status(201, serialize_group_detail(group, viewer=caller))


@api.get("/groups/{group_id}", response=GroupDetailOut, tags=["Groups"])
def get_group_detail(request: HttpRequest, group_id: UUID) -> GroupDetailOut:
    """Return details for a group the caller belongs to (including archived groups)."""
    membership = require_group_membership(request, group_id, require_active=False)
    return serialize_group_detail(membership.group, viewer=request.auth)


@api.patch("/groups/{group_id}", response=GroupDetailOut, tags=["Groups"])
def update_group(
    request: HttpRequest,
    group_id: UUID,
    payload: GroupPatchIn,
) -> GroupDetailOut:
    """Update group metadata or archive/unarchive (Owner or Platform Admin)."""
    caller: UserProfile = request.auth
    if caller.is_platform_admin:
        group = get_object_or_404(Group.objects.select_related("created_by"), id=group_id)
    else:
        membership = require_group_membership(
            request,
            group_id,
            require_active=False,
            allowed_roles=(GroupRole.OWNER,),
        )
        group = Group.objects.select_related("created_by").get(id=membership.group_id)

    if not group.is_active and payload.is_active is not True:
        raise ApiError(
            403,
            get_error_message("group_archived", request=request),
            code="group_archived",
        )

    changed_fields: list[str] = []
    for field_name in ("name", "description", "is_active"):
        if field_name in payload.model_fields_set:
            setattr(group, field_name, getattr(payload, field_name))
            changed_fields.append(field_name)

    if changed_fields:
        group.save(update_fields=[*changed_fields, "updated_at"])

    return serialize_group_detail(group, viewer=caller)


@api.get("/groups/{group_id}/members", response=list[GroupMemberOut], tags=["Groups"])
def list_group_members(request: HttpRequest, group_id: UUID) -> list[GroupMemberOut]:
    """List all members of a group ordered by role (owner, admin, member) then join date."""
    require_group_membership(request, group_id, require_active=False)
    memberships = (
        GroupMembership.objects.select_related("user", "invited_by")
        .filter(group_id=group_id)
        .annotate(
            role_rank=Case(
                When(group_role=GroupRole.OWNER, then=Value(0)),
                When(group_role=GroupRole.ADMIN, then=Value(1)),
                default=Value(2),
                output_field=IntegerField(),
            )
        )
        .order_by("role_rank", "joined_at", "id")
    )
    return [serialize_group_member(m) for m in memberships]


@api.delete("/groups/{group_id}/members/me", response={204: None}, tags=["Groups"])
def leave_group(request: HttpRequest, group_id: UUID) -> Status[None]:
    """Remove the authenticated user from a group (subject to last-owner guard)."""
    require_group_membership(request, group_id, require_active=True)

    with transaction.atomic():
        membership = (
            GroupMembership.objects.select_for_update()
            .filter(group_id=group_id, user=request.auth)
            .first()
        )
        if membership is None:
            raise ApiError(
                403,
                get_error_message("group_membership_required", request=request),
                code="group_membership_required",
            )
        assert_not_last_owner(request, group_id, membership)
        membership.delete()
        if request.auth.active_group_id == group_id:
            fallback_active_group(request.auth, exclude_group_id=group_id)

    return Status(204, None)


@api.patch("/groups/{group_id}/members/{user_id}", response=GroupMemberOut, tags=["Groups"])
def update_group_member(
    request: HttpRequest,
    group_id: UUID,
    user_id: UUID,
    payload: GroupMemberPatchIn,
) -> GroupMemberOut:
    """Update a member's governance role and/or coffee roles."""
    caller_membership = require_group_membership(
        request,
        group_id,
        require_active=True,
        allowed_roles=(GroupRole.OWNER, GroupRole.ADMIN),
    )

    with transaction.atomic():
        target = (
            GroupMembership.objects.select_for_update(of=("self",))
            .select_related("user", "invited_by")
            .filter(group_id=group_id, user_id=user_id)
            .first()
        )
        if target is None:
            raise ApiError(
                404,
                get_error_message("user_not_found", request=request),
                code="user_not_found",
            )

        if caller_membership.group_role == GroupRole.ADMIN:
            if "group_role" in payload.model_fields_set:
                raise ApiError(
                    403,
                    get_error_message("insufficient_group_role", request=request),
                    code="insufficient_group_role",
                )
            if target.group_role != GroupRole.MEMBER and target.user_id != request.auth.id:
                raise ApiError(
                    403,
                    get_error_message("insufficient_group_role", request=request),
                    code="insufficient_group_role",
                )

        changed_fields: list[str] = []
        if "group_role" in payload.model_fields_set and payload.group_role is not None:
            if target.group_role == GroupRole.OWNER and payload.group_role != GroupRole.OWNER:
                assert_not_last_owner(request, group_id, target)
            if target.group_role != payload.group_role:
                target.group_role = payload.group_role
                changed_fields.append("group_role")

        if "coffee_roles" in payload.model_fields_set and payload.coffee_roles is not None:
            target.coffee_roles = [role.value for role in payload.coffee_roles]
            changed_fields.append("coffee_roles")

        if changed_fields:
            target.save(update_fields=[*changed_fields, "updated_at"])

    return serialize_group_member(target)


@api.delete("/groups/{group_id}/members/{user_id}", response={204: None}, tags=["Groups"])
def remove_group_member(request: HttpRequest, group_id: UUID, user_id: UUID) -> Status[None]:
    """Remove a member from a group (owner removes non-sole-owner; admin removes members)."""
    caller_membership = require_group_membership(
        request,
        group_id,
        require_active=True,
        allowed_roles=(GroupRole.OWNER, GroupRole.ADMIN),
    )

    with transaction.atomic():
        target = (
            GroupMembership.objects.select_for_update(of=("self",))
            .select_related("user")
            .filter(group_id=group_id, user_id=user_id)
            .first()
        )
        if target is None:
            raise ApiError(
                404,
                get_error_message("user_not_found", request=request),
                code="user_not_found",
            )
        if (
            caller_membership.group_role == GroupRole.ADMIN
            and target.group_role != GroupRole.MEMBER
        ):
            raise ApiError(
                403,
                get_error_message("insufficient_group_role", request=request),
                code="insufficient_group_role",
            )
        assert_not_last_owner(request, group_id, target)
        target_user = target.user
        target.delete()
        if target_user.active_group_id == group_id:
            fallback_active_group(target_user, exclude_group_id=group_id)

    return Status(204, None)


# ---------------------------------------------------------------------------
# Zero-SMTP Group Invitations (/api/v1/groups/*/invites & /api/v1/invites/*)
# ---------------------------------------------------------------------------


@api.get("/groups/{group_id}/invites", response=list[GroupInviteOut], tags=["Invites"])
def list_group_invites(
    request: HttpRequest,
    group_id: UUID,
    status: InviteStatus | None = None,
) -> list[GroupInviteOut]:
    """List invitations for a group (owner or admin), optionally filtered by status."""
    require_group_membership(
        request,
        group_id,
        require_active=False,
        allowed_roles=(GroupRole.OWNER, GroupRole.ADMIN),
    )
    invites = (
        GroupInvite.objects.select_related("created_by")
        .filter(group_id=group_id)
        .order_by("-created_at", "id")
    )
    results = [serialize_group_invite(invite) for invite in invites]
    if status is not None:
        results = [item for item in results if item.status == status]
    return results


@api.post("/groups/{group_id}/invites", response={201: GroupInviteOut}, tags=["Invites"])
def create_group_invite(
    request: HttpRequest,
    group_id: UUID,
    payload: GroupInviteCreateIn,
) -> Status[GroupInviteOut]:
    """Create a zero-SMTP shareable link or email-targeted group invitation."""
    caller_membership = require_group_membership(
        request,
        group_id,
        require_active=True,
        allowed_roles=(GroupRole.OWNER, GroupRole.ADMIN),
    )
    if (
        payload.assigned_group_role == GroupRole.ADMIN
        and caller_membership.group_role != GroupRole.OWNER
    ):
        raise ApiError(
            403,
            get_error_message("insufficient_group_role", request=request),
            code="insufficient_group_role",
        )

    expires_at = (
        timezone.now() + timedelta(days=payload.expires_in_days)
        if payload.expires_in_days is not None
        else None
    )
    max_uses = 1 if payload.invite_type == InviteType.EMAIL else payload.max_uses

    invite = GroupInvite.objects.create(
        group=caller_membership.group,
        code=generate_unique_invite_code(),
        invite_type=payload.invite_type,
        invited_email=payload.invited_email,
        assigned_group_role=payload.assigned_group_role,
        assigned_coffee_roles=[role.value for role in payload.assigned_coffee_roles],
        max_uses=max_uses,
        expires_at=expires_at,
        created_by=request.auth,
    )
    return Status(201, serialize_group_invite(invite))


@api.delete("/groups/{group_id}/invites/{invite_id}", response={204: None}, tags=["Invites"])
def revoke_group_invite(request: HttpRequest, group_id: UUID, invite_id: UUID) -> Status[None]:
    """Revoke an invitation idempotently (owner or admin, active group only)."""
    require_group_membership(
        request,
        group_id,
        require_active=True,
        allowed_roles=(GroupRole.OWNER, GroupRole.ADMIN),
    )
    invite = get_object_or_404(GroupInvite, id=invite_id, group_id=group_id)
    if invite.revoked_at is None:
        invite.revoked_at = timezone.now()
        invite.save(update_fields=["revoked_at"])
    return Status(204, None)


@api.get("/invites/pending", response=list[PendingInviteOut], tags=["Invites"])
def list_pending_invites(request: HttpRequest) -> list[PendingInviteOut]:
    """List active email-targeted invitations addressed to the current user."""
    return [serialize_pending_invite(inv) for inv in get_pending_invites_queryset(request.auth)]


@api.get("/invites/{code}/preview", response=InvitePreviewOut, tags=["Invites"])
def preview_invite(request: HttpRequest, code: str) -> InvitePreviewOut:
    """Preview an invitation by code without mutating state."""
    normalized = normalize_invite_code(code)
    if normalized is None:
        raise ApiError(
            404,
            get_error_message("invite_invalid", request=request),
            code="invite_invalid",
        )
    invite = (
        GroupInvite.objects.select_related("group", "created_by").filter(code=normalized).first()
    )
    if invite is None:
        raise ApiError(
            404,
            get_error_message("invite_invalid", request=request),
            code="invite_invalid",
        )
    assert_invite_actionable(
        request,
        invite,
        user=request.auth,
        check_already_member=False,
        require_active_group=True,
    )
    member_count = GroupMembership.objects.filter(group_id=invite.group_id).count()
    already_member = GroupMembership.objects.filter(
        group_id=invite.group_id,
        user=request.auth,
    ).exists()

    return InvitePreviewOut(
        id=invite.id,
        code=invite.code,
        invite_type=InviteType(invite.invite_type),
        group=GroupOut.model_validate(invite.group),
        member_count=member_count,
        assigned_group_role=GroupRole(invite.assigned_group_role),
        assigned_coffee_roles=[CoffeeRole(role) for role in (invite.assigned_coffee_roles or [])],
        status=invite.status,
        expires_at=invite.expires_at,
        invited_by=(
            UserSummaryOut.model_validate(invite.created_by)
            if invite.created_by is not None
            else None
        ),
        already_member=already_member,
    )


@api.post("/invites/{code}/accept", response=MyGroupMembershipOut, tags=["Invites"])
def accept_invite(request: HttpRequest, code: str) -> MyGroupMembershipOut:
    """Atomically accept an invitation, create membership, and switch active_group."""
    normalized = normalize_invite_code(code)
    if normalized is None:
        raise ApiError(
            404,
            get_error_message("invite_invalid", request=request),
            code="invite_invalid",
        )

    user: UserProfile = request.auth
    with transaction.atomic():
        invite = (
            GroupInvite.objects.select_for_update(of=("self",))
            .select_related("group", "created_by")
            .filter(code=normalized)
            .first()
        )
        if invite is None:
            raise ApiError(
                404,
                get_error_message("invite_invalid", request=request),
                code="invite_invalid",
            )
        assert_invite_actionable(
            request,
            invite,
            user=user,
            check_already_member=True,
            require_active_group=True,
        )
        GroupInvite.objects.filter(pk=invite.pk).update(use_count=F("use_count") + 1)
        membership = GroupMembership.objects.create(
            group=invite.group,
            user=user,
            group_role=invite.assigned_group_role,
            coffee_roles=list(invite.assigned_coffee_roles),
            invited_by=invite.created_by,
        )
        user.active_group = invite.group
        user.save(update_fields=["active_group", "updated_at"])
        member_count = GroupMembership.objects.filter(group_id=invite.group_id).count()

    return serialize_my_membership(membership, member_count=member_count)


@api.post("/invites/{invite_id}/decline", response={204: None}, tags=["Invites"])
def decline_invite(request: HttpRequest, invite_id: UUID) -> Status[None]:
    """Decline a targeted email invitation addressed to the authenticated user."""
    user: UserProfile = request.auth
    with transaction.atomic():
        invite = (
            GroupInvite.objects.select_for_update(of=("self",))
            .select_related("group")
            .filter(id=invite_id)
            .first()
        )
        if invite is None:
            raise ApiError(
                404,
                get_error_message("invite_invalid", request=request),
                code="invite_invalid",
            )
        if invite.invite_type != InviteType.EMAIL or invite.invited_email != user.email:
            raise ApiError(
                403,
                get_error_message("invite_email_mismatch", request=request),
                code="invite_email_mismatch",
            )
        assert_invite_actionable(
            request,
            invite,
            user=user,
            check_already_member=False,
            require_active_group=False,
        )
        invite.declined_at = timezone.now()
        invite.save(update_fields=["declined_at"])

    return Status(204, None)


# ---------------------------------------------------------------------------
# Platform Admin Group Operations (/api/v1/admin/groups/*)
# ---------------------------------------------------------------------------


@api.get("/admin/groups", response=list[PlatformGroupSummaryOut], tags=["Platform Admin"])
def admin_list_groups(
    request: HttpRequest,
    is_active: bool | None = None,
) -> list[PlatformGroupSummaryOut]:
    """List all groups on the platform with member/owner counts (Platform Admin only)."""
    require_platform_admin(request)
    queryset = (
        Group.objects.select_related("created_by")
        .annotate(
            member_count=Count("memberships", distinct=True),
            owner_count=Count(
                "memberships",
                filter=Q(memberships__group_role=GroupRole.OWNER),
                distinct=True,
            ),
        )
        .order_by("name", "id")
    )
    if is_active is not None:
        queryset = queryset.filter(is_active=is_active)

    return [
        PlatformGroupSummaryOut(
            id=group.id,
            name=group.name,
            slug=group.slug,
            description=group.description,
            is_active=group.is_active,
            member_count=group.member_count,
            owner_count=group.owner_count,
            created_by=(
                UserSummaryOut.model_validate(group.created_by)
                if group.created_by is not None
                else None
            ),
            created_at=group.created_at,
            updated_at=group.updated_at,
        )
        for group in queryset
    ]


@api.post("/admin/groups/{group_id}/owners", response=GroupMemberOut, tags=["Platform Admin"])
def admin_assign_group_owner(
    request: HttpRequest,
    group_id: UUID,
    payload: AssignGroupOwnerIn,
) -> GroupMemberOut:
    """Create or promote an owner membership for any group (Platform Admin only)."""
    caller = require_platform_admin(request)
    group = get_object_or_404(Group, id=group_id)

    target_user: UserProfile | None
    if payload.user_id is not None and payload.email is not None:
        target_user = UserProfile.objects.filter(id=payload.user_id, email=payload.email).first()
    elif payload.user_id is not None:
        target_user = UserProfile.objects.filter(id=payload.user_id).first()
    else:
        target_user = UserProfile.objects.filter(email=payload.email).first()

    if target_user is None:
        raise ApiError(
            404,
            get_error_message("user_not_found", request=request),
            code="user_not_found",
        )

    with transaction.atomic():
        membership = (
            GroupMembership.objects.select_for_update(of=("self",))
            .select_related("user", "invited_by")
            .filter(group_id=group.id, user=target_user)
            .first()
        )
        if membership is None:
            roles = (
                [role.value for role in payload.coffee_roles]
                if payload.coffee_roles is not None
                else all_coffee_roles()
            )
            membership = GroupMembership.objects.create(
                group=group,
                user=target_user,
                group_role=GroupRole.OWNER,
                coffee_roles=roles,
                invited_by=caller if target_user.id != caller.id else None,
            )
            membership = GroupMembership.objects.select_related("user", "invited_by").get(
                id=membership.id
            )
        else:
            changed_fields: list[str] = []
            if membership.group_role != GroupRole.OWNER:
                membership.group_role = GroupRole.OWNER
                changed_fields.append("group_role")
            if "coffee_roles" in payload.model_fields_set and payload.coffee_roles is not None:
                membership.coffee_roles = [role.value for role in payload.coffee_roles]
                changed_fields.append("coffee_roles")
            if changed_fields:
                membership.save(update_fields=[*changed_fields, "updated_at"])

        if target_user.active_group_id is None:
            target_user.active_group = group
            target_user.save(update_fields=["active_group", "updated_at"])

    return serialize_group_member(membership)


@api.post("/uploads/signed-url", response=SignedUploadOut, tags=["Uploads"])
def create_signed_upload(request: HttpRequest, payload: SignedUploadIn) -> SignedUploadOut:
    """Generate a short-lived signed upload URL for direct Supabase Storage uploads."""
    membership = resolve_active_membership(request, require_active=True)
    require_can_upload_bucket(request, membership, payload.bucket)
    try:
        result = create_signed_upload_url(
            bucket=payload.bucket,
            content_type=payload.content_type,
            filename=payload.filename,
        )
    except StorageServiceError as exc:
        raise HttpError(503, get_error_message("storage_unavailable", request=request)) from exc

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


def _get_group_coffee_or_404(group_id: UUID, coffee_id: UUID) -> CoffeeOfTheWeek:
    return get_object_or_404(
        CoffeeOfTheWeek.objects.select_related("created_by"),
        id=coffee_id,
        group_id=group_id,
    )


def _annotate_brew_rounds(
    queryset: QuerySet[BrewRound],
    *,
    membership: GroupMembership | None = None,
) -> QuerySet[BrewRound]:
    annotated = queryset.annotate(
        total_cups=Coalesce(Sum("tastings__cup_count"), Value(0)),
        tasting_count=Count("tastings", distinct=True),
        average_rating=Avg("tastings__rating"),
    )
    if membership is not None:
        if not membership.group.is_active:
            can_mutate_expr = Value(False, output_field=BooleanField())
        elif is_group_moderator(membership):
            can_mutate_expr = Value(True, output_field=BooleanField())
        elif membership.has_coffee_role(CoffeeRole.COFFEE_BREWER):
            can_mutate_expr = Case(
                When(logged_by_id=membership.user_id, then=Value(True)),
                default=Value(False),
                output_field=BooleanField(),
            )
        else:
            can_mutate_expr = Value(False, output_field=BooleanField())
        annotated = annotated.annotate(
            can_edit=can_mutate_expr,
            can_delete=can_mutate_expr,
        )
    return annotated


def _brew_round_queryset(
    group_id: UUID,
    *,
    membership: GroupMembership | None = None,
) -> QuerySet[BrewRound]:
    return _annotate_brew_rounds(
        BrewRound.objects.select_related("logged_by").filter(group_id=group_id),
        membership=membership,
    )


def _get_group_brew_or_404(
    group_id: UUID,
    brew_id: UUID,
    *,
    with_tastings: bool = False,
    membership: GroupMembership | None = None,
) -> BrewRound:
    queryset = _brew_round_queryset(group_id, membership=membership)
    if with_tastings:
        queryset = queryset.prefetch_related(
            Prefetch(
                "tastings",
                queryset=CupTasting.objects.select_related("taster").order_by("created_at", "id"),
            )
        )
    return get_object_or_404(queryset, id=brew_id)


def _get_group_brew_with_coffee_or_404(group_id: UUID, brew_id: UUID) -> BrewRound:
    return get_object_or_404(
        BrewRound.objects.select_related("coffee", "logged_by"),
        id=brew_id,
        group_id=group_id,
    )


@api.get("/coffees", response=list[CoffeeOut], tags=["Coffees"])
def list_coffees(request: HttpRequest, is_active: bool | None = None) -> QuerySet[CoffeeOfTheWeek]:
    """List coffees for the authenticated user's active group."""
    membership = resolve_active_membership(request, require_active=False)
    queryset = CoffeeOfTheWeek.objects.select_related("created_by").filter(
        group_id=membership.group_id
    )
    if is_active is not None:
        queryset = queryset.filter(is_active=is_active)
    return queryset.order_by("-roast_date", "-created_at")


@api.post("/coffees", response={201: CoffeeOut}, tags=["Coffees"])
def create_coffee(request: HttpRequest, payload: CoffeeIn) -> Status[CoffeeOfTheWeek]:
    """Create a new Coffee of the Week entry in the authenticated user's active group."""
    membership = resolve_active_membership(request, require_active=True)
    require_coffee_role(request, membership, CoffeeRole.COFFEE_DEALER)
    coffee = CoffeeOfTheWeek.objects.create(
        group=membership.group,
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
    grind_size: GrindSizeQuery = None,
    from_date: date | None = None,
    to_date: date | None = None,
) -> CoffeeDetailOut:
    """Retrieve a coffee's details, filter facets, and user-participated brew rounds."""
    membership = resolve_active_membership(request, require_active=False)
    coffee = _get_group_coffee_or_404(membership.group_id, coffee_id)
    brew_count = coffee.brew_rounds.count()

    normalized_search = _normalize_query_text(search)
    normalized_method = _normalize_query_text(method_name)

    tasted_by_user = CupTasting.objects.filter(
        brew_round_id=OuterRef("pk"),
        taster=request.auth,
    )
    base_participated = BrewRound.objects.filter(
        coffee=coffee,
        group_id=membership.group_id,
    ).filter(Q(logged_by=request.auth) | Exists(tasted_by_user))
    available_methods = sorted(base_participated.values_list("method_name", flat=True).distinct())
    available_grind_sizes = sorted(
        base_participated.values_list("grind_size", flat=True).distinct()
    )
    date_bounds = base_participated.aggregate(
        min_date=Min("brew_date"),
        max_date=Max("brew_date"),
    )

    filtered = base_participated
    if normalized_search is not None:
        matching_tastings = CupTasting.objects.filter(
            brew_round_id=OuterRef("pk"),
        ).filter(
            Q(flavor_notes__icontains=normalized_search) | Q(comments__icontains=normalized_search)
        )
        filtered = filtered.filter(
            Q(method_name__icontains=normalized_search)
            | Q(drink_preparation__icontains=normalized_search)
            | Exists(matching_tastings)
        )
    if normalized_method is not None:
        filtered = filtered.filter(method_name__iexact=normalized_method)
    if grind_size is not None:
        filtered = filtered.filter(grind_size=grind_size)
    if from_date is not None:
        filtered = filtered.filter(brew_date__gte=from_date)
    if to_date is not None:
        filtered = filtered.filter(brew_date__lte=to_date)

    annotated_filtered = _annotate_brew_rounds(
        filtered.select_related("logged_by"),
        membership=membership,
    ).order_by("-brew_date", "-created_at")
    participated_brews = [BrewRoundOut.model_validate(brew) for brew in annotated_filtered]
    can_edit_coffee = can_mutate_coffee(membership, coffee)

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
        can_edit=can_edit_coffee,
        can_delete=(can_edit_coffee and brew_count == 0),
        filters=CoffeeFiltersOut(
            applied=CoffeeFiltersAppliedOut(
                search=normalized_search,
                method_name=normalized_method,
                grind_size=grind_size,
                from_date=from_date,
                to_date=to_date,
            ),
            available_methods=available_methods,
            available_grind_sizes=[GrindSize(size) for size in available_grind_sizes],
            date_range=CoffeeDateRangeOut(
                min_date=date_bounds["min_date"],
                max_date=date_bounds["max_date"],
            ),
        ),
        participated_brews=participated_brews,
    )


@api.patch("/coffees/{coffee_id}", response=CoffeeOut, tags=["Coffees"])
def update_coffee(request: HttpRequest, coffee_id: UUID, payload: CoffeePatchIn) -> CoffeeOfTheWeek:
    """Partially update a coffee entry (moderator or creator with coffee_dealer)."""
    membership = resolve_active_membership(request, require_active=True)
    coffee = _get_group_coffee_or_404(membership.group_id, coffee_id)
    require_can_mutate_coffee(request, membership, coffee, action="update")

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
    """Delete a coffee entry (moderator or creator with coffee_dealer; 409 if brews exist)."""
    membership = resolve_active_membership(request, require_active=True)
    coffee = _get_group_coffee_or_404(membership.group_id, coffee_id)
    require_can_mutate_coffee(request, membership, coffee, action="delete")

    try:
        coffee.delete()
    except ProtectedError as exc:
        raise ApiError(
            409,
            get_error_message("coffee_delete_conflict", request=request),
            code="coffee_delete_conflict",
        ) from exc

    return Status(204, None)


@api.get("/brews", response=list[BrewRoundOut], tags=["Brews"])
def list_brews(
    request: HttpRequest,
    coffee_id: UUID | None = None,
    brew_date: date | None = None,
    with_milk_or_other: bool | None = None,
) -> QuerySet[BrewRound]:
    """List brewing rounds for the authenticated user's active group."""
    membership = resolve_active_membership(request, require_active=False)
    queryset = _brew_round_queryset(membership.group_id, membership=membership)
    if coffee_id is not None:
        queryset = queryset.filter(coffee_id=coffee_id)
    if brew_date is not None:
        queryset = queryset.filter(brew_date=brew_date)
    if with_milk_or_other is not None:
        queryset = queryset.filter(with_milk_or_other=with_milk_or_other)
    return queryset.order_by("-brew_date", "-created_at")


@api.post("/brews", response={201: BrewRoundOut}, tags=["Brews"])
def create_brew(request: HttpRequest, payload: BrewRoundIn) -> Status[BrewRound]:
    """Log a new brewing round for a coffee in the authenticated user's active group."""
    membership = resolve_active_membership(request, require_active=True)
    require_coffee_role(request, membership, CoffeeRole.COFFEE_BREWER)
    coffee = _get_group_coffee_or_404(membership.group_id, payload.coffee_id)
    brew_round = BrewRound.objects.create(
        group=coffee.group,
        coffee=coffee,
        brew_date=payload.brew_date,
        method_name=payload.method_name,
        with_milk_or_other=payload.with_milk_or_other,
        drink_preparation=payload.drink_preparation,
        milk_type=payload.milk_type,
        grind_size=payload.grind_size,
        dose_grams=payload.dose_grams,
        yield_grams=payload.yield_grams,
        brew_image_path=payload.brew_image_path,
        logged_by=request.auth,
    )
    can_mutate = can_mutate_brew(membership, brew_round)
    brew_round.can_edit = can_mutate
    brew_round.can_delete = can_mutate
    return Status(201, brew_round)


@api.get("/brews/{brew_id}", response=BrewRoundDetailOut, tags=["Brews"])
def get_brew_detail(request: HttpRequest, brew_id: UUID) -> BrewRound:
    """Retrieve a single brewing round and its tasting entries."""
    membership = resolve_active_membership(request, require_active=False)
    return _get_group_brew_or_404(
        membership.group_id,
        brew_id,
        with_tastings=True,
        membership=membership,
    )


@api.patch("/brews/{brew_id}", response=BrewRoundOut, tags=["Brews"])
def update_brew(request: HttpRequest, brew_id: UUID, payload: BrewRoundPatchIn) -> BrewRound:
    """Partially update a brewing round (moderator or logger with coffee_brewer)."""
    membership = resolve_active_membership(request, require_active=True)
    brew_round = _get_group_brew_or_404(
        membership.group_id,
        brew_id,
        membership=membership,
    )
    require_can_mutate_brew(request, membership, brew_round, action="update")

    target_with_milk = (
        payload.with_milk_or_other
        if "with_milk_or_other" in payload.model_fields_set
        and payload.with_milk_or_other is not None
        else brew_round.with_milk_or_other
    )
    explicit_drink_prep_set = (
        "drink_preparation" in payload.model_fields_set and payload.drink_preparation is not None
    )
    explicit_milk_type_set = (
        "milk_type" in payload.model_fields_set and payload.milk_type is not None
    )
    if not target_with_milk and (explicit_drink_prep_set or explicit_milk_type_set):
        raise HttpError(422, get_error_message("brew_milk_fields_not_allowed", request=request))

    target_drink_prep = (
        None
        if not target_with_milk
        else (
            payload.drink_preparation
            if "drink_preparation" in payload.model_fields_set
            else brew_round.drink_preparation
        )
    )
    target_milk_type = (
        None
        if not target_with_milk
        else (
            payload.milk_type if "milk_type" in payload.model_fields_set else brew_round.milk_type
        )
    )
    if target_with_milk and not target_drink_prep:
        raise HttpError(
            422,
            get_error_message("brew_drink_preparation_required", request=request),
        )

    changed_fields: list[str] = []
    if "coffee_id" in payload.model_fields_set and payload.coffee_id is not None:
        coffee = _get_group_coffee_or_404(membership.group_id, payload.coffee_id)
        brew_round.coffee = coffee
        changed_fields.append("coffee")

    updatable_fields = (
        "brew_date",
        "method_name",
        "grind_size",
        "dose_grams",
        "yield_grams",
        "brew_image_path",
    )
    for field_name in updatable_fields:
        if field_name in payload.model_fields_set:
            setattr(brew_round, field_name, getattr(payload, field_name))
            changed_fields.append(field_name)

    if (
        "with_milk_or_other" in payload.model_fields_set
        or "drink_preparation" in payload.model_fields_set
        or "milk_type" in payload.model_fields_set
    ):
        brew_round.with_milk_or_other = target_with_milk
        brew_round.drink_preparation = target_drink_prep
        brew_round.milk_type = target_milk_type
        changed_fields.extend(["with_milk_or_other", "drink_preparation", "milk_type"])

    if changed_fields:
        brew_round.save(update_fields=[*dict.fromkeys(changed_fields), "updated_at"])

    return brew_round


@api.delete("/brews/{brew_id}", response={204: None}, tags=["Brews"])
def delete_brew(request: HttpRequest, brew_id: UUID) -> Status[None]:
    """Delete a brewing round (moderator or logger with coffee_brewer)."""
    membership = resolve_active_membership(request, require_active=True)
    brew_round = _get_group_brew_or_404(membership.group_id, brew_id)
    require_can_mutate_brew(request, membership, brew_round, action="delete")

    brew_round.delete()
    return Status(204, None)


@api.put("/brews/{brew_id}/tastings/me", response=CupTastingOut, tags=["Tastings"])
def upsert_my_tasting(
    request: HttpRequest,
    brew_id: UUID,
    payload: CupTastingUpsertIn,
) -> CupTasting:
    """Create or update the authenticated user's combined tasting for a brew round."""
    membership = resolve_active_membership(request, require_active=True)
    require_coffee_role(request, membership, CoffeeRole.COFFEE_TASTER)
    brew_round = _get_group_brew_or_404(membership.group_id, brew_id)
    tasting, _ = CupTasting.objects.update_or_create(
        brew_round=brew_round,
        taster=request.auth,
        defaults={
            "group_id": brew_round.group_id,
            "cup_count": payload.cup_count,
            "rating": payload.rating,
            "flavor_notes": payload.flavor_notes,
            "comments": payload.comments,
        },
    )
    return tasting


@api.delete("/brews/{brew_id}/tastings/me", response={204: None}, tags=["Tastings"])
def delete_my_tasting(request: HttpRequest, brew_id: UUID) -> Status[None]:
    """Delete the authenticated user's tasting entry for a brew round."""
    membership = resolve_active_membership(request, require_active=True)
    require_coffee_role(request, membership, CoffeeRole.COFFEE_TASTER)
    brew_round = _get_group_brew_or_404(membership.group_id, brew_id)
    tasting = get_object_or_404(
        CupTasting,
        brew_round=brew_round,
        taster=request.auth,
    )
    tasting.delete()
    return Status(204, None)


@api.delete("/brews/{brew_id}/tastings/{tasting_id}", response={204: None}, tags=["Tastings"])
def moderate_delete_tasting(
    request: HttpRequest,
    brew_id: UUID,
    tasting_id: UUID,
) -> Status[None]:
    """Delete any tasting entry in a brew round (Owner or Admin moderation)."""
    membership = resolve_active_membership(request, require_active=True)
    require_group_role(request, membership, (GroupRole.OWNER, GroupRole.ADMIN))
    brew_round = _get_group_brew_or_404(membership.group_id, brew_id)
    tasting = get_object_or_404(
        CupTasting,
        id=tasting_id,
        brew_round=brew_round,
        group_id=membership.group_id,
    )
    tasting.delete()
    return Status(204, None)


@api.get(
    "/brews/{brew_id}/tastings/agent/questions",
    response=TastingAgentQuestionsOut,
    tags=["Tastings"],
)
def get_guided_tasting_questions(
    request: HttpRequest,
    brew_id: UUID,
) -> TastingAgentQuestionsOut:
    """Read UserProfile.knowledge_level (0-5) via Google ADK and return 3 adaptive questions."""
    membership = resolve_active_membership(request, require_active=False)
    require_coffee_role(request, membership, CoffeeRole.COFFEE_TASTER)
    brew_round = _get_group_brew_with_coffee_or_404(membership.group_id, brew_id)
    active_lang = resolve_request_language(request)
    context = build_taster_brew_context(
        user=request.auth,
        brew_round=brew_round,
        language=active_lang,
    )
    try:
        return generate_tasting_questions(context)
    except TastingAgentError as exc:
        raise HttpError(
            503,
            get_error_message("tasting_agent_unavailable", request=request),
        ) from exc


@api.post(
    "/brews/{brew_id}/tastings/agent/submit",
    response=CupTastingOut,
    tags=["Tastings"],
)
def submit_guided_tasting(
    request: HttpRequest,
    brew_id: UUID,
    payload: TastingAgentSubmitIn,
) -> CupTasting:
    """Format tasting answers via Google ADK, validate via Pydantic, and upsert to database."""
    membership = resolve_active_membership(request, require_active=True)
    require_coffee_role(request, membership, CoffeeRole.COFFEE_TASTER)
    brew_round = _get_group_brew_with_coffee_or_404(membership.group_id, brew_id)
    active_lang = resolve_request_language(request)
    context = build_taster_brew_context(
        user=request.auth,
        brew_round=brew_round,
        language=active_lang,
    )
    try:
        validated_tasting = format_tasting_submission(context, payload)
    except TastingAgentValidationError as exc:
        raise HttpError(
            422,
            get_error_message("tasting_agent_validation_failed", request=request),
        ) from exc
    except TastingAgentError as exc:
        raise HttpError(
            503,
            get_error_message("tasting_agent_unavailable", request=request),
        ) from exc

    tasting, _ = CupTasting.objects.update_or_create(
        brew_round=brew_round,
        taster=request.auth,
        defaults={
            "group_id": brew_round.group_id,
            "cup_count": validated_tasting.cup_count,
            "rating": validated_tasting.rating,
            "flavor_notes": validated_tasting.flavor_notes,
            "comments": validated_tasting.comments,
        },
    )
    return tasting


@api.get("/summary", response=GroupSummaryOut, tags=["Summary"])
def get_group_summary(
    request: HttpRequest,
    from_date: date | None = None,
    to_date: date | None = None,
) -> GroupSummaryOut:
    """Return group-wide coffee consumption analytics across an optional brew_date window."""
    membership = resolve_active_membership(request, require_active=False)
    group_id = membership.group_id

    brews_qs = BrewRound.objects.filter(group_id=group_id)
    tastings_qs = CupTasting.objects.filter(group_id=group_id, brew_round__group_id=group_id)

    if from_date is not None:
        brews_qs = brews_qs.filter(brew_date__gte=from_date)
        tastings_qs = tastings_qs.filter(brew_round__brew_date__gte=from_date)
    if to_date is not None:
        brews_qs = brews_qs.filter(brew_date__lte=to_date)
        tastings_qs = tastings_qs.filter(brew_round__brew_date__lte=to_date)

    user_rows = (
        tastings_qs.values("taster_id", "taster__display_name", "taster__avatar_url")
        .annotate(
            total_cups=Coalesce(Sum("cup_count"), Value(0)),
            tasting_count=Count("id"),
        )
        .order_by("-total_cups", "-tasting_count", "taster__display_name", "taster_id")
    )
    cups_per_user = [
        UserCupSummaryOut(
            user=UserSummaryOut(
                id=row["taster_id"],
                display_name=row["taster__display_name"],
                avatar_url=row["taster__avatar_url"],
            ),
            total_cups=row["total_cups"],
            tasting_count=row["tasting_count"],
        )
        for row in user_rows
    ]

    method_rows = (
        brews_qs.values("method_name")
        .annotate(
            brew_count=Count("id", distinct=True),
            total_cups=Coalesce(Sum("tastings__cup_count"), Value(0)),
        )
        .order_by("-brew_count", "-total_cups", "method_name")
    )
    favorite_methods = [
        MethodSummaryOut(
            method_name=row["method_name"],
            brew_count=row["brew_count"],
            total_cups=row["total_cups"],
        )
        for row in method_rows
    ]

    coffee_rows = (
        brews_qs.values(
            "coffee_id",
            "coffee__origin",
            "coffee__roaster",
            "coffee__varietal_or_process",
            "coffee__roast_date",
            "coffee__bag_image_path",
            "coffee__is_active",
        )
        .annotate(
            brew_count=Count("id", distinct=True),
            tasting_count=Count("tastings__id", distinct=True),
            total_cups=Coalesce(Sum("tastings__cup_count"), Value(0)),
            average_rating=Avg("tastings__rating"),
        )
        .filter(tasting_count__gt=0)
        .order_by(
            "-average_rating",
            "-total_cups",
            "-brew_count",
            "coffee__roaster",
            "coffee__origin",
            "coffee_id",
        )
    )
    top_rated_coffees = [
        TopRatedCoffeeOut(
            coffee_id=row["coffee_id"],
            origin=row["coffee__origin"],
            roaster=row["coffee__roaster"],
            varietal_or_process=row["coffee__varietal_or_process"],
            roast_date=row["coffee__roast_date"],
            bag_image_path=row["coffee__bag_image_path"],
            is_active=row["coffee__is_active"],
            brew_count=row["brew_count"],
            tasting_count=row["tasting_count"],
            total_cups=row["total_cups"],
            average_rating=float(row["average_rating"]),
        )
        for row in coffee_rows
    ]

    return GroupSummaryOut(
        group_id=group_id,
        from_date=from_date,
        to_date=to_date,
        total_brews=sum(item.brew_count for item in favorite_methods),
        total_cups=sum(item.total_cups for item in cups_per_user),
        total_tastings=sum(item.tasting_count for item in cups_per_user),
        cups_per_user=cups_per_user,
        favorite_methods=favorite_methods,
        top_rated_coffees=top_rated_coffees,
    )
