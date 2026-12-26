"""Tests for Phase 15 two-dimensional RBAC enforcement, moderation, and permission flags."""

from datetime import date
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

import pytest

from coffee.models import (
    BrewRound,
    CoffeeOfTheWeek,
    CupTasting,
    GrindSize,
    Group,
    GroupMembership,
    GroupRole,
    UserProfile,
    all_coffee_roles,
)
from coffee.services.storage import SignedUploadResult


def _mock_upload_result(bucket: str, content_type: str, filename: str) -> SignedUploadResult:
    object_path = f"mock-{uuid4().hex[:8]}.jpg"
    return SignedUploadResult(
        signed_url=f"https://storage.example.com/{bucket}/{object_path}",
        token="mock-token",
        object_path=object_path,
        path=f"{bucket}/{object_path}",
    )


def _coffee_payload() -> dict[str, object]:
    return {
        "origin": "Huila, Colombia",
        "roaster": "April",
        "varietal_or_process": "Pink Bourbon / Washed",
        "roast_date": "2026-12-10",
    }


def _brew_payload(coffee_id: str) -> dict[str, object]:
    return {
        "coffee_id": coffee_id,
        "brew_date": "2026-12-12",
        "method_name": "Hario V60",
        "grind_size": "medium_fine",
        "dose_grams": 15.0,
        "yield_grams": 240.0,
    }


def _agent_submit_payload() -> dict[str, object]:
    return {
        "cup_count": 1,
        "rating": 4,
        "answers": [
            {
                "question_id": "q1",
                "prompt": "Aroma?",
                "input_type": "single_select",
                "selected_options": ["Floral"],
                "open_answer": "",
            },
            {
                "question_id": "q2",
                "prompt": "Notes?",
                "input_type": "multi_select",
                "selected_options": ["Citrus"],
                "open_answer": "",
            },
            {
                "question_id": "q3",
                "prompt": "Finish?",
                "input_type": "single_select",
                "selected_options": ["Sweet"],
                "open_answer": "",
            },
        ],
    }


@pytest.mark.django_db
@pytest.mark.parametrize("role", [GroupRole.MEMBER, GroupRole.ADMIN, GroupRole.OWNER])
def test_creation_and_tasting_endpoints_require_coffee_roles_for_all_governance_roles(
    client, auth_headers_factory, role
):
    group = Group.objects.create(name=f"Role Test {role}", slug=f"role-test-{role}")
    headers = auth_headers_factory(
        uid=f"uid-noroles-{role}",
        email=f"noroles.{role}@example.com",
        group=group,
        group_role=role,
        coffee_roles=[],
    )
    user = UserProfile.objects.get(firebase_uid=f"uid-noroles-{role}")
    coffee = CoffeeOfTheWeek.objects.create(
        group=group,
        origin="Antigua",
        roaster="Local",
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

    # All creation/tasting endpoints return 403 missing_coffee_role
    checks = [
        ("post", "/api/v1/coffees", _coffee_payload()),
        ("post", "/api/v1/brews", _brew_payload(str(coffee.id))),
        (
            "put",
            f"/api/v1/brews/{brew.id}/tastings/me",
            {"cup_count": 1, "rating": 5, "flavor_notes": ["peach"], "comments": "great"},
        ),
        ("delete", f"/api/v1/brews/{brew.id}/tastings/me", None),
        ("get", f"/api/v1/brews/{brew.id}/tastings/agent/questions", None),
        ("post", f"/api/v1/brews/{brew.id}/tastings/agent/submit", _agent_submit_payload()),
    ]
    for method, path, body in checks:
        kwargs = dict(headers)
        if body is not None:
            kwargs["data"] = body
            kwargs["content_type"] = "application/json"
        res = getattr(client, method)(path, **kwargs)
        assert res.status_code == 403, f"Expected 403 for {role} {method.upper()} {path}"
        assert res.json()["code"] == "missing_coffee_role"

    # Granting all 3 coffee roles unlocks every action
    GroupMembership.objects.filter(group=group, user=user).update(coffee_roles=all_coffee_roles())
    assert (
        client.post(
            "/api/v1/coffees",
            data=_coffee_payload(),
            content_type="application/json",
            **headers,
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/brews",
            data=_brew_payload(str(coffee.id)),
            content_type="application/json",
            **headers,
        ).status_code
        == 201
    )
    assert (
        client.put(
            f"/api/v1/brews/{brew.id}/tastings/me",
            data={"cup_count": 1, "rating": 5, "flavor_notes": ["peach"], "comments": "great"},
            content_type="application/json",
            **headers,
        ).status_code
        == 200
    )
    assert (
        client.get(f"/api/v1/brews/{brew.id}/tastings/agent/questions", **headers).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/brews/{brew.id}/tastings/agent/submit",
            data=_agent_submit_payload(),
            content_type="application/json",
            **headers,
        ).status_code
        == 200
    )
    assert client.delete(f"/api/v1/brews/{brew.id}/tastings/me", **headers).status_code == 204


