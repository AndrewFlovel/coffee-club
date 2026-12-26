"""Tests for Phase 13 multi-group migrations, invite codes, active group context, and CLI."""

from datetime import date, timedelta
from decimal import Decimal
from io import StringIO
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone

from coffee.models import (
    DEFAULT_GROUP_SLUG,
    INVITE_CODE_ALPHABET,
    BrewRound,
    CoffeeOfTheWeek,
    GrindSize,
    Group,
    GroupMembership,
    GroupRole,
    UserProfile,
    all_coffee_roles,
)
from coffee.services.groups import (
    fallback_active_group,
    generate_invite_code,
    generate_unique_invite_code,
    normalize_invite_code,
)


@pytest.mark.django_db(transaction=True)
def test_migrations_0009_and_0010_forward_and_reverse_preserve_v1_users():
    migrate_from = [("coffee", "0008_brewround_milk_or_other")]
    migrate_to = [("coffee", "0010_backfill_group_memberships")]

    executor = MigrationExecutor(connection)
    executor.migrate(migrate_from)
    try:
        old_apps = executor.loader.project_state(migrate_from).apps
        OldGroup = old_apps.get_model("coffee", "Group")
        OldUserProfile = old_apps.get_model("coffee", "UserProfile")

        seeded = OldGroup.objects.get(slug=DEFAULT_GROUP_SLUG)
        v1_user = OldUserProfile.objects.create(
            firebase_uid="uid-v1-migrated",
            email="v1.migrated@example.com",
            display_name="V1 Migrated",
            default_group=seeded,
        )
        v1_user_id = v1_user.id
        seeded_id = seeded.id

        # Migrate forward to 0010
        executor = MigrationExecutor(connection)
        executor.migrate(migrate_to)
        new_apps = executor.loader.project_state(migrate_to).apps
        NewUserProfile = new_apps.get_model("coffee", "UserProfile")
        NewGroupMembership = new_apps.get_model("coffee", "GroupMembership")

        migrated_user = NewUserProfile.objects.get(id=v1_user_id)
        assert migrated_user.active_group_id == seeded_id
        assert migrated_user.is_platform_admin is False

        memberships = list(NewGroupMembership.objects.filter(user_id=v1_user_id))
        assert len(memberships) == 1
        assert memberships[0].group_id == seeded_id
        assert memberships[0].group_role == "member"
        assert memberships[0].coffee_roles == all_coffee_roles()

        # Verify rollback 0010 -> 0009 removes auto-backfilled rows
        executor = MigrationExecutor(connection)
        executor.migrate([("coffee", "0009_v2_groups_memberships_invites")])
        mid_apps = executor.loader.project_state(
            [("coffee", "0009_v2_groups_memberships_invites")]
        ).apps
        MidGroupMembership = mid_apps.get_model("coffee", "GroupMembership")
        assert MidGroupMembership.objects.filter(user_id=v1_user_id).count() == 0

        # Verify full rollback 0009 -> 0008 preserves default_group FK
        executor = MigrationExecutor(connection)
        executor.migrate(migrate_from)
        restored_apps = executor.loader.project_state(migrate_from).apps
        RestoredUserProfile = restored_apps.get_model("coffee", "UserProfile")
        restored_user = RestoredUserProfile.objects.get(id=v1_user_id)
        assert restored_user.default_group_id == seeded_id
    finally:
        # Always leave database migrated to head for subsequent tests
        executor = MigrationExecutor(connection)
        executor.migrate(migrate_to)


def test_generate_and_normalize_invite_code():
    ambiguous = {"0", "O", "1", "I"}
    assert set(INVITE_CODE_ALPHABET).isdisjoint(ambiguous)

    for _ in range(25):
        code = generate_invite_code()
        assert len(code) == 14
        parts = code.split("-")
        assert [len(part) for part in parts] == [4, 4, 4]
        raw = "".join(parts)
        assert all(ch in INVITE_CODE_ALPHABET for ch in raw)
        assert normalize_invite_code(code) == code

    assert normalize_invite_code("  k7m2 p9qa 4r8x ") == "K7M2-P9QA-4R8X"
    assert normalize_invite_code("k7m2-p9qa-4r8x") == "K7M2-P9QA-4R8X"
    assert normalize_invite_code("k7m2p9qa4r8x") == "K7M2-P9QA-4R8X"

    for bad_code in ("", "SHORT", "K7M2-P9QA-4R8X-EXTRA", "K7M2-0000-4R8X", "K7M2-OOOO-4R8X"):
        assert normalize_invite_code(bad_code) is None
    assert normalize_invite_code(None) is None  # type: ignore[arg-type]


