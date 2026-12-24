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