@pytest.mark.django_db
def test_upload_signed_url_enforces_bucket_coffee_roles_and_moderator_bypass(
    client, auth_headers_factory
):
    group = Group.objects.create(name="Upload RBAC", slug="upload-rbac")
    dealer_h = auth_headers_factory(
        uid="uid-up-dealer",
        email="up.dealer@example.com",
        group=group,
        group_role=GroupRole.MEMBER,
        coffee_roles=["coffee_dealer"],
    )
    brewer_h = auth_headers_factory(
        uid="uid-up-brewer",
        email="up.brewer@example.com",
        group=group,
        group_role=GroupRole.MEMBER,
        coffee_roles=["coffee_brewer"],
    )
    taster_h = auth_headers_factory(
        uid="uid-up-taster",
        email="up.taster@example.com",
        group=group,
        group_role=GroupRole.MEMBER,
        coffee_roles=["coffee_taster"],
    )
    admin_h = auth_headers_factory(
        uid="uid-up-admin",
        email="up.admin@example.com",
        group=group,
        group_role=GroupRole.ADMIN,
        coffee_roles=[],
    )
    owner_h = auth_headers_factory(
        uid="uid-up-owner",
        email="up.owner@example.com",
        group=group,
        group_role=GroupRole.OWNER,
        coffee_roles=[],
    )

    bag_body = {"bucket": "coffee-bags", "filename": "bag.jpg", "content_type": "image/jpeg"}
    brew_body = {"bucket": "brew-logs", "filename": "brew.jpg", "content_type": "image/jpeg"}

    with patch("coffee.api.create_signed_upload_url", side_effect=_mock_upload_result):
        # Member with matching role succeeds; mismatched role gets 403 missing_coffee_role
        assert (
            client.post(
                "/api/v1/uploads/signed-url",
                data=bag_body,
                content_type="application/json",
                **dealer_h,
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/v1/uploads/signed-url",
                data=brew_body,
                content_type="application/json",
                **dealer_h,
            ).json()["code"]
            == "missing_coffee_role"
        )
        assert (
            client.post(
                "/api/v1/uploads/signed-url",
                data=brew_body,
                content_type="application/json",
                **brewer_h,
            ).status_code
            == 200
        )
        assert (
            client.post(
                "/api/v1/uploads/signed-url",
                data=bag_body,
                content_type="application/json",
                **brewer_h,
            ).json()["code"]
            == "missing_coffee_role"
        )
        for body in (bag_body, brew_body):
            assert (
                client.post(
                    "/api/v1/uploads/signed-url",
                    data=body,
                    content_type="application/json",
                    **taster_h,
                ).json()["code"]
                == "missing_coffee_role"
            )
            # Admin & Owner without coffee roles can sign both buckets
            for mod_h in (admin_h, owner_h):
                assert (
                    client.post(
                        "/api/v1/uploads/signed-url",
                        data=body,
                        content_type="application/json",
                        **mod_h,
                    ).status_code
                    == 200
                )