@pytest.mark.django_db
def test_generate_unique_invite_code_retries_on_collision(default_group):
    from coffee.models import GroupInvite

    existing = GroupInvite.objects.create(group=default_group, code="K7M2-P9QA-4R8X")
    with patch(
        "coffee.services.groups.generate_invite_code",
        side_effect=[existing.code, "ABCD-EFGH-JKLM"],
    ):
        assert generate_unique_invite_code(max_attempts=3) == "ABCD-EFGH-JKLM"

    with patch(
        "coffee.services.groups.generate_invite_code",
        return_value=existing.code,
    ):
        with pytest.raises(RuntimeError, match="unique invite code"):
            generate_unique_invite_code(max_attempts=2)


@pytest.mark.django_db
def test_new_verified_user_gets_no_active_group_and_domain_routes_return_403(
    client, auth_headers_factory
):
    headers = auth_headers_factory(
        uid="uid-no-group",
        email="nogroup@example.com",
        name="No Group User",
    )

    me_res = client.get("/api/v1/me", **headers)
    assert me_res.status_code == 200
    assert me_res.json()["active_group"] is None
    assert me_res.json()["is_platform_admin"] is False

    for method, path, body in (
        ("get", "/api/v1/coffees", None),
        ("get", "/api/v1/brews", None),
        ("get", "/api/v1/summary", None),
        (
            "post",
            "/api/v1/uploads/signed-url",
            {"bucket": "coffee-bags", "filename": "bag.jpg", "content_type": "image/jpeg"},
        ),
    ):
        kwargs = dict(headers)
        if body is not None:
            kwargs["data"] = body
            kwargs["content_type"] = "application/json"
        res = getattr(client, method)(path, **kwargs)
        assert res.status_code == 403, f"Expected 403 for {method.upper()} {path}"
        assert res.json()["code"] == "no_active_group"


@pytest.mark.django_db
def test_x_group_id_header_switches_scope_and_validates_membership(
    client, auth_headers_factory
):
    group_a = Group.objects.create(name="Group A", slug="group-a")
    group_b = Group.objects.create(name="Group B", slug="group-b")
    group_c = Group.objects.create(name="Group C", slug="group-c")

    user_headers = auth_headers_factory(
        uid="uid-multi-group",
        email="multi@example.com",
        name="Multi User",
        group=group_a,
    )
    user = UserProfile.objects.get(firebase_uid="uid-multi-group")
    GroupMembership.objects.create(
        group=group_b,
        user=user,
        group_role=GroupRole.MEMBER,
        coffee_roles=all_coffee_roles(),
    )

    coffee_a = CoffeeOfTheWeek.objects.create(
        group=group_a,
        origin="Huila",
        roaster="Roaster A",
        varietal_or_process="Washed",
        roast_date=date(2026, 12, 10),
        created_by=user,
    )
    coffee_b = CoffeeOfTheWeek.objects.create(
        group=group_b,
        origin="Nyeri",
        roaster="Roaster B",
        varietal_or_process="SL28",
        roast_date=date(2026, 12, 11),
        created_by=user,
    )

    # Default uses active_group (Group A)
    res_a = client.get("/api/v1/coffees", **user_headers)
    assert res_a.status_code == 200
    assert [row["id"] for row in res_a.json()] == [str(coffee_a.id)]

    # X-Group-Id overrides to Group B
    res_b = client.get("/api/v1/coffees", HTTP_X_GROUP_ID=str(group_b.id), **user_headers)
    assert res_b.status_code == 200
    assert [row["id"] for row in res_b.json()] == [str(coffee_b.id)]

    # Works even when active_group is None
    user.active_group = None
    user.save(update_fields=["active_group", "updated_at"])
    res_b_no_active = client.get(
        "/api/v1/coffees", HTTP_X_GROUP_ID=str(group_b.id), **user_headers
    )
    assert res_b_no_active.status_code == 200
    assert [row["id"] for row in res_b_no_active.json()] == [str(coffee_b.id)]

    # Non-member group AND non-existent UUID both return 403 group_membership_required
    for forbidden_id in (str(group_c.id), str(uuid4())):
        res_forbidden = client.get("/api/v1/coffees", HTTP_X_GROUP_ID=forbidden_id, **user_headers)
        assert res_forbidden.status_code == 403
        assert res_forbidden.json()["code"] == "group_membership_required"

    # Malformed UUID returns 422 invalid_group_id (es default and en)
    res_bad_es = client.get("/api/v1/coffees", HTTP_X_GROUP_ID="not-a-uuid", **user_headers)
    assert res_bad_es.status_code == 422
    assert res_bad_es.json()["code"] == "invalid_group_id"

    res_bad_en = client.get(
        "/api/v1/coffees",
        HTTP_X_GROUP_ID="not-a-uuid",
        HTTP_ACCEPT_LANGUAGE="en",
        **user_headers,
    )
    assert res_bad_en.status_code == 422
    assert res_bad_en.json() == {
        "detail": "The X-Group-Id header must be a valid UUID.",
        "code": "invalid_group_id",
    }


