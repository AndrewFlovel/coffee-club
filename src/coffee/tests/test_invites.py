"""Tests for Phase 14 zero-SMTP group invitation endpoints and lifecycle invariants."""

from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.utils import timezone

from coffee.models import Group, GroupInvite, GroupRole, InviteType, UserProfile


@pytest.mark.django_db
def test_create_list_filter_and_revoke_group_invites(client, auth_headers_factory):
    group = Group.objects.create(name="Invite Lab", slug="invite-lab")
    owner_h = auth_headers_factory(
        uid="uid-inv-owner",
        email="inv.owner@example.com",
        group=group,
        group_role=GroupRole.OWNER,
    )
    admin_h = auth_headers_factory(
        uid="uid-inv-admin",
        email="inv.admin@example.com",
        group=group,
        group_role=GroupRole.ADMIN,
    )
    member_h = auth_headers_factory(
        uid="uid-inv-member",
        email="inv.member@example.com",
        group=group,
        group_role=GroupRole.MEMBER,
    )

    # Member cannot create or list invites
    assert (
        client.get(f"/api/v1/groups/{group.id}/invites", **member_h).json()["code"]
        == "insufficient_group_role"
    )
    assert (
        client.post(
            f"/api/v1/groups/{group.id}/invites",
            data={"invite_type": "link"},
            content_type="application/json",
            **member_h,
        ).json()["code"]
        == "insufficient_group_role"
    )

    # Admin can create member invite, cannot create admin invite
    admin_ok = client.post(
        f"/api/v1/groups/{group.id}/invites",
        data={
            "invite_type": "link",
            "max_uses": 3,
            "expires_in_days": 5,
            "assigned_coffee_roles": ["coffee_taster", "coffee_brewer"],
        },
        content_type="application/json",
        **admin_h,
    )
    assert admin_ok.status_code == 201
    link_data = admin_ok.json()
    assert link_data["join_path"] == f"/join/{link_data['code']}"
    assert link_data["assigned_group_role"] == "member"
    assert link_data["assigned_coffee_roles"] == ["coffee_brewer", "coffee_taster"]
    assert link_data["max_uses"] == 3
    assert link_data["status"] == "active"
    assert link_data["expires_at"] is not None

    admin_denied = client.post(
        f"/api/v1/groups/{group.id}/invites",
        data={"invite_type": "link", "assigned_group_role": "admin"},
        content_type="application/json",
        **admin_h,
    )
    assert admin_denied.status_code == 403
    assert admin_denied.json()["code"] == "insufficient_group_role"

    # Owner can create admin email invite (max_uses forced to 1, email lowercased)
    email_res = client.post(
        f"/api/v1/groups/{group.id}/invites",
        data={
            "invite_type": "email",
            "invited_email": "  New.Admin@Example.com ",
            "assigned_group_role": "admin",
            "max_uses": 99,
            "expires_in_days": None,
        },
        content_type="application/json",
        **owner_h,
    )
    assert email_res.status_code == 201
    email_data = email_res.json()
    assert email_data["invited_email"] == "new.admin@example.com"
    assert email_data["assigned_group_role"] == "admin"
    assert email_data["max_uses"] == 1
    assert email_data["expires_at"] is None
    assert email_data["status"] == "active"

    # Invalid payloads return 422
    for bad_payload in (
        {"invite_type": "link", "assigned_group_role": "owner"},
        {"invite_type": "link", "invited_email": "nope@example.com"},
        {"invite_type": "email"},
        {"invite_type": "email", "invited_email": "not-an-email"},
        {"invite_type": "link", "expires_in_days": 0},
        {"invite_type": "link", "expires_in_days": 366},
        {"invite_type": "link", "max_uses": True},
        {"invite_type": "link", "expires_in_days": False},
    ):
        bad = client.post(
            f"/api/v1/groups/{group.id}/invites",
            data=bad_payload,
            content_type="application/json",
            **owner_h,
        )
        assert bad.status_code == 422, f"Expected 422 for {bad_payload}"

    # Create expired, exhausted, declined invites and test ?status= filter
    GroupInvite.objects.create(
        group=group,
        invite_type=InviteType.LINK,
        expires_at=timezone.now() - timedelta(days=1),
    )
    GroupInvite.objects.create(
        group=group,
        invite_type=InviteType.LINK,
        max_uses=1,
        use_count=1,
    )
    GroupInvite.objects.create(
        group=group,
        invite_type=InviteType.EMAIL,
        invited_email="declined@example.com",
        max_uses=1,
        declined_at=timezone.now(),
    )

    # Revoke the link invite twice (idempotent)
    revoke_1 = client.delete(f"/api/v1/groups/{group.id}/invites/{link_data['id']}", **owner_h)
    revoke_2 = client.delete(f"/api/v1/groups/{group.id}/invites/{link_data['id']}", **owner_h)
    assert revoke_1.status_code == 204
    assert revoke_2.status_code == 204

    for expected_status in ("active", "expired", "exhausted", "revoked", "declined"):
        filtered = client.get(
            f"/api/v1/groups/{group.id}/invites?status={expected_status}",
            **owner_h,
        )
        assert filtered.status_code == 200
        rows = filtered.json()
        assert len(rows) == 1
        assert rows[0]["status"] == expected_status

    # Archived group allows listing invites, blocks create & revoke
    group.is_active = False
    group.save(update_fields=["is_active", "updated_at"])
    assert client.get(f"/api/v1/groups/{group.id}/invites", **owner_h).status_code == 200
    assert (
        client.post(
            f"/api/v1/groups/{group.id}/invites",
            data={"invite_type": "link"},
            content_type="application/json",
            **owner_h,
        ).json()["code"]
        == "group_archived"
    )
    assert (
        client.delete(f"/api/v1/groups/{group.id}/invites/{email_data['id']}", **owner_h).json()[
            "code"
        ]
        == "group_archived"
    )