@pytest.mark.django_db
def test_own_record_mutation_revocation_and_permission_flags(client, auth_headers_factory):
    group = Group.objects.create(name="Revoke RBAC", slug="revoke-rbac")
    creator_h = auth_headers_factory(
        uid="uid-rev-creator",
        email="rev.creator@example.com",
        group=group,
        group_role=GroupRole.MEMBER,
        coffee_roles=["coffee_dealer", "coffee_brewer"],
    )
    other_h = auth_headers_factory(
        uid="uid-rev-other",
        email="rev.other@example.com",
        group=group,
        group_role=GroupRole.MEMBER,
        coffee_roles=all_coffee_roles(),
    )
    owner_h = auth_headers_factory(
        uid="uid-rev-owner",
        email="rev.owner@example.com",
        group=group,
        group_role=GroupRole.OWNER,
        coffee_roles=[],
    )

    creator_u = UserProfile.objects.get(firebase_uid="uid-rev-creator")

    coffee = client.post(
        "/api/v1/coffees",
        data=_coffee_payload(),
        content_type="application/json",
        **creator_h,
    ).json()
    coffee_id = coffee["id"]

    # Unused coffee: creator has can_edit=True, can_delete=True; other member has False/False
    c_detail = client.get(f"/api/v1/coffees/{coffee_id}", **creator_h).json()
    assert c_detail["can_edit"] is True
    assert c_detail["can_delete"] is True

    other_c = client.get(f"/api/v1/coffees/{coffee_id}", **other_h).json()
    assert other_c["can_edit"] is False
    assert other_c["can_delete"] is False

    # Owner without coffee_dealer still has can_edit=True, can_delete=True on unused coffee
    owner_c = client.get(f"/api/v1/coffees/{coffee_id}", **owner_h).json()
    assert owner_c["can_edit"] is True
    assert owner_c["can_delete"] is True

    # Create brew: POST response sets can_edit=True, can_delete=True
    brew = client.post(
        "/api/v1/brews",
        data=_brew_payload(coffee_id),
        content_type="application/json",
        **creator_h,
    ).json()
    brew_id = brew["id"]
    assert brew["can_edit"] is True
    assert brew["can_delete"] is True

    # Coffee now has a brew -> can_edit=True, can_delete=False even for owner
    owner_c_used = client.get(f"/api/v1/coffees/{coffee_id}", **owner_h).json()
    assert owner_c_used["can_edit"] is True
    assert owner_c_used["can_delete"] is False

    # Check participated_brews & list/detail flags before revocation
    assert client.get(f"/api/v1/brews/{brew_id}", **creator_h).json()["can_edit"] is True
    assert client.get(f"/api/v1/brews/{brew_id}", **other_h).json()["can_edit"] is False
    assert client.get("/api/v1/brews", **creator_h).json()[0]["can_delete"] is True
    c_with_brew = client.get(f"/api/v1/coffees/{coffee_id}", **creator_h).json()
    assert c_with_brew["participated_brews"][0]["can_edit"] is True
    assert c_with_brew["participated_brews"][0]["can_delete"] is True

    # Revoke coffee_dealer and coffee_brewer from creator
    GroupMembership.objects.filter(group=group, user=creator_u).update(coffee_roles=[])

    # Flags flip to False and mutations fail with 403 missing_coffee_role
    c_after = client.get(f"/api/v1/coffees/{coffee_id}", **creator_h).json()
    assert c_after["can_edit"] is False
    assert c_after["can_delete"] is False
    assert c_after["participated_brews"][0]["can_edit"] is False
    assert c_after["participated_brews"][0]["can_delete"] is False
    assert client.get(f"/api/v1/brews/{brew_id}", **creator_h).json()["can_edit"] is False

    for method, path, body in (
        ("patch", f"/api/v1/coffees/{coffee_id}", {"origin": "Updated"}),
        ("delete", f"/api/v1/coffees/{coffee_id}", None),
        ("patch", f"/api/v1/brews/{brew_id}", {"method_name": "Chemex"}),
        ("delete", f"/api/v1/brews/{brew_id}", None),
    ):
        kwargs = dict(creator_h)
        if body is not None:
            kwargs["data"] = body
            kwargs["content_type"] = "application/json"
        res = getattr(client, method)(path, **kwargs)
        assert res.status_code == 403
        assert res.json()["code"] == "missing_coffee_role"

    # Non-creator member gets 403 insufficient_group_role (preserving bilingual detail text)
    non_creator_es = client.patch(
        f"/api/v1/coffees/{coffee_id}",
        data={"origin": "Hijack"},
        content_type="application/json",
        **other_h,
    )
    assert non_creator_es.status_code == 403
    assert non_creator_es.json() == {
        "detail": "Solo quien creó este café puede actualizarlo",
        "code": "insufficient_group_role",
    }
    non_creator_en = client.delete(
        f"/api/v1/brews/{brew_id}",
        HTTP_ACCEPT_LANGUAGE="en",
        **other_h,
    )
    assert non_creator_en.status_code == 403
    assert non_creator_en.json() == {
        "detail": "Only the user who logged this brew round can delete it",
        "code": "insufficient_group_role",
    }