@pytest.mark.django_db
def test_stale_active_group_without_membership_triggers_fallback_and_403(
    client, auth_headers_factory
):
    stale_group = Group.objects.create(name="Stale", slug="stale")
    other_group = Group.objects.create(name="Other", slug="other")

    headers = auth_headers_factory(uid="uid-stale", email="stale@example.com", name="Stale")
    user = UserProfile.objects.create(
        firebase_uid="uid-stale",
        email="stale@example.com",
        display_name="Stale",
        active_group=stale_group,
    )
    GroupMembership.objects.create(
        group=other_group,
        user=user,
        group_role=GroupRole.MEMBER,
        coffee_roles=all_coffee_roles(),
    )

    res = client.get("/api/v1/coffees", **headers)
    assert res.status_code == 403
    assert res.json()["code"] == "no_active_group"

    user.refresh_from_db()
    assert user.active_group_id == other_group.id


@pytest.mark.django_db
def test_archived_group_allows_reads_and_blocks_mutations(client, auth_headers_factory):
    archived_group = Group.objects.create(
        name="Archived Club",
        slug="archived-club",
        is_active=False,
    )
    headers = auth_headers_factory(
        uid="uid-archived",
        email="archived@example.com",
        name="Archived User",
        group=archived_group,
    )
    user = UserProfile.objects.get(firebase_uid="uid-archived")
    coffee = CoffeeOfTheWeek.objects.create(
        group=archived_group,
        origin="Antigua",
        roaster="Local Roaster",
        varietal_or_process="Bourbon",
        roast_date=date(2026, 12, 1),
        created_by=user,
    )
    brew = BrewRound.objects.create(
        coffee=coffee,
        brew_date=date(2026, 12, 2),
        method_name="V60",
        grind_size=GrindSize.MEDIUM_FINE,
        dose_grams=Decimal("15.00"),
        yield_grams=Decimal("240.00"),
        logged_by=user,
    )

    # Reads succeed
    assert client.get("/api/v1/coffees", **headers).status_code == 200
    assert client.get(f"/api/v1/coffees/{coffee.id}", **headers).status_code == 200
    assert client.get("/api/v1/brews", **headers).status_code == 200
    assert client.get(f"/api/v1/brews/{brew.id}", **headers).status_code == 200
    assert client.get("/api/v1/summary", **headers).status_code == 200

    # Mutations are rejected with 403 group_archived
    mutations = [
        (
            "post",
            "/api/v1/coffees",
            {
                "origin": "Huila",
                "roaster": "Roaster",
                "varietal_or_process": "Washed",
                "roast_date": "2026-12-10",
            },
        ),
        (
            "post",
            "/api/v1/brews",
            {
                "coffee_id": str(coffee.id),
                "brew_date": "2026-12-10",
                "method_name": "V60",
                "grind_size": "medium_fine",
                "dose_grams": 15.0,
                "yield_grams": 240.0,
            },
        ),
        (
            "put",
            f"/api/v1/brews/{brew.id}/tastings/me",
            {"cup_count": 1, "rating": 5, "flavor_notes": ["cocoa"], "comments": "nice"},
        ),
        (
            "post",
            "/api/v1/uploads/signed-url",
            {"bucket": "coffee-bags", "filename": "bag.jpg", "content_type": "image/jpeg"},
        ),
    ]
    for method, path, payload in mutations:
        res = getattr(client, method)(
            path,
            data=payload,
            content_type="application/json",
            **headers,
        )
        assert res.status_code == 403, f"Expected 403 for {method.upper()} {path}"
        assert res.json()["code"] == "group_archived"


@pytest.mark.django_db
def test_fallback_active_group_prefers_active_then_archived_then_none():
    user = UserProfile.objects.create(
        firebase_uid="uid-fallback",
        email="fallback@example.com",
        display_name="Fallback User",
    )
    archived = Group.objects.create(name="Archived", slug="archived", is_active=False)
    active_early = Group.objects.create(name="Active Early", slug="active-early", is_active=True)
    active_late = Group.objects.create(name="Active Late", slug="active-late", is_active=True)

    now = timezone.now()
    m_arch = GroupMembership.objects.create(group=archived, user=user)
    m_early = GroupMembership.objects.create(group=active_early, user=user)
    m_late = GroupMembership.objects.create(group=active_late, user=user)
    GroupMembership.objects.filter(id=m_arch.id).update(joined_at=now - timedelta(days=3))
    GroupMembership.objects.filter(id=m_early.id).update(joined_at=now - timedelta(days=2))
    GroupMembership.objects.filter(id=m_late.id).update(joined_at=now - timedelta(days=1))

    assert fallback_active_group(user) == active_early
    user.refresh_from_db()
    assert user.active_group_id == active_early.id

    # If both active groups are removed, fall back to archived group
    m_early.delete()
    m_late.delete()
    assert fallback_active_group(user) == archived
    user.refresh_from_db()
    assert user.active_group_id == archived.id

    # If no memberships remain, active_group becomes None
    m_arch.delete()
    assert fallback_active_group(user) is None
    user.refresh_from_db()
    assert user.active_group_id is None