@pytest.mark.django_db
def test_pending_invites_preview_and_atomic_accept_flow(client, auth_headers_factory):
    group = Group.objects.create(name="Pour Over Club", slug="pour-over-club")
    owner_h = auth_headers_factory(
        uid="uid-acc-owner",
        email="acc.owner@example.com",
        group=group,
        group_role=GroupRole.OWNER,
    )
    invitee_h = auth_headers_factory(
        uid="uid-acc-invitee",
        email="Invitee@Example.com",
    )
    other_h = auth_headers_factory(
        uid="uid-acc-other",
        email="other@example.com",
    )

    email_inv = client.post(
        f"/api/v1/groups/{group.id}/invites",
        data={
            "invite_type": "email",
            "invited_email": "invitee@example.com",
            "assigned_group_role": "member",
            "assigned_coffee_roles": ["coffee_dealer", "coffee_taster"],
        },
        content_type="application/json",
        **owner_h,
    ).json()

    # Invitee sees pending invite and matching count in /me
    pending = client.get("/api/v1/invites/pending", **invitee_h)
    assert pending.status_code == 200
    assert len(pending.json()) == 1
    assert pending.json()[0]["id"] == email_inv["id"]
    assert pending.json()[0]["group"]["id"] == str(group.id)
    assert client.get("/api/v1/me", **invitee_h).json()["pending_invites_count"] == 1
    assert client.get("/api/v1/invites/pending", **other_h).json() == []

    # Normalized preview (lowercase, spaces, missing hyphens) does not mutate use_count
    raw_code = email_inv["code"].replace("-", "").lower()
    spaced_code = f" {raw_code[0:4]} {raw_code[4:8]} {raw_code[8:12]} "
    preview = client.get(f"/api/v1/invites/{spaced_code}/preview", **invitee_h)
    assert preview.status_code == 200
    assert preview.json()["code"] == email_inv["code"]
    assert preview.json()["already_member"] is False
    assert preview.json()["member_count"] == 1
    assert GroupInvite.objects.get(id=email_inv["id"]).use_count == 0

    # Other user receives 403 invite_email_mismatch on preview & accept
    mismatch_prev = client.get(f"/api/v1/invites/{email_inv['code']}/preview", **other_h)
    assert mismatch_prev.status_code == 403
    assert mismatch_prev.json()["code"] == "invite_email_mismatch"
    mismatch_acc = client.post(f"/api/v1/invites/{email_inv['code']}/accept", **other_h)
    assert mismatch_acc.status_code == 403
    assert mismatch_acc.json()["code"] == "invite_email_mismatch"

    # Atomic accept uses select_for_update(), creates membership, sets active_group
    with patch.object(
        GroupInvite.objects,
        "select_for_update",
        wraps=GroupInvite.objects.select_for_update,
    ) as lock_spy:
        accepted = client.post(f"/api/v1/invites/{raw_code}/accept", **invitee_h)
    assert lock_spy.called
    lock_spy.assert_called_with(of=("self",))
    assert accepted.status_code == 200
    acc_data = accepted.json()
    assert acc_data["group_id"] == str(group.id)
    assert acc_data["group_role"] == "member"
    assert acc_data["coffee_roles"] == ["coffee_dealer", "coffee_taster"]
    assert acc_data["member_count"] == 2

    invitee_u = UserProfile.objects.get(firebase_uid="uid-acc-invitee")
    assert invitee_u.active_group_id == group.id
    assert GroupInvite.objects.get(id=email_inv["id"]).use_count == 1
    assert client.get("/api/v1/invites/pending", **invitee_h).json() == []
    assert client.get("/api/v1/me", **invitee_h).json()["pending_invites_count"] == 0

    # Re-accept by same member on single-use invite -> 409 already_group_member
    dup_accept = client.post(f"/api/v1/invites/{email_inv['code']}/accept", **invitee_h)
    assert dup_accept.status_code == 409
    assert dup_accept.json()["code"] == "already_group_member"

    # Multi-use link invite allows 2 users and exhausts on 3rd
    link_inv = client.post(
        f"/api/v1/groups/{group.id}/invites",
        data={"invite_type": "link", "max_uses": 2},
        content_type="application/json",
        **owner_h,
    ).json()
    user2_h = auth_headers_factory(uid="uid-l2", email="l2@example.com")
    user3_h = auth_headers_factory(uid="uid-l3", email="l3@example.com")
    user4_h = auth_headers_factory(uid="uid-l4", email="l4@example.com")

    assert client.post(f"/api/v1/invites/{link_inv['code']}/accept", **user2_h).status_code == 200

    # Existing member previewing an active link invite gets already_member=True without mutating
    already_prev = client.get(f"/api/v1/invites/{link_inv['code']}/preview", **user2_h)
    assert already_prev.status_code == 200
    assert already_prev.json()["already_member"] is True
    assert GroupInvite.objects.get(id=link_inv["id"]).use_count == 1

    assert client.post(f"/api/v1/invites/{link_inv['code']}/accept", **user3_h).status_code == 200
    assert GroupInvite.objects.get(id=link_inv["id"]).use_count == 2

    # For a non-member, exhausted returns 410 invite_exhausted
    exhausted = client.post(f"/api/v1/invites/{link_inv['code']}/accept", **user4_h)
    assert exhausted.status_code == 410
    assert exhausted.json()["code"] == "invite_exhausted"


