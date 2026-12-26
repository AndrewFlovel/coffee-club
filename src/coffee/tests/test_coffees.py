"""Tests for CoffeeOfTheWeek model, Admin registration, and /api/v1/coffees endpoints."""

from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.contrib import admin
from django.db.models import ProtectedError
from firebase_admin import auth as firebase_auth

from coffee.models import CoffeeOfTheWeek, Group, UserProfile


def _create_user_and_coffee(
    *,
    group: Group,
    uid: str = "uid-owner",
    email: str = "owner@example.com",
    display_name: str = "Coffee Owner",
    origin: str = "Huila, Colombia",
    roaster: str = "La Cabra",
    varietal_or_process: str = "Pink Bourbon / Washed",
    roast_date: date = date(2026, 12, 10),
    bag_image_path: str | None = "coffee-bags/11111111-1111-4111-8111-111111111111.jpg",
    is_active: bool = True,
) -> tuple[UserProfile, CoffeeOfTheWeek]:
    profile = UserProfile.objects.create(
        firebase_uid=uid,
        email=email,
        display_name=display_name,
        active_group=group,
    )
    coffee = CoffeeOfTheWeek.objects.create(
        group=group,
        origin=origin,
        roaster=roaster,
        varietal_or_process=varietal_or_process,
        roast_date=roast_date,
        bag_image_path=bag_image_path,
        is_active=is_active,
        created_by=profile,
    )
    return profile, coffee


@pytest.mark.django_db
def test_coffee_model_table_name_and_str(default_group):
    assert CoffeeOfTheWeek._meta.db_table == "coffee_coffeeoftheweek"

    _, coffee = _create_user_and_coffee(
        group=default_group,
        origin="Yirgacheffe, Ethiopia",
        roaster="Sey Coffee",
        roast_date=date(2026, 12, 10),
    )

    assert str(coffee) == "Sey Coffee - Yirgacheffe, Ethiopia (2026-12-10)"


@pytest.mark.django_db
def test_coffee_model_fk_behaviors(default_group):
    owner, coffee = _create_user_and_coffee(group=default_group)

    with pytest.raises(ProtectedError):
        owner.delete()

    other_group = Group.objects.create(name="Weekend Roasters", slug="weekend-roasters")
    other_coffee = CoffeeOfTheWeek.objects.create(
        group=other_group,
        origin="Huila, Colombia",
        roaster="La Cabra",
        varietal_or_process="Pink Bourbon / Washed",
        roast_date=date(2026, 12, 10),
        created_by=owner,
    )
    other_group_id = other_group.id
    other_coffee_id = other_coffee.id

    other_group.delete()

    assert not Group.objects.filter(id=other_group_id).exists()
    assert not CoffeeOfTheWeek.objects.filter(id=other_coffee_id).exists()
    assert UserProfile.objects.filter(id=owner.id).exists()
    assert CoffeeOfTheWeek.objects.filter(id=coffee.id).exists()


def test_admin_registers_coffee_of_the_week():
    assert CoffeeOfTheWeek in admin.site._registry


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("get", "/api/v1/coffees", None),
        (
            "post",
            "/api/v1/coffees",
            {
                "origin": "Yirgacheffe, Ethiopia",
                "roaster": "Sey Coffee",
                "varietal_or_process": "Heirloom / Washed",
                "roast_date": "2026-12-10",
            },
        ),
        ("get", f"/api/v1/coffees/{uuid4()}", None),
        ("patch", f"/api/v1/coffees/{uuid4()}", {"is_active": False}),
        ("delete", f"/api/v1/coffees/{uuid4()}", None),
    ],
)
def test_coffee_endpoints_require_authentication(client, method, path, body):
    kwargs = {"data": body, "content_type": "application/json"} if body is not None else {}
    response = getattr(client, method)(path, **kwargs)
    assert response.status_code == 401