@pytest.mark.django_db
def test_manage_roles_cli_command(default_group):
    user = UserProfile.objects.create(
        firebase_uid="uid-cli",
        email="cli.user@example.com",
        display_name="CLI User",
    )

    out = StringIO()
    call_command(
        "manage_roles",
        "--email",
        "CLI.USER@example.com",
        "--platform-admin",
        "--group-slug",
        default_group.slug,
        "--group-role",
        "owner",
        stdout=out,
    )
    user.refresh_from_db()
    assert user.is_platform_admin is True
    assert user.active_group_id == default_group.id

    membership = GroupMembership.objects.get(group=default_group, user=user)
    assert membership.group_role == GroupRole.OWNER
    assert membership.coffee_roles == all_coffee_roles()

    # Revoke platform admin and update coffee roles explicitly
    call_command(
        "manage_roles",
        "--email",
        user.email,
        "--revoke-platform-admin",
        "--group-slug",
        default_group.slug,
        "--coffee-roles",
        "coffee_taster,coffee_brewer",
        stdout=StringIO(),
    )
    user.refresh_from_db()
    membership.refresh_from_db()
    assert user.is_platform_admin is False
    assert membership.group_role == GroupRole.OWNER
    assert membership.coffee_roles == ["coffee_brewer", "coffee_taster"]

    # Clear all coffee roles with empty string
    call_command(
        "manage_roles",
        "--email",
        user.email,
        "--group-slug",
        default_group.slug,
        "--coffee-roles",
        "",
        stdout=StringIO(),
    )
    membership.refresh_from_db()
    assert membership.coffee_roles == []

    # Validation / error cases
    with pytest.raises(CommandError, match="No action specified"):
        call_command("manage_roles", "--email", user.email)

    with pytest.raises(CommandError, match="--group-slug is required"):
        call_command("manage_roles", "--email", user.email, "--group-role", "admin")

    with pytest.raises(CommandError, match="Specify --group-role and/or --coffee-roles"):
        call_command("manage_roles", "--email", user.email, "--group-slug", default_group.slug)

    with pytest.raises(CommandError, match="Invalid coffee roles"):
        call_command(
            "manage_roles",
            "--email",
            user.email,
            "--group-slug",
            default_group.slug,
            "--coffee-roles",
            "coffee_wizard",
        )

    with pytest.raises(CommandError, match="UserProfile not found"):
        call_command("manage_roles", "--email", "missing@example.com", "--platform-admin")

    with pytest.raises(CommandError, match="Group not found"):
        call_command(
            "manage_roles",
            "--email",
            user.email,
            "--group-slug",
            "does-not-exist",
            "--group-role",
            "member",
        )


# ---------------------------------------------------------------------------
# Phase 14 — Group Management & Platform Admin API Tests
# ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_list_my_groups_empty_and_multi_group_ordering(client, auth_headers_factory):
    new_headers = auth_headers_factory(uid="uid-empty-grp", email="empty@example.com")
    empty_res = client.get("/api/v1/groups", **new_headers)
    assert empty_res.status_code == 200
    assert empty_res.json() == []

    group_1 = Group.objects.create(name="First Club", slug="first-club")
    group_2 = Group.objects.create(name="Second Club", slug="second-club")
    multi_headers = auth_headers_factory(
        uid="uid-member-grp",
        email="member.grp@example.com",
        group=group_1,
        group_role=GroupRole.OWNER,
        coffee_roles=["coffee_dealer"],
    )
    user = UserProfile.objects.get(firebase_uid="uid-member-grp")
    other = UserProfile.objects.create(
        firebase_uid="uid-other-grp",
        email="other.grp@example.com",
        display_name="Other Member",
    )
    GroupMembership.objects.create(group=group_1, user=other, group_role=GroupRole.MEMBER)
    GroupMembership.objects.create(
        group=group_2,
        user=user,
        group_role=GroupRole.ADMIN,
        coffee_roles=["coffee_taster"],
    )

    res = client.get("/api/v1/groups", **multi_headers)
    assert res.status_code == 200
    rows = res.json()
    assert [row["group_id"] for row in rows] == [str(group_1.id), str(group_2.id)]
    assert rows[0]["group_role"] == "owner"
    assert rows[0]["coffee_roles"] == ["coffee_dealer"]
    assert rows[0]["member_count"] == 2
    assert rows[1]["group_role"] == "admin"
    assert rows[1]["coffee_roles"] == ["coffee_taster"]
    assert rows[1]["member_count"] == 1