@pytest.mark.django_db
def test_invite_error_statuses_decline_and_bilingual_copy(client, auth_headers_factory):
    group = Group.objects.create(name="Error Lab", slug="error-lab")
    user_h = auth_headers_factory(uid="uid-err-u", email="err.u@example.com")
    other_h = auth_headers_factory(uid="uid-err-other", email="err.other@example.com")

    # Unknown / malformed codes -> 404 invite_invalid (ES default and EN)
    bad_es = client.get("/api/v1/invites/bad/preview", **user_h)
    assert bad_es.status_code == 404
    assert bad_es.json() == {
        "detail": "El código de invitación no es válido.",
        "code": "invite_invalid",
    }
    bad_en = client.get(
        "/api/v1/invites/AAAA-BBBB-CCCC/preview",
        HTTP_ACCEPT_LANGUAGE="en",
        **user_h,
    )
    assert bad_en.status_code == 404
    assert bad_en.json() == {
        "detail": "The invitation code is invalid.",
        "code": "invite_invalid",
    }

    # Expired & revoked invites -> 410
    expired = GroupInvite.objects.create(
        group=group,
        invite_type=InviteType.LINK,
        expires_at=timezone.now() - timedelta(minutes=5),
    )
    revoked = GroupInvite.objects.create(
        group=group,
        invite_type=InviteType.LINK,
        revoked_at=timezone.now(),
    )
    assert (
        client.post(f"/api/v1/invites/{expired.code}/accept", **user_h).json()["code"]
        == "invite_expired"
    )
    assert (
        client.post(f"/api/v1/invites/{revoked.code}/accept", **user_h).json()["code"]
        == "invite_revoked"
    )

    # Decline email invite flow
    email_inv = GroupInvite.objects.create(
        group=group,
        invite_type=InviteType.EMAIL,
        invited_email="err.u@example.com",
        max_uses=1,
    )
    link_inv = GroupInvite.objects.create(group=group, invite_type=InviteType.LINK)

    assert client.post(f"/api/v1/invites/{uuid4()}/decline", **user_h).status_code == 404
    assert (
        client.post(f"/api/v1/invites/{email_inv.id}/decline", **other_h).json()["code"]
        == "invite_email_mismatch"
    )
    assert (
        client.post(f"/api/v1/invites/{link_inv.id}/decline", **user_h).json()["code"]
        == "invite_email_mismatch"
    )

    declined = client.post(f"/api/v1/invites/{email_inv.id}/decline", **user_h)
    assert declined.status_code == 204
    email_inv.refresh_from_db()
    assert email_inv.declined_at is not None
    assert client.get("/api/v1/invites/pending", **user_h).json() == []

    # Re-decline & accept after decline -> 410 invite_declined
    assert (
        client.post(f"/api/v1/invites/{email_inv.id}/decline", **user_h).json()["code"]
        == "invite_declined"
    )
    assert (
        client.post(f"/api/v1/invites/{email_inv.code}/accept", **user_h).json()["code"]
        == "invite_declined"
    )

    # Archived group blocks preview & accept
    group.is_active = False
    group.save(update_fields=["is_active", "updated_at"])
    arch_preview = client.get(f"/api/v1/invites/{link_inv.code}/preview", **user_h)
    assert arch_preview.status_code == 403
    assert arch_preview.json()["code"] == "group_archived"
    arch_accept = client.post(
        f"/api/v1/invites/{link_inv.code}/accept",
        HTTP_ACCEPT_LANGUAGE="en",
        **user_h,
    )
    assert arch_accept.status_code == 403
    assert arch_accept.json() == {
        "detail": "This group is archived and is in read-only mode.",
        "code": "group_archived",
    }
