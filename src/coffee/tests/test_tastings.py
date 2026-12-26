"""Tests for CupTasting API endpoints, live brew aggregates, and coffee participation search."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from django.contrib import admin

from coffee.models import BrewRound, CoffeeOfTheWeek, CupTasting, GrindSize, Group, UserProfile


def _create_coffee(client, headers, **overrides) -> dict:
    payload = {
        "origin": "Yirgacheffe, Ethiopia",
        "roaster": "Sey Coffee",
        "varietal_or_process": "Heirloom / Washed",
        "roast_date": "2026-12-10",
        **overrides,
    }
    res = client.post(
        "/api/v1/coffees",
        data=payload,
        content_type="application/json",
        **headers,
    )
    assert res.status_code == 201
    return res.json()


def _create_brew(client, headers, coffee_id: str, **overrides) -> dict:
    payload = {
        "coffee_id": coffee_id,
        "brew_date": "2026-12-16",
        "method_name": "Hario V60",
        "grind_size": "medium_fine",
        "dose_grams": 15.0,
        "yield_grams": 240.0,
        **overrides,
    }
    res = client.post(
        "/api/v1/brews",
        data=payload,
        content_type="application/json",
        **headers,
    )
    assert res.status_code == 201
    return res.json()


def _put_tasting(client, headers, brew_id: str, payload: dict):
    return client.put(
        f"/api/v1/brews/{brew_id}/tastings/me",
        data=payload,
        content_type="application/json",
        **headers,
    )


def test_admin_registers_cup_tasting():
    assert CupTasting in admin.site._registry


@pytest.mark.django_db
@pytest.mark.parametrize("method", ["put", "delete"])
def test_tasting_endpoints_require_authentication(client, method):
    path = f"/api/v1/brews/{uuid4()}/tastings/me"
    kwargs = {"data": {"rating": 5}, "content_type": "application/json"} if method == "put" else {}
    res = getattr(client, method)(path, **kwargs)
    assert res.status_code == 401


@pytest.mark.django_db
def test_put_tasting_creates_cleans_and_updates_in_place_idempotently(
    client, alice_headers, default_group
):
    coffee = _create_coffee(client, alice_headers)
    brew = _create_brew(client, alice_headers, coffee["id"])
    brew_id = brew["id"]

    # Create with whitespace, duplicates, blanks, and UTF-8 Spanish accents
    first_res = _put_tasting(
        client,
        alice_headers,
        brew_id,
        {
            "cup_count": 2,
            "rating": 5,
            "flavor_notes": ["  Cítricos ", "cítricos", "", "   ", "Jazmín", "Honey"],
            "comments": "  Super limpia y dulce al enfriar.  ",
        },
    )
    assert first_res.status_code == 200
    first_payload = first_res.json()
    assert set(first_payload.keys()) == {
        "id",
        "group_id",
        "brew_round_id",
        "taster",
        "cup_count",
        "rating",
        "flavor_notes",
        "comments",
        "created_at",
        "updated_at",
    }
    assert first_payload["group_id"] == str(default_group.id)
    assert first_payload["brew_round_id"] == brew_id
    assert first_payload["cup_count"] == 2
    assert first_payload["rating"] == 5
    assert first_payload["flavor_notes"] == ["Cítricos", "Jazmín", "Honey"]
    assert first_payload["comments"] == "Super limpia y dulce al enfriar."

    alice = UserProfile.objects.get(firebase_uid="uid-alice")
    assert first_payload["taster"] == {
        "id": str(alice.id),
        "display_name": "Alice Roaster",
        "avatar_url": "https://example.com/avatars/alice.png",
    }

    # Repeated PUT updates the exact same row in place (including defaults when omitted)
    second_res = _put_tasting(
        client,
        alice_headers,
        brew_id,
        {
            "rating": 4,
        },
    )
    assert second_res.status_code == 200
    second_payload = second_res.json()
    assert second_payload["id"] == first_payload["id"]
    assert second_payload["created_at"] == first_payload["created_at"]
    assert second_payload["cup_count"] == 1
    assert second_payload["rating"] == 4
    assert second_payload["flavor_notes"] == []
    assert second_payload["comments"] == ""
    assert CupTasting.objects.filter(brew_round_id=brew_id).count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"rating": 0, "cup_count": 1},
        {"rating": 6, "cup_count": 1},
        {"rating": -1, "cup_count": 1},
        {"rating": None, "cup_count": 1},
        {"rating": True, "cup_count": 1},
        {"rating": False, "cup_count": 1},
        {"rating": 4.5, "cup_count": 1},
        {"rating": "five", "cup_count": 1},
        {"rating": 4, "cup_count": 0},
        {"rating": 4, "cup_count": -2},
        {"rating": 4, "cup_count": None},
        {"rating": 4, "cup_count": True},
        {"rating": 4, "cup_count": False},
        {"rating": 4, "cup_count": 1.5},
        {"rating": 4, "flavor_notes": "bergamot"},
        {"rating": 4, "flavor_notes": None},
        {"rating": 4, "comments": None},
    ],
)
def test_put_tasting_rejects_invalid_payloads_with_422(client, alice_headers, payload):
    coffee = _create_coffee(client, alice_headers)
    brew = _create_brew(client, alice_headers, coffee["id"])

    res = _put_tasting(client, alice_headers, brew["id"], payload)
    assert res.status_code == 422


@pytest.mark.django_db
def test_tasting_endpoints_return_404_for_missing_or_foreign_group_brew(client, alice_headers):
    other_group = Group.objects.create(name="Club Externo", slug="club-externo")
    foreign_user = UserProfile.objects.create(
        firebase_uid="uid-foreign-taster",
        email="foreign.taster@example.com",
        display_name="Foreign Taster",
        active_group=other_group,
    )
    foreign_coffee = CoffeeOfTheWeek.objects.create(
        group=other_group,
        origin="Tarrazu, Costa Rica",
        roaster="Foreign Roaster",
        varietal_or_process="Caturra / Honey",
        roast_date=date(2026, 12, 10),
        created_by=foreign_user,
    )
    foreign_brew = BrewRound.objects.create(
        coffee=foreign_coffee,
        brew_date=date(2026, 12, 16),
        method_name="V60",
        grind_size=GrindSize.MEDIUM,
        dose_grams=Decimal("15.00"),
        yield_grams=Decimal("240.00"),
        logged_by=foreign_user,
    )

    for target_id in (str(uuid4()), str(foreign_brew.id)):
        put_res = _put_tasting(client, alice_headers, target_id, {"rating": 5})
        assert put_res.status_code == 404
        del_res = client.delete(f"/api/v1/brews/{target_id}/tastings/me", **alice_headers)
        assert del_res.status_code == 404

    assert _put_tasting(client, alice_headers, "not-a-uuid", {"rating": 5}).status_code == 422
    assert client.delete("/api/v1/brews/not-a-uuid/tastings/me", **alice_headers).status_code == 422


@pytest.mark.django_db
def test_live_brew_aggregates_deterministic_ordering_and_delete_tasting(
    client, alice_headers, bob_headers
):
    coffee = _create_coffee(client, alice_headers)
    brew = _create_brew(client, alice_headers, coffee["id"])
    brew_id = brew["id"]

    # Initially 0 tastings -> average_rating is null
    initial_detail = client.get(f"/api/v1/brews/{brew_id}", **alice_headers).json()
    assert initial_detail["total_cups"] == 0
    assert initial_detail["tasting_count"] == 0
    assert initial_detail["average_rating"] is None
    assert initial_detail["tastings"] == []

    # Alice and Bob both submit tastings
    alice_tasting = _put_tasting(
        client,
        alice_headers,
        brew_id,
        {
            "cup_count": 2,
            "rating": 5,
            "flavor_notes": ["bergamot", "peach"],
            "comments": "Bright floral cup",
        },
    ).json()
    bob_tasting = _put_tasting(
        client,
        bob_headers,
        brew_id,
        {
            "cup_count": 1,
            "rating": 4,
            "flavor_notes": ["caramel"],
            "comments": "Balanced body",
        },
    ).json()

    # Force deterministic created_at order: Bob older than Alice
    base_time = datetime(2026, 12, 16, 12, 0, 0, tzinfo=UTC)
    CupTasting.objects.filter(id=bob_tasting["id"]).update(created_at=base_time)
    CupTasting.objects.filter(id=alice_tasting["id"]).update(
        created_at=base_time + timedelta(minutes=5)
    )

    # List endpoint reflects live aggregates
    list_payload = client.get("/api/v1/brews", **alice_headers).json()
    assert len(list_payload) == 1
    assert list_payload[0]["total_cups"] == 3
    assert list_payload[0]["tasting_count"] == 2
    assert list_payload[0]["average_rating"] == pytest.approx(4.5)

    # Detail endpoint reflects live aggregates and deterministic tasting ordering
    detail_payload = client.get(f"/api/v1/brews/{brew_id}", **bob_headers).json()
    assert detail_payload["total_cups"] == 3
    assert detail_payload["tasting_count"] == 2
    assert detail_payload["average_rating"] == pytest.approx(4.5)
    assert [t["id"] for t in detail_payload["tastings"]] == [
        bob_tasting["id"],
        alice_tasting["id"],
    ]

    # PATCH /brews/{brew_id} preserves live aggregates on the response
    patch_res = client.patch(
        f"/api/v1/brews/{brew_id}",
        data={"dose_grams": 20.0, "yield_grams": 310.0},
        content_type="application/json",
        **alice_headers,
    )
    assert patch_res.status_code == 200
    patch_payload = patch_res.json()
    assert patch_payload["dose_yield_ratio"] == "1:15.5"
    assert patch_payload["total_cups"] == 3
    assert patch_payload["tasting_count"] == 2
    assert patch_payload["average_rating"] == pytest.approx(4.5)

    # Deleting Bob's tasting leaves Alice's tasting and updates aggregates
    del_bob = client.delete(f"/api/v1/brews/{brew_id}/tastings/me", **bob_headers)
    assert del_bob.status_code == 204
    after_bob_del = client.get(f"/api/v1/brews/{brew_id}", **alice_headers).json()
    assert after_bob_del["total_cups"] == 2
    assert after_bob_del["tasting_count"] == 1
    assert after_bob_del["average_rating"] == pytest.approx(5.0)
    assert [t["id"] for t in after_bob_del["tastings"]] == [alice_tasting["id"]]

    # Deleting when no tasting exists returns 404
    assert client.delete(f"/api/v1/brews/{brew_id}/tastings/me", **bob_headers).status_code == 404

    # Deleting Alice's tasting returns average_rating to null
    assert client.delete(f"/api/v1/brews/{brew_id}/tastings/me", **alice_headers).status_code == 204
    after_all_del = client.get(f"/api/v1/brews/{brew_id}", **alice_headers).json()
    assert after_all_del["total_cups"] == 0
    assert after_all_del["tasting_count"] == 0
    assert after_all_del["average_rating"] is None
    assert after_all_del["tastings"] == []


@pytest.mark.django_db
def test_coffee_detail_includes_tasted_brews_full_aggregates_and_search(
    client, alice_headers, bob_headers
):
    coffee = _create_coffee(client, alice_headers)
    coffee_id = coffee["id"]

    # Alice logs two brews; Bob logs one brew
    alice_v60 = _create_brew(
        client,
        alice_headers,
        coffee_id,
        brew_date="2026-12-16",
        method_name="Hario V60",
        grind_size="medium_fine",
    )
    alice_aero = _create_brew(
        client,
        alice_headers,
        coffee_id,
        brew_date="2026-12-12",
        method_name="AeroPress",
        grind_size="fine",
    )
    bob_chemex = _create_brew(
        client,
        bob_headers,
        coffee_id,
        brew_date="2026-12-15",
        method_name="Chemex",
        grind_size="medium_coarse",
    )

    # Alice tastes her own V60 (logged AND tasted) and Bob tastes Alice's V60 too
    assert (
        _put_tasting(
            client,
            alice_headers,
            alice_v60["id"],
            {
                "cup_count": 2,
                "rating": 5,
                "flavor_notes": ["Cítricos", "Jazmín"],
                "comments": "Acidez brillante",
            },
        ).status_code
        == 200
    )
    assert (
        _put_tasting(
            client,
            bob_headers,
            alice_v60["id"],
            {
                "cup_count": 1,
                "rating": 4,
                "flavor_notes": ["Bergamot", "Honey"],
                "comments": "Silky floral finish",
            },
        ).status_code
        == 200
    )

    # Bob sees both his Chemex AND Alice's V60 (which he tasted), ordered brew_date DESC
    bob_detail = client.get(f"/api/v1/coffees/{coffee_id}", **bob_headers).json()
    assert [b["id"] for b in bob_detail["participated_brews"]] == [
        alice_v60["id"],
        bob_chemex["id"],
    ]
    # Facets reflect all brews Bob participated in (logged or tasted)
    assert bob_detail["filters"]["available_methods"] == ["Chemex", "Hario V60"]
    assert bob_detail["filters"]["available_grind_sizes"] == ["medium_coarse", "medium_fine"]
    assert bob_detail["filters"]["date_range"] == {
        "min_date": "2026-12-15",
        "max_date": "2026-12-16",
    }
    # Aggregates on alice_v60 reflect ALL tasters (Alice + Bob), not just Bob
    v60_from_bob = bob_detail["participated_brews"][0]
    assert v60_from_bob["total_cups"] == 3
    assert v60_from_bob["tasting_count"] == 2
    assert v60_from_bob["average_rating"] == pytest.approx(4.5)

    # Alice logged AND tasted alice_v60 -> appears exactly once (no duplicate rows)
    alice_detail = client.get(f"/api/v1/coffees/{coffee_id}", **alice_headers).json()
    assert [b["id"] for b in alice_detail["participated_brews"]] == [
        alice_v60["id"],
        alice_aero["id"],
    ]
    assert alice_detail["participated_brews"][0]["total_cups"] == 3
    assert alice_detail["participated_brews"][0]["tasting_count"] == 2

    # ?search= matches flavor_notes (including UTF-8 Spanish accents) without breaking aggregates
    by_note_es = client.get(
        f"/api/v1/coffees/{coffee_id}?search=cítricos",
        **bob_headers,
    ).json()
    assert [b["id"] for b in by_note_es["participated_brews"]] == [alice_v60["id"]]
    assert by_note_es["participated_brews"][0]["total_cups"] == 3
    assert by_note_es["participated_brews"][0]["tasting_count"] == 2
    assert by_note_es["filters"]["available_methods"] == ["Chemex", "Hario V60"]

    # ?search= matches flavor_notes (English) and comments case-insensitively
    by_note_en = client.get(
        f"/api/v1/coffees/{coffee_id}?search=BERGAMOT",
        **alice_headers,
    ).json()
    assert [b["id"] for b in by_note_en["participated_brews"]] == [alice_v60["id"]]

    by_comment = client.get(
        f"/api/v1/coffees/{coffee_id}?search=silky%20floral",
        **alice_headers,
    ).json()
    assert [b["id"] for b in by_comment["participated_brews"]] == [alice_v60["id"]]

    # ?search= still matches method_name
    by_method = client.get(
        f"/api/v1/coffees/{coffee_id}?search=aeropress",
        **alice_headers,
    ).json()
    assert [b["id"] for b in by_method["participated_brews"]] == [alice_aero["id"]]

    # Deleting Bob's tasting removes Alice's V60 from Bob's participated_brews
    assert (
        client.delete(f"/api/v1/brews/{alice_v60['id']}/tastings/me", **bob_headers).status_code
        == 204
    )
    bob_after_delete = client.get(f"/api/v1/coffees/{coffee_id}", **bob_headers).json()
    assert [b["id"] for b in bob_after_delete["participated_brews"]] == [bob_chemex["id"]]
    assert bob_after_delete["filters"]["available_methods"] == ["Chemex"]


def test_openapi_schema_exposes_tasting_endpoints_and_schemas(client):
    schema = client.get("/api/v1/openapi.json").json()

    tasting_path = "/api/v1/brews/{brew_id}/tastings/me"
    assert tasting_path in schema["paths"]
    operations = schema["paths"][tasting_path]
    assert "put" in operations
    assert "delete" in operations
    assert "Tastings" in operations["put"]["tags"]
    assert "Tastings" in operations["delete"]["tags"]
    assert "200" in operations["put"]["responses"]
    assert "204" in operations["delete"]["responses"]

    moderation_path = "/api/v1/brews/{brew_id}/tastings/{tasting_id}"
    assert moderation_path in schema["paths"]
    assert "delete" in schema["paths"][moderation_path]
    assert "204" in schema["paths"][moderation_path]["delete"]["responses"]

    for schema_name in ("CupTastingUpsertIn", "CupTastingOut", "BrewRoundDetailOut"):
        assert schema_name in schema["components"]["schemas"]