@pytest.mark.django_db
def test_create_group_requires_platform_admin_and_handles_owner_and_slug(
    client, auth_headers_factory
):
    regular_headers = auth_headers_factory(uid="uid-reg-pa", email="reg@example.com")
    denied = client.post(
        "/api/v1/groups",
        data={"name": "Unauthorized Club"},
        content_type="application/json",
        **regular_headers,
    )
    assert denied.status_code == 403
    assert denied.json()["code"] == "platform_admin_required"

    pa_headers = auth_headers_factory(uid="uid-pa", email="pa@example.com")
    assert client.get("/api/v1/me", **pa_headers).status_code == 200
    pa_user = UserProfile.objects.get(firebase_uid="uid-pa")
    pa_user.is_platform_admin = True
    pa_user.save(update_fields=["is_platform_admin", "updated_at"])

    # Auto-generated slug, self as owner with all 3 coffee roles, sets active_group when None
    created = client.post(
        "/api/v1/groups",
        data={"name": "Morning Pour-Over Crew", "description": "  Filter brews at 8:30 AM  "},
        content_type="application/json",
        **pa_headers,
    )
    assert created.status_code == 201
    payload = created.json()
    assert payload["name"] == "Morning Pour-Over Crew"
    assert payload["slug"] == "morning-pour-over-crew"
    assert payload["description"] == "Filter brews at 8:30 AM"
    assert payload["is_active"] is True
    assert payload["member_count"] == 1
    assert payload["owner_count"] == 1
    assert payload["my_membership"]["group_role"] == "owner"
    assert payload["my_membership"]["coffee_roles"] == all_coffee_roles()

    pa_user.refresh_from_db()
    assert str(pa_user.active_group_id) == payload["id"]

    # Explicit owner_email & custom initial_owner_coffee_roles
    lead_user = UserProfile.objects.create(
        firebase_uid="uid-lead",
        email="lead.barista@example.com",
        display_name="Lead Barista",
    )
    created_custom = client.post(
        "/api/v1/groups",
        data={
            "name": "Espresso Lab",
            "slug": "espresso-lab",
            "owner_email": "LEAD.BARISTA@example.com",
            "initial_owner_coffee_roles": ["coffee_taster", "coffee_brewer", "coffee_taster"],
        },
        content_type="application/json",
        **pa_headers,
    )
    assert created_custom.status_code == 201
    custom_data = created_custom.json()
    assert custom_data["slug"] == "espresso-lab"
    assert custom_data["member_count"] == 1
    assert custom_data["owner_count"] == 1
    assert custom_data["my_membership"] is None

    lead_user.refresh_from_db()
    assert str(lead_user.active_group_id) == custom_data["id"]
    lead_membership = GroupMembership.objects.get(group_id=custom_data["id"], user=lead_user)
    assert lead_membership.group_role == GroupRole.OWNER
    assert lead_membership.coffee_roles == ["coffee_brewer", "coffee_taster"]

    # Duplicate slug -> 409 group_slug_exists
    dup = client.post(
        "/api/v1/groups",
        data={"name": "Espresso Lab Copy", "slug": "espresso-lab"},
        content_type="application/json",
        **pa_headers,
    )
    assert dup.status_code == 409
    assert dup.json()["code"] == "group_slug_exists"

    # Unknown owner_email -> 404 user_not_found
    missing_owner = client.post(
        "/api/v1/groups",
        data={"name": "Ghost Club", "owner_email": "nobody@example.com"},
        content_type="application/json",
        **pa_headers,
    )
    assert missing_owner.status_code == 404
    assert missing_owner.json()["code"] == "user_not_found"

    # Non-slugifiable name -> 422 group_slug_invalid
    bad_name = client.post(
        "/api/v1/groups",
        data={"name": "!!!"},
        content_type="application/json",
        **pa_headers,
    )
    assert bad_name.status_code == 422
    assert bad_name.json()["code"] == "group_slug_invalid"

    # Invalid explicit slug format -> 422
    bad_slug = client.post(
        "/api/v1/groups",
        data={"name": "Valid Name", "slug": "Not Valid Slug!"},
        content_type="application/json",
        **pa_headers,
    )
    assert bad_slug.status_code == 422