@pytest.mark.django_db
def test_coffee_endpoints_reject_invalid_firebase_token(client, mock_firebase_auth):
    mock_firebase_auth.register_error("bad-token", firebase_auth.InvalidIdTokenError("invalid"))

    response = client.get("/api/v1/coffees", HTTP_AUTHORIZATION="Bearer bad-token")

    assert response.status_code == 401
    assert response.json() == {
        "detail": "Token de Firebase inválido o expirado",
        "code": "invalid_firebase_token",
    }

    en_response = client.get(
        "/api/v1/coffees",
        HTTP_AUTHORIZATION="Bearer bad-token",
        HTTP_ACCEPT_LANGUAGE="en",
    )
    assert en_response.status_code == 401
    assert en_response.json() == {
        "detail": "Invalid or expired Firebase token",
        "code": "invalid_firebase_token",
    }


@pytest.mark.django_db
def test_create_coffee_returns_201_and_preserves_bag_image_path_verbatim(
    client, alice_headers, default_group
):
    bag_path = "coffee-bags/550e8400-e29b-41d4-a716-446655440000.jpg"
    response = client.post(
        "/api/v1/coffees",
        data={
            "origin": "  Yirgacheffe, Ethiopia  ",
            "roaster": "  Sey Coffee ",
            "varietal_or_process": " Heirloom / Washed ",
            "roast_date": "2026-12-10",
            "bag_image_path": bag_path,
            "is_active": True,
        },
        content_type="application/json",
        **alice_headers,
    )

    assert response.status_code == 201
    payload = response.json()
    assert set(payload.keys()) == {
        "id",
        "group_id",
        "origin",
        "roaster",
        "varietal_or_process",
        "roast_date",
        "bag_image_path",
        "is_active",
        "created_by",
        "created_at",
        "updated_at",
    }
    assert payload["group_id"] == str(default_group.id)
    assert payload["origin"] == "Yirgacheffe, Ethiopia"
    assert payload["roaster"] == "Sey Coffee"
    assert payload["varietal_or_process"] == "Heirloom / Washed"
    assert payload["roast_date"] == "2026-12-10"
    assert payload["bag_image_path"] == bag_path
    assert payload["is_active"] is True

    alice = UserProfile.objects.get(firebase_uid="uid-alice")
    assert payload["created_by"] == {
        "id": str(alice.id),
        "display_name": "Alice Roaster",
        "avatar_url": "https://example.com/avatars/alice.png",
    }