@pytest.mark.django_db
def test_owner_and_admin_moderation_across_coffees_brews_and_tastings(client, auth_headers_factory):
    group = Group.objects.create(name="Mod RBAC", slug="mod-rbac")
    other_group = Group.objects.create(name="Other Mod", slug="other-mod")

    member_h = auth_headers_factory(
        uid="uid-mod-member",
        email="mod.member@example.com",
        group=group,
        group_role=GroupRole.MEMBER,
        coffee_roles=all_coffee_roles(),
    )
    admin_h = auth_headers_factory(
        uid="uid-mod-admin",
        email="mod.admin@example.com",
        group=group,
        group_role=GroupRole.ADMIN,
        coffee_roles=[],
    )
    owner_h = auth_headers_factory(
        uid="uid-mod-owner",
        email="mod.owner@example.com",
        group=group,
        group_role=GroupRole.OWNER,
        coffee_roles=[],
    )
    member_u = UserProfile.objects.get(firebase_uid="uid-mod-member")

    coffee = client.post(
        "/api/v1/coffees",
        data=_coffee_payload(),
        content_type="application/json",
        **member_h,
    ).json()
    brew = client.post(
        "/api/v1/brews",
        data=_brew_payload(coffee["id"]),
        content_type="application/json",
        **member_h,
    ).json()
    tasting = client.put(
        f"/api/v1/brews/{brew['id']}/tastings/me",
        data={"cup_count": 2, "rating": 4, "flavor_notes": ["cocoa"], "comments": "nice"},
        content_type="application/json",
        **member_h,
    ).json()

    # Cross-group tasting for 404 isolation check
    other_coffee = CoffeeOfTheWeek.objects.create(
        group=other_group,
        origin="Nyeri",
        roaster="X",
        varietal_or_process="SL28",
        roast_date=date(2026, 12, 1),
        created_by=member_u,
    )
    other_brew = BrewRound.objects.create(
        coffee=other_coffee,
        brew_date=date(2026, 12, 2),
        method_name="AeroPress",
        grind_size=GrindSize.MEDIUM,
        dose_grams=Decimal("14.00"),
        yield_grams=Decimal("220.00"),
        logged_by=member_u,
    )
    other_tasting = CupTasting.objects.create(
        brew_round=other_brew,
        taster=member_u,
        cup_count=1,
        rating=5,
    )

    # Member cannot use moderation delete
    denied = client.delete(
        f"/api/v1/brews/{brew['id']}/tastings/{tasting['id']}",
        **member_h,
    )
    assert denied.status_code == 403
    assert denied.json()["code"] == "insufficient_group_role"

    # Admin without coffee roles can moderate coffee, brew, and tasting
    patched_c = client.patch(
        f"/api/v1/coffees/{coffee['id']}",
        data={"origin": "Moderated Origin"},
        content_type="application/json",
        **admin_h,
    )
    assert patched_c.status_code == 200
    assert patched_c.json()["origin"] == "Moderated Origin"

    patched_b = client.patch(
        f"/api/v1/brews/{brew['id']}",
        data={"method_name": "Kalita Wave"},
        content_type="application/json",
        **admin_h,
    )
    assert patched_b.status_code == 200
    assert patched_b.json()["can_edit"] is True
    assert patched_b.json()["can_delete"] is True

    # Deleting coffee with dependent brew still returns 409 coffee_delete_conflict for owner
    conflict = client.delete(f"/api/v1/coffees/{coffee['id']}", **owner_h)
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "coffee_delete_conflict"

    # Cross-group / missing tasting returns 404
    assert (
        client.delete(
            f"/api/v1/brews/{brew['id']}/tastings/{other_tasting.id}",
            **owner_h,
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/v1/brews/{brew['id']}/tastings/{uuid4()}",
            **admin_h,
        ).status_code
        == 404
    )

    # Admin deletes member's tasting -> live aggregates drop to 0
    mod_del_t = client.delete(
        f"/api/v1/brews/{brew['id']}/tastings/{tasting['id']}",
        **admin_h,
    )
    assert mod_del_t.status_code == 204
    brew_after = client.get(f"/api/v1/brews/{brew['id']}", **owner_h).json()
    assert brew_after["total_cups"] == 0
    assert brew_after["tasting_count"] == 0

    # Owner deletes member's brew, then admin deletes unused coffee
    assert client.delete(f"/api/v1/brews/{brew['id']}", **owner_h).status_code == 204
    assert client.delete(f"/api/v1/coffees/{coffee['id']}", **admin_h).status_code == 204