@pytest.mark.django_db
def test_group_detail_and_patch_archive_unarchive_permissions(client, auth_headers_factory):
    group = Group.objects.create(name="Roast Club", slug="roast-club", description="Weekly")
    owner_h = auth_headers_factory(
        uid="uid-g-owner",
        email="g.owner@example.com",
        group=group,
        group_role=GroupRole.OWNER,
    )
    admin_h = auth_headers_factory(
        uid="uid-g-admin",
        email="g.admin@example.com",
        group=group,
        group_role=GroupRole.ADMIN,
    )
    member_h = auth_headers_factory(
        uid="uid-g-member",
        email="g.member@example.com",
        group=group,
        group_role=GroupRole.MEMBER,
    )
    pa_non_member_h = auth_headers_factory(uid="uid-pa-out", email="pa.out@example.com")
    assert client.get("/api/v1/me", **pa_non_member_h).status_code == 200
    pa_user = UserProfile.objects.get(firebase_uid="uid-pa-out")
    pa_user.is_platform_admin = True
    pa_user.save(update_fields=["is_platform_admin", "updated_at"])

    # Members can read group detail; non-member (even Platform Admin) cannot
    assert client.get(f"/api/v1/groups/{group.id}", **member_h).status_code == 200
    out_read = client.get(f"/api/v1/groups/{group.id}", **pa_non_member_h)
    assert out_read.status_code == 403
    assert out_read.json()["code"] == "group_membership_required"

    # Admin and member cannot PATCH group
    for headers in (admin_h, member_h):
        res = client.patch(
            f"/api/v1/groups/{group.id}",
            data={"name": "Nope"},
            content_type="application/json",
            **headers,
        )
        assert res.status_code == 403
        assert res.json()["code"] == "insufficient_group_role"

    # Owner updates name and archives group
    archived = client.patch(
        f"/api/v1/groups/{group.id}",
        data={"name": "Roast Club Archive", "description": "", "is_active": False},
        content_type="application/json",
        **owner_h,
    )
    assert archived.status_code == 200
    assert archived.json()["is_active"] is False
    assert archived.json()["name"] == "Roast Club Archive"
    assert archived.json()["description"] == ""

    # Members can still read archived group detail
    assert client.get(f"/api/v1/groups/{group.id}", **member_h).status_code == 200

    # Editing archived group without is_active=true returns 403 group_archived
    blocked_edit = client.patch(
        f"/api/v1/groups/{group.id}",
        data={"name": "Still Archived"},
        content_type="application/json",
        **owner_h,
    )
    assert blocked_edit.status_code == 403
    assert blocked_edit.json()["code"] == "group_archived"

    # Platform admin can unarchive even as non-member
    unarchived = client.patch(
        f"/api/v1/groups/{group.id}",
        data={"is_active": True},
        content_type="application/json",
        **pa_non_member_h,
    )
    assert unarchived.status_code == 200
    assert unarchived.json()["is_active"] is True
    assert unarchived.json()["my_membership"] is None


@pytest.mark.django_db
def test_group_members_directory_role_updates_and_last_owner_guard(client, auth_headers_factory):
    group = Group.objects.create(name="Tasters Guild", slug="tasters-guild")
    owner_h = auth_headers_factory(
        uid="uid-m-owner",
        email="m.owner@example.com",
        group=group,
        group_role=GroupRole.OWNER,
        coffee_roles=[],
    )
    admin1_h = auth_headers_factory(
        uid="uid-m-admin1",
        email="m.admin1@example.com",
        group=group,
        group_role=GroupRole.ADMIN,
        coffee_roles=["coffee_taster"],
    )
    auth_headers_factory(
        uid="uid-m-admin2",
        email="m.admin2@example.com",
        group=group,
        group_role=GroupRole.ADMIN,
        coffee_roles=["coffee_taster"],
    )
    member_h = auth_headers_factory(
        uid="uid-m-member",
        email="m.member@example.com",
        group=group,
        group_role=GroupRole.MEMBER,
        coffee_roles=["coffee_taster"],
    )
    outsider_h = auth_headers_factory(uid="uid-m-out", email="m.out@example.com")

    owner_u = UserProfile.objects.get(firebase_uid="uid-m-owner")
    admin1_u = UserProfile.objects.get(firebase_uid="uid-m-admin1")
    admin2_u = UserProfile.objects.get(firebase_uid="uid-m-admin2")
    member_u = UserProfile.objects.get(firebase_uid="uid-m-member")

    # Directory ordered owner -> admin -> member
    directory = client.get(f"/api/v1/groups/{group.id}/members", **member_h)
    assert directory.status_code == 200
    assert [row["group_role"] for row in directory.json()] == [
        "owner",
        "admin",
        "admin",
        "member",
    ]
    assert client.get(f"/api/v1/groups/{group.id}/members", **outsider_h).status_code == 403

    # Member cannot PATCH members
    assert (
        client.patch(
            f"/api/v1/groups/{group.id}/members/{member_u.id}",
            data={"coffee_roles": ["coffee_dealer"]},
            content_type="application/json",
            **member_h,
        ).json()["code"]
        == "insufficient_group_role"
    )

    # Admin can update coffee_roles on self and on a member (deduped & canonically sorted)
    self_patch = client.patch(
        f"/api/v1/groups/{group.id}/members/{admin1_u.id}",
        data={"coffee_roles": ["coffee_taster", "coffee_dealer", "coffee_taster"]},
        content_type="application/json",
        **admin1_h,
    )
    assert self_patch.status_code == 200
    assert self_patch.json()["coffee_roles"] == ["coffee_dealer", "coffee_taster"]

    mem_patch = client.patch(
        f"/api/v1/groups/{group.id}/members/{member_u.id}",
        data={"coffee_roles": ["coffee_brewer"]},
        content_type="application/json",
        **admin1_h,
    )
    assert mem_patch.status_code == 200
    assert mem_patch.json()["coffee_roles"] == ["coffee_brewer"]

    # Admin cannot change group_role or touch owner/other admin
    for target_id, payload in (
        (member_u.id, {"group_role": "admin"}),
        (owner_u.id, {"coffee_roles": ["coffee_dealer"]}),
        (admin2_u.id, {"coffee_roles": ["coffee_dealer"]}),
    ):
        res = client.patch(
            f"/api/v1/groups/{group.id}/members/{target_id}",
            data=payload,
            content_type="application/json",
            **admin1_h,
        )
        assert res.status_code == 403
        assert res.json()["code"] == "insufficient_group_role"

    # Sole owner cannot be demoted
    demote_sole = client.patch(
        f"/api/v1/groups/{group.id}/members/{owner_u.id}",
        data={"group_role": "admin"},
        content_type="application/json",
        **owner_h,
    )
    assert demote_sole.status_code == 409
    assert demote_sole.json()["code"] == "last_owner_required"

    # Promote member to owner, then demote original owner succeeds
    promote = client.patch(
        f"/api/v1/groups/{group.id}/members/{member_u.id}",
        data={"group_role": "owner"},
        content_type="application/json",
        **owner_h,
    )
    assert promote.status_code == 200
    assert promote.json()["group_role"] == "owner"

    demote_now_ok = client.patch(
        f"/api/v1/groups/{group.id}/members/{owner_u.id}",
        data={"group_role": "member"},
        content_type="application/json",
        **owner_h,
    )
    assert demote_now_ok.status_code == 200
    assert demote_now_ok.json()["group_role"] == "member"

    # Unknown user -> 404 user_not_found
    unknown = client.patch(
        f"/api/v1/groups/{group.id}/members/{uuid4()}",
        data={"coffee_roles": []},
        content_type="application/json",
        **member_h,
    )
    assert unknown.status_code == 404
    assert unknown.json()["code"] == "user_not_found"

    # Archived group blocks member updates
    group.is_active = False
    group.save(update_fields=["is_active", "updated_at"])
    arch_patch = client.patch(
        f"/api/v1/groups/{group.id}/members/{owner_u.id}",
        data={"coffee_roles": ["coffee_taster"]},
        content_type="application/json",
        **member_h,
    )
    assert arch_patch.status_code == 403
    assert arch_patch.json()["code"] == "group_archived"