@pytest.mark.django_db
def test_create_coffee_defaults_and_allows_multiple_active_coffees(
    client, alice_headers, bob_headers
):
    first = client.post(
        "/api/v1/coffees",
        data={
            "origin": "Nyeri, Kenya",
            "roaster": "Tim Wendelboe",
            "varietal_or_process": "SL28 / Washed",
            "roast_date": "2026-12-08",
        },
        content_type="application/json",
        **alice_headers,
    )
    second = client.post(
        "/api/v1/coffees",
        data={
            "origin": "Tarrazu, Costa Rica",
            "roaster": "Friedhats",
            "varietal_or_process": "Caturra / Anaerobic",
            "roast_date": "2026-12-11",
            "bag_image_path": "coffee-bags/second.png",
            "is_active": True,
        },
        content_type="application/json",
        **bob_headers,
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["is_active"] is True
    assert first.json()["bag_image_path"] is None
    assert second.json()["is_active"] is True

    active_ids = set(CoffeeOfTheWeek.objects.filter(is_active=True).values_list("id", flat=True))
    assert len(active_ids) == 2

    listing = client.get("/api/v1/coffees?is_active=true", **alice_headers)
    assert listing.status_code == 200
    assert len(listing.json()) == 2


@pytest.mark.django_db
@pytest.mark.parametrize(
    "payload",
    [
        {
            "roaster": "Sey",
            "varietal_or_process": "Washed",
            "roast_date": "2026-12-10",
        },
        {
            "origin": "Ethiopia",
            "varietal_or_process": "Washed",
            "roast_date": "2026-12-10",
        },
        {
            "origin": "Ethiopia",
            "roaster": "Sey",
            "roast_date": "2026-12-10",
        },
        {
            "origin": "Ethiopia",
            "roaster": "Sey",
            "varietal_or_process": "Washed",
        },
        {
            "origin": "   ",
            "roaster": "Sey",
            "varietal_or_process": "Washed",
            "roast_date": "2026-12-10",
        },
        {
            "origin": "Ethiopia",
            "roaster": "",
            "varietal_or_process": "Washed",
            "roast_date": "2026-12-10",
        },
        {
            "origin": "Ethiopia",
            "roaster": "Sey",
            "varietal_or_process": "   ",
            "roast_date": "2026-12-10",
        },
        {
            "origin": "x" * 151,
            "roaster": "Sey",
            "varietal_or_process": "Washed",
            "roast_date": "2026-12-10",
        },
        {
            "origin": "Ethiopia",
            "roaster": "x" * 151,
            "varietal_or_process": "Washed",
            "roast_date": "2026-12-10",
        },
        {
            "origin": "Ethiopia",
            "roaster": "Sey",
            "varietal_or_process": "x" * 151,
            "roast_date": "2026-12-10",
        },
        {
            "origin": "Ethiopia",
            "roaster": "Sey",
            "varietal_or_process": "Washed",
            "roast_date": "2026-12-10",
            "bag_image_path": "   ",
        },
        {
            "origin": "Ethiopia",
            "roaster": "Sey",
            "varietal_or_process": "Washed",
            "roast_date": "2026-12-10",
            "bag_image_path": "",
        },
        {
            "origin": "Ethiopia",
            "roaster": "Sey",
            "varietal_or_process": "Washed",
            "roast_date": "2026-12-10",
            "bag_image_path": "a" * 501,
        },
        {
            "origin": "Ethiopia",
            "roaster": "Sey",
            "varietal_or_process": "Washed",
            "roast_date": "not-a-date",
        },
        {
            "origin": "Ethiopia",
            "roaster": "Sey",
            "varietal_or_process": "Washed",
            "roast_date": "2026-12-10",
            "is_active": None,
        },
        {
            "origin": None,
            "roaster": "Sey",
            "varietal_or_process": "Washed",
            "roast_date": "2026-12-10",
        },
    ],
)
def test_create_coffee_rejects_invalid_inputs_with_422(client, alice_headers, payload):
    response = client.post(
        "/api/v1/coffees",
        data=payload,
        content_type="application/json",
        **alice_headers,
    )
    assert response.status_code == 422


@pytest.mark.django_db
def test_list_coffees_ordering_and_is_active_filter(client, alice_headers, default_group):
    # Ensure Alice's profile exists before attaching coffees to it.
    client.get("/api/v1/me", **alice_headers)
    alice = UserProfile.objects.get(firebase_uid="uid-alice")

    base_time = datetime(2026, 12, 16, 12, 0, 0, tzinfo=UTC)
    older_roast = CoffeeOfTheWeek.objects.create(
        group=default_group,
        origin="Antigua, Guatemala",
        roaster="Onyx",
        varietal_or_process="Bourbon / Washed",
        roast_date=date(2026, 12, 5),
        is_active=False,
        created_by=alice,
    )
    same_day_earlier = CoffeeOfTheWeek.objects.create(
        group=default_group,
        origin="Boquete, Panama",
        roaster="Manhattan",
        varietal_or_process="Geisha / Natural",
        roast_date=date(2026, 12, 12),
        is_active=True,
        created_by=alice,
    )
    same_day_later = CoffeeOfTheWeek.objects.create(
        group=default_group,
        origin="Huila, Colombia",
        roaster="Dak",
        varietal_or_process="Pink Bourbon / Honey",
        roast_date=date(2026, 12, 12),
        is_active=True,
        created_by=alice,
    )
    CoffeeOfTheWeek.objects.filter(id=same_day_earlier.id).update(created_at=base_time)
    CoffeeOfTheWeek.objects.filter(id=same_day_later.id).update(
        created_at=base_time + timedelta(minutes=5)
    )
    CoffeeOfTheWeek.objects.filter(id=older_roast.id).update(
        created_at=base_time + timedelta(minutes=10)
    )

    all_res = client.get("/api/v1/coffees", **alice_headers)
    assert all_res.status_code == 200
    assert [item["id"] for item in all_res.json()] == [
        str(same_day_later.id),
        str(same_day_earlier.id),
        str(older_roast.id),
    ]

    active_res = client.get("/api/v1/coffees?is_active=true", **alice_headers)
    assert active_res.status_code == 200
    assert [item["id"] for item in active_res.json()] == [
        str(same_day_later.id),
        str(same_day_earlier.id),
    ]

    inactive_res = client.get("/api/v1/coffees?is_active=false", **alice_headers)
    assert inactive_res.status_code == 200
    assert [item["id"] for item in inactive_res.json()] == [str(older_roast.id)]

    invalid_res = client.get("/api/v1/coffees?is_active=maybe", **alice_headers)
    assert invalid_res.status_code == 422


@pytest.mark.django_db
def test_coffees_are_isolated_by_group(client, alice_headers, default_group):
    other_group = Group.objects.create(name="Other Club", slug="other-club")
    _, foreign_coffee = _create_user_and_coffee(
        group=other_group,
        uid="uid-foreign",
        email="foreign@example.com",
        origin="Foreign Origin",
    )
    _, local_coffee = _create_user_and_coffee(
        group=default_group,
        uid="uid-local",
        email="local@example.com",
        origin="Local Origin",
    )

    listing = client.get("/api/v1/coffees", **alice_headers)
    assert listing.status_code == 200
    assert [item["id"] for item in listing.json()] == [str(local_coffee.id)]

    assert client.get(f"/api/v1/coffees/{foreign_coffee.id}", **alice_headers).status_code == 404
    assert (
        client.patch(
            f"/api/v1/coffees/{foreign_coffee.id}",
            data={"origin": "Hijacked"},
            content_type="application/json",
            **alice_headers,
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/coffees/{foreign_coffee.id}", **alice_headers).status_code == 404
    assert CoffeeOfTheWeek.objects.filter(id=foreign_coffee.id).exists()


@pytest.mark.django_db
def test_get_coffee_detail_structure_can_delete_and_applied_filters(
    client, alice_headers, bob_headers
):
    created = client.post(
        "/api/v1/coffees",
        data={
            "origin": "Yirgacheffe, Ethiopia",
            "roaster": "Sey Coffee",
            "varietal_or_process": "Heirloom / Washed",
            "roast_date": "2026-12-10",
            "bag_image_path": "coffee-bags/bag.jpg",
        },
        content_type="application/json",
        **alice_headers,
    ).json()
    coffee_id = created["id"]

    owner_detail = client.get(f"/api/v1/coffees/{coffee_id}", **alice_headers)
    assert owner_detail.status_code == 200
    owner_payload = owner_detail.json()
    assert owner_payload["id"] == coffee_id
    assert owner_payload["bag_image_path"] == "coffee-bags/bag.jpg"
    assert owner_payload["brew_count"] == 0
    assert owner_payload["can_delete"] is True
    assert owner_payload["participated_brews"] == []
    assert owner_payload["filters"] == {
        "applied": {
            "search": None,
            "method_name": None,
            "grind_size": None,
            "from_date": None,
            "to_date": None,
        },
        "available_methods": [],
        "available_grind_sizes": [],
        "date_range": {"min_date": None, "max_date": None},
    }

    member_detail = client.get(
        f"/api/v1/coffees/{coffee_id}"
        "?search=%20jasmine%20&method_name=Hario%20V60&grind_size=%20%20"
        "&from_date=2026-12-10&to_date=2026-12-16",
        **bob_headers,
    )
    assert member_detail.status_code == 200
    member_payload = member_detail.json()
    assert member_payload["can_delete"] is False
    assert member_payload["filters"]["applied"] == {
        "search": "jasmine",
        "method_name": "Hario V60",
        "grind_size": None,
        "from_date": "2026-12-10",
        "to_date": "2026-12-16",
    }


@pytest.mark.django_db
def test_get_coffee_detail_404_and_422_cases(client, alice_headers):
    assert client.get(f"/api/v1/coffees/{uuid4()}", **alice_headers).status_code == 404
    assert client.get("/api/v1/coffees/not-a-uuid", **alice_headers).status_code == 422

    coffee = client.post(
        "/api/v1/coffees",
        data={
            "origin": "Huila, Colombia",
            "roaster": "Dak",
            "varietal_or_process": "Pink Bourbon / Washed",
            "roast_date": "2026-12-10",
        },
        content_type="application/json",
        **alice_headers,
    ).json()

    bad_date = client.get(
        f"/api/v1/coffees/{coffee['id']}?from_date=invalid-date",
        **alice_headers,
    )
    assert bad_date.status_code == 422


@pytest.mark.django_db
def test_patch_coffee_updates_fields_archives_and_clears_image(client, alice_headers):
    coffee = client.post(
        "/api/v1/coffees",
        data={
            "origin": "Huila, Colombia",
            "roaster": "La Cabra",
            "varietal_or_process": "Caturra / Washed",
            "roast_date": "2026-12-09",
            "bag_image_path": "coffee-bags/original.jpg",
            "is_active": True,
        },
        content_type="application/json",
        **alice_headers,
    ).json()
    coffee_id = coffee["id"]

    # Partial update archiving coffee & updating roaster
    res_archive = client.patch(
        f"/api/v1/coffees/{coffee_id}",
        data={"roaster": "  La Cabra Copenhagen  ", "is_active": False},
        content_type="application/json",
        **alice_headers,
    )
    assert res_archive.status_code == 200
    assert res_archive.json()["roaster"] == "La Cabra Copenhagen"
    assert res_archive.json()["is_active"] is False
    assert res_archive.json()["origin"] == "Huila, Colombia"
    assert res_archive.json()["bag_image_path"] == "coffee-bags/original.jpg"

    # Update remaining fields
    res_fields = client.patch(
        f"/api/v1/coffees/{coffee_id}",
        data={
            "origin": "Cauca, Colombia",
            "varietal_or_process": "Tabi / Honey",
            "roast_date": "2026-12-12",
            "bag_image_path": "coffee-bags/updated.webp",
        },
        content_type="application/json",
        **alice_headers,
    )
    assert res_fields.status_code == 200
    assert res_fields.json()["origin"] == "Cauca, Colombia"
    assert res_fields.json()["varietal_or_process"] == "Tabi / Honey"
    assert res_fields.json()["roast_date"] == "2026-12-12"
    assert res_fields.json()["bag_image_path"] == "coffee-bags/updated.webp"

    # Clear nullable bag_image_path
    res_clear = client.patch(
        f"/api/v1/coffees/{coffee_id}",
        data={"bag_image_path": None},
        content_type="application/json",
        **alice_headers,
    )
    assert res_clear.status_code == 200
    assert res_clear.json()["bag_image_path"] is None

    # Empty patch payload is a safe no-op
    res_noop = client.patch(
        f"/api/v1/coffees/{coffee_id}",
        data={},
        content_type="application/json",
        **alice_headers,
    )
    assert res_noop.status_code == 200
    assert res_noop.json()["origin"] == "Cauca, Colombia"
    assert res_noop.json()["bag_image_path"] is None


@pytest.mark.django_db
def test_patch_coffee_enforces_ownership_and_404(client, alice_headers, bob_headers):
    coffee = client.post(
        "/api/v1/coffees",
        data={
            "origin": "Gedeb, Ethiopia",
            "roaster": "April",
            "varietal_or_process": "Heirloom / Natural",
            "roast_date": "2026-12-10",
        },
        content_type="application/json",
        **alice_headers,
    ).json()

    forbidden = client.patch(
        f"/api/v1/coffees/{coffee['id']}",
        data={"origin": "Modified by Bob"},
        content_type="application/json",
        **bob_headers,
    )
    assert forbidden.status_code == 403
    assert CoffeeOfTheWeek.objects.get(id=coffee["id"]).origin == "Gedeb, Ethiopia"

    not_found = client.patch(
        f"/api/v1/coffees/{uuid4()}",
        data={"is_active": False},
        content_type="application/json",
        **alice_headers,
    )
    assert not_found.status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize(
    "payload",
    [
        {"origin": "   "},
        {"origin": ""},
        {"origin": None},
        {"origin": "x" * 151},
        {"roaster": ""},
        {"roaster": None},
        {"roaster": "x" * 151},
        {"varietal_or_process": "   "},
        {"varietal_or_process": None},
        {"varietal_or_process": "x" * 151},
        {"roast_date": None},
        {"roast_date": "2026-99-99"},
        {"is_active": None},
        {"bag_image_path": ""},
        {"bag_image_path": "   "},
        {"bag_image_path": "a" * 501},
    ],
)
def test_patch_coffee_rejects_invalid_inputs_with_422(client, alice_headers, payload):
    coffee = client.post(
        "/api/v1/coffees",
        data={
            "origin": "Gedeb, Ethiopia",
            "roaster": "April",
            "varietal_or_process": "Heirloom / Natural",
            "roast_date": "2026-12-10",
        },
        content_type="application/json",
        **alice_headers,
    ).json()

    response = client.patch(
        f"/api/v1/coffees/{coffee['id']}",
        data=payload,
        content_type="application/json",
        **alice_headers,
    )
    assert response.status_code == 422


@pytest.mark.django_db
def test_delete_coffee_owner_non_owner_and_409_protected_error(client, alice_headers, bob_headers):
    coffee = client.post(
        "/api/v1/coffees",
        data={
            "origin": "Sidama, Ethiopia",
            "roaster": "Koppi",
            "varietal_or_process": "74158 / Washed",
            "roast_date": "2026-12-10",
        },
        content_type="application/json",
        **alice_headers,
    ).json()
    coffee_id = coffee["id"]

    # Non-owner gets 403 even if ProtectedError would occur
    with patch.object(
        CoffeeOfTheWeek,
        "delete",
        side_effect=ProtectedError("Cannot delete protected coffee", set()),
    ):
        forbidden = client.delete(f"/api/v1/coffees/{coffee_id}", **bob_headers)
    assert forbidden.status_code == 403
    assert CoffeeOfTheWeek.objects.filter(id=coffee_id).exists()

    # Owner gets 409 Conflict when coffee has protected dependent rows
    with patch.object(
        CoffeeOfTheWeek,
        "delete",
        side_effect=ProtectedError("Cannot delete protected coffee", set()),
    ):
        conflict = client.delete(f"/api/v1/coffees/{coffee_id}", **alice_headers)
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "coffee_delete_conflict"
    assert "is_active=false" in conflict.json()["detail"]
    assert CoffeeOfTheWeek.objects.filter(id=coffee_id).exists()

    # Unused coffee is deleted cleanly by owner
    deleted = client.delete(f"/api/v1/coffees/{coffee_id}", **alice_headers)
    assert deleted.status_code == 204
    assert deleted.content == b""
    assert not CoffeeOfTheWeek.objects.filter(id=coffee_id).exists()
    assert client.get(f"/api/v1/coffees/{coffee_id}", **alice_headers).status_code == 404
    assert client.delete(f"/api/v1/coffees/{uuid4()}", **alice_headers).status_code == 404


def test_openapi_schema_exposes_coffee_endpoints_and_schemas(client):
    schema = client.get("/api/v1/openapi.json").json()

    assert "/api/v1/coffees" in schema["paths"]
    coffees_path = schema["paths"]["/api/v1/coffees"]
    assert "get" in coffees_path
    assert "post" in coffees_path
    assert "Coffees" in coffees_path["get"]["tags"]
    assert "Coffees" in coffees_path["post"]["tags"]
    assert "201" in coffees_path["post"]["responses"]

    assert "/api/v1/coffees/{coffee_id}" in schema["paths"]
    detail_path = schema["paths"]["/api/v1/coffees/{coffee_id}"]
    assert "get" in detail_path
    assert "patch" in detail_path
    assert "delete" in detail_path
    assert "Coffees" in detail_path["get"]["tags"]
    assert "Coffees" in detail_path["patch"]["tags"]
    assert "Coffees" in detail_path["delete"]["tags"]
    assert "204" in detail_path["delete"]["responses"]
    assert "409" in detail_path["delete"]["responses"]

    for schema_name in (
        "CoffeeIn",
        "CoffeePatchIn",
        "CoffeeOut",
        "CoffeeFiltersAppliedOut",
        "CoffeeDateRangeOut",
        "CoffeeFiltersOut",
        "CoffeeDetailOut",
        "ErrorOut",
    ):
        assert schema_name in schema["components"]["schemas"]