@pytest.mark.django_db
def test_platform_admin_isolation_and_archived_group_lock(client, auth_headers_factory):
    active_g = Group.objects.create(name="Private Active", slug="private-active")
    archived_g = Group.objects.create(name="Archived RBAC", slug="archived-rbac", is_active=False)

    pa_h = auth_headers_factory(uid="uid-rbac-pa", email="rbac.pa@example.com")
    assert client.get("/api/v1/me", **pa_h).status_code == 200
    pa_u = UserProfile.objects.get(firebase_uid="uid-rbac-pa")
    pa_u.is_platform_admin = True
    pa_u.save(update_fields=["is_platform_admin", "updated_at"])

    # Platform admin without membership cannot access any domain endpoint
    for path in ("/api/v1/coffees", "/api/v1/brews", "/api/v1/summary"):
        assert client.get(path, **pa_h).json()["code"] == "no_active_group"
        res_hdr = client.get(path, HTTP_X_GROUP_ID=str(active_g.id), **pa_h)
        assert res_hdr.status_code == 403
        assert res_hdr.json()["code"] == "group_membership_required"

    # Archived group: owner with all coffee roles can read (incl. agent/questions), cannot mutate
    owner_arch_h = auth_headers_factory(
        uid="uid-arch-owner",
        email="arch.owner@example.com",
        group=archived_g,
        group_role=GroupRole.OWNER,
        coffee_roles=all_coffee_roles(),
    )
    owner_u = UserProfile.objects.get(firebase_uid="uid-arch-owner")
    coffee = CoffeeOfTheWeek.objects.create(
        group=archived_g,
        origin="Tarrazú",
        roaster="Local",
        varietal_or_process="Caturra",
        roast_date=date(2026, 12, 1),
        created_by=owner_u,
    )
    brew = BrewRound.objects.create(
        coffee=coffee,
        brew_date=date(2026, 12, 2),
        method_name="V60",
        grind_size=GrindSize.MEDIUM_FINE,
        dose_grams=Decimal("15.00"),
        yield_grams=Decimal("240.00"),
        logged_by=owner_u,
    )
    tasting = CupTasting.objects.create(
        brew_round=brew,
        taster=owner_u,
        cup_count=1,
        rating=5,
    )

    # Reads succeed and permission flags are False
    c_read = client.get(f"/api/v1/coffees/{coffee.id}", **owner_arch_h)
    assert c_read.status_code == 200
    assert c_read.json()["can_edit"] is False
    assert c_read.json()["can_delete"] is False
    assert c_read.json()["participated_brews"][0]["can_edit"] is False
    assert c_read.json()["participated_brews"][0]["can_delete"] is False

    b_read = client.get(f"/api/v1/brews/{brew.id}", **owner_arch_h)
    assert b_read.status_code == 200
    assert b_read.json()["can_edit"] is False
    assert b_read.json()["can_delete"] is False

    assert client.get("/api/v1/summary", **owner_arch_h).status_code == 200
    assert (
        client.get(
            f"/api/v1/brews/{brew.id}/tastings/agent/questions",
            **owner_arch_h,
        ).status_code
        == 200
    )

    # Every mutation returns 403 group_archived
    mutations = [
        ("post", "/api/v1/coffees", _coffee_payload()),
        ("patch", f"/api/v1/coffees/{coffee.id}", {"origin": "New"}),
        ("delete", f"/api/v1/coffees/{coffee.id}", None),
        ("post", "/api/v1/brews", _brew_payload(str(coffee.id))),
        ("patch", f"/api/v1/brews/{brew.id}", {"method_name": "Chemex"}),
        ("delete", f"/api/v1/brews/{brew.id}", None),
        (
            "put",
            f"/api/v1/brews/{brew.id}/tastings/me",
            {"cup_count": 1, "rating": 4, "flavor_notes": [], "comments": ""},
        ),
        ("delete", f"/api/v1/brews/{brew.id}/tastings/me", None),
        ("delete", f"/api/v1/brews/{brew.id}/tastings/{tasting.id}", None),
        ("post", f"/api/v1/brews/{brew.id}/tastings/agent/submit", _agent_submit_payload()),
        (
            "post",
            "/api/v1/uploads/signed-url",
            {"bucket": "coffee-bags", "filename": "bag.jpg", "content_type": "image/jpeg"},
        ),
    ]
    for method, path, body in mutations:
        kwargs = dict(owner_arch_h)
        if body is not None:
            kwargs["data"] = body
            kwargs["content_type"] = "application/json"
        res = getattr(client, method)(path, **kwargs)
        assert res.status_code == 403, f"Expected 403 for {method.upper()} {path}"
        assert res.json()["code"] == "group_archived"