@pytest.mark.django_db
def test_leave_and_remove_members_with_last_owner_guard_and_fallback(client, auth_headers_factory):
    group_a = Group.objects.create(name="Club A", slug="lr-club-a")
    group_b = Group.objects.create(name="Club B", slug="lr-club-b")

    owner_h = auth_headers_factory(
        uid="uid-lr-owner",
        email="lr.owner@example.com",
        group=group_a,
        group_role=GroupRole.OWNER,
    )
    admin_h = auth_headers_factory(
        uid="uid-lr-admin",
        email="lr.admin@example.com",
        group=group_a,
        group_role=GroupRole.ADMIN,
    )
    member_h = auth_headers_factory(
        uid="uid-lr-member",
        email="lr.member@example.com",
        group=group_a,
        group_role=GroupRole.MEMBER,
    )
    owner2_h = auth_headers_factory(
        uid="uid-lr-owner2",
        email="lr.owner2@example.com",
        group=group_a,
        group_role=GroupRole.MEMBER,
    )

    owner_u = UserProfile.objects.get(firebase_uid="uid-lr-owner")
    admin_u = UserProfile.objects.get(firebase_uid="uid-lr-admin")
    member_u = UserProfile.objects.get(firebase_uid="uid-lr-member")
    owner2_u = UserProfile.objects.get(firebase_uid="uid-lr-owner2")
    GroupMembership.objects.create(group=group_b, user=member_u, group_role=GroupRole.MEMBER)

    # Sole owner cannot leave or remove self
    assert (
        client.delete(f"/api/v1/groups/{group_a.id}/members/me", **owner_h).json()["code"]
        == "last_owner_required"
    )
    assert (
        client.delete(f"/api/v1/groups/{group_a.id}/members/{owner_u.id}", **owner_h).json()["code"]
        == "last_owner_required"
    )

    # Admin cannot remove owner or admin
    for uid_to_remove in (owner_u.id, admin_u.id):
        res = client.delete(f"/api/v1/groups/{group_a.id}/members/{uid_to_remove}", **admin_h)
        assert res.status_code == 403
        assert res.json()["code"] == "insufficient_group_role"

    # Admin removes member -> active_group falls back to group_b
    rm_member = client.delete(f"/api/v1/groups/{group_a.id}/members/{member_u.id}", **admin_h)
    assert rm_member.status_code == 204
    member_u.refresh_from_db()
    assert member_u.active_group_id == group_b.id

    # Member leaves group_b -> active_group becomes None
    leave_b = client.delete(f"/api/v1/groups/{group_b.id}/members/me", **member_h)
    assert leave_b.status_code == 204
    member_u.refresh_from_db()
    assert member_u.active_group_id is None

    # Promote owner2, then owner can leave cleanly
    GroupMembership.objects.filter(group=group_a, user=owner2_u).update(group_role=GroupRole.OWNER)
    leave_owner = client.delete(f"/api/v1/groups/{group_a.id}/members/me", **owner_h)
    assert leave_owner.status_code == 204
    owner_u.refresh_from_db()
    assert owner_u.active_group_id is None

    # Archived group blocks leave & removal
    group_a.is_active = False
    group_a.save(update_fields=["is_active", "updated_at"])
    assert (
        client.delete(f"/api/v1/groups/{group_a.id}/members/me", **admin_h).json()["code"]
        == "group_archived"
    )
    assert (
        client.delete(f"/api/v1/groups/{group_a.id}/members/{admin_u.id}", **owner2_h).json()[
            "code"
        ]
        == "group_archived"
    )


@pytest.mark.django_db
def test_admin_groups_list_and_assign_owner(client, auth_headers_factory):
    active_g = Group.objects.create(name="Active Admin Club", slug="admin-active")
    archived_g = Group.objects.create(
        name="Archived Admin Club", slug="admin-archived", is_active=False
    )

    non_pa_h = auth_headers_factory(uid="uid-nopa", email="nopa@example.com")
    assert (
        client.get("/api/v1/admin/groups", **non_pa_h).json()["code"] == "platform_admin_required"
    )
    assert (
        client.post(
            f"/api/v1/admin/groups/{active_g.id}/owners",
            data={"email": "nopa@example.com"},
            content_type="application/json",
            **non_pa_h,
        ).json()["code"]
        == "platform_admin_required"
    )

    pa_h = auth_headers_factory(uid="uid-super", email="super@example.com")
    assert client.get("/api/v1/me", **pa_h).status_code == 200
    pa_u = UserProfile.objects.get(firebase_uid="uid-super")
    pa_u.is_platform_admin = True
    pa_u.save(update_fields=["is_platform_admin", "updated_at"])

    existing_member = UserProfile.objects.create(
        firebase_uid="uid-existing-mem",
        email="existing.mem@example.com",
        display_name="Existing Mem",
    )
    GroupMembership.objects.create(
        group=active_g,
        user=existing_member,
        group_role=GroupRole.MEMBER,
        coffee_roles=["coffee_taster"],
    )

    all_res = client.get("/api/v1/admin/groups", **pa_h)
    assert all_res.status_code == 200
    slugs = {row["slug"] for row in all_res.json()}
    assert {"admin-active", "admin-archived"}.issubset(slugs)

    only_archived = client.get("/api/v1/admin/groups?is_active=false", **pa_h)
    assert only_archived.status_code == 200
    assert [row["slug"] for row in only_archived.json()] == ["admin-archived"]

    # Promote existing member preserving coffee_roles when omitted
    promoted = client.post(
        f"/api/v1/admin/groups/{active_g.id}/owners",
        data={"email": "EXISTING.MEM@example.com"},
        content_type="application/json",
        **pa_h,
    )
    assert promoted.status_code == 200
    assert promoted.json()["group_role"] == "owner"
    assert promoted.json()["coffee_roles"] == ["coffee_taster"]
    existing_member.refresh_from_db()
    assert existing_member.active_group_id == active_g.id

    # Create brand-new owner membership on archived group (emergency recovery) by user_id
    new_owner = UserProfile.objects.create(
        firebase_uid="uid-rescue",
        email="rescue@example.com",
        display_name="Rescue Owner",
    )
    rescued = client.post(
        f"/api/v1/admin/groups/{archived_g.id}/owners",
        data={"user_id": str(new_owner.id)},
        content_type="application/json",
        **pa_h,
    )
    assert rescued.status_code == 200
    assert rescued.json()["group_role"] == "owner"
    assert rescued.json()["coffee_roles"] == all_coffee_roles()
    new_owner.refresh_from_db()
    assert new_owner.active_group_id == archived_g.id

    # Validation & missing user errors
    missing_id = client.post(
        f"/api/v1/admin/groups/{active_g.id}/owners",
        data={},
        content_type="application/json",
        **pa_h,
    )
    assert missing_id.status_code == 422

    not_found = client.post(
        f"/api/v1/admin/groups/{active_g.id}/owners",
        data={"email": "nobody@example.com"},
        content_type="application/json",
        **pa_h,
    )
    assert not_found.status_code == 404
    assert not_found.json()["code"] == "user_not_found"


@pytest.mark.django_db
def test_openapi_schema_exposes_phase_14_group_invite_and_admin_paths(client):
    schema = client.get("/api/v1/openapi.json").json()
    paths = schema["paths"]

    expected = [
        "/api/v1/groups",
        "/api/v1/groups/{group_id}",
        "/api/v1/groups/{group_id}/members",
        "/api/v1/groups/{group_id}/members/me",
        "/api/v1/groups/{group_id}/members/{user_id}",
        "/api/v1/groups/{group_id}/invites",
        "/api/v1/groups/{group_id}/invites/{invite_id}",
        "/api/v1/invites/pending",
        "/api/v1/invites/{code}/preview",
        "/api/v1/invites/{code}/accept",
        "/api/v1/invites/{invite_id}/decline",
        "/api/v1/admin/groups",
        "/api/v1/admin/groups/{group_id}/owners",
    ]
    for path in expected:
        assert path in paths, f"Missing OpenAPI path: {path}"
