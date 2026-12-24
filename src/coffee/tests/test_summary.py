"""Tests for Phase 7 Group Consumption Summary endpoint (GET /api/v1/summary)."""

from datetime import date
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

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


def _put_tasting(client, headers, brew_id: str, **overrides) -> dict:
    payload = {
        "cup_count": 1,
        "rating": 5,
        "flavor_notes": ["jasmine"],
        "comments": "Clean cup",
        **overrides,
    }
    res = client.put(
        f"/api/v1/brews/{brew_id}/tastings/me",
        data=payload,
        content_type="application/json",
        **headers,
    )
    assert res.status_code == 200
    return res.json()


@pytest.mark.django_db
def test_summary_requires_authentication(client):
    res = client.get("/api/v1/summary")
    assert res.status_code == 401


@pytest.mark.django_db
def test_summary_empty_group(client, alice_headers, default_group):
    res = client.get("/api/v1/summary", **alice_headers)
    assert res.status_code == 200
    payload = res.json()
    assert payload == {
        "group_id": str(default_group.id),
        "from_date": None,
        "to_date": None,
        "total_brews": 0,
        "total_cups": 0,
        "total_tastings": 0,
        "cups_per_user": [],
        "favorite_methods": [],
        "top_rated_coffees": [],
    }


@pytest.mark.django_db
def test_summary_brews_without_tastings(client, alice_headers, default_group):
    coffee = _create_coffee(client, alice_headers)
    _create_brew(client, alice_headers, coffee["id"], method_name="Hario V60")
    _create_brew(client, alice_headers, coffee["id"], method_name="Hario V60")
    _create_brew(client, alice_headers, coffee["id"], method_name="AeroPress")

    res = client.get("/api/v1/summary", **alice_headers)
    assert res.status_code == 200
    payload = res.json()
    assert payload == {
        "group_id": str(default_group.id),
        "from_date": None,
        "to_date": None,
        "total_brews": 3,
        "total_cups": 0,
        "total_tastings": 0,
        "cups_per_user": [],
        "favorite_methods": [
            {"method_name": "Hario V60", "brew_count": 2, "total_cups": 0},
            {"method_name": "AeroPress", "brew_count": 1, "total_cups": 0},
        ],
        "top_rated_coffees": [],
    }


@pytest.mark.django_db
def test_summary_multi_user_methods_and_top_rated_coffees(
    client, alice_headers, bob_headers, auth_headers_factory, default_group
):
    carla_headers = auth_headers_factory(
        uid="uid-carla",
        email="carla.barista@example.com",
        name="Carla Barista",
        picture="https://example.com/avatars/carla.png",
        token="token-carla",
        group=default_group,
    )

    coffee_a = _create_coffee(
        client,
        alice_headers,
        origin="Huila, Colombia",
        roaster="La Palma",
        varietal_or_process="Pink Bourbon / Washed",
        roast_date="2026-12-10",
        bag_image_path="coffee-bags/huila.jpg",
        is_active=True,
    )
    coffee_b = _create_coffee(
        client,
        bob_headers,
        origin="Kirinyaga, Kenya",
        roaster="Tim Wendelboe",
        varietal_or_process="SL28 / Washed",
        roast_date="2026-12-08",
        bag_image_path=None,
        is_active=False,
    )
    coffee_unrated = _create_coffee(
        client,
        alice_headers,
        origin="Antigua, Guatemala",
        roaster="Onyx",
        varietal_or_process="Bourbon / Natural",
        roast_date="2026-12-05",
        is_active=True,
    )

    # Coffee A: 3 brew rounds (2 tasted, 1 untasted), 3 tastings -> avg (5+4+3)/3 = 4.0, cups = 5
    brew_a1 = _create_brew(
        client, alice_headers, coffee_a["id"], method_name="Hario V60", brew_date="2026-12-15"
    )
    brew_a2 = _create_brew(
        client, bob_headers, coffee_a["id"], method_name="AeroPress", brew_date="2026-12-16"
    )
    _create_brew(
        client, alice_headers, coffee_a["id"], method_name="Hario V60", brew_date="2026-12-16"
    )
    _put_tasting(client, alice_headers, brew_a1["id"], cup_count=2, rating=5)
    _put_tasting(client, bob_headers, brew_a1["id"], cup_count=1, rating=4)
    _put_tasting(client, carla_headers, brew_a2["id"], cup_count=2, rating=3)

    # Coffee B (archived): 1 brew round, 2 tastings -> avg (5+4)/2 = 4.5, cups = 3
    brew_b1 = _create_brew(
        client, bob_headers, coffee_b["id"], method_name="AeroPress", brew_date="2026-12-14"
    )
    _put_tasting(client, alice_headers, brew_b1["id"], cup_count=1, rating=5)
    _put_tasting(client, bob_headers, brew_b1["id"], cup_count=2, rating=4)

    # Unrated coffee: 1 brew round (Chemex), 0 tastings
    _create_brew(
        client, carla_headers, coffee_unrated["id"], method_name="Chemex", brew_date="2026-12-14"
    )

    alice = UserProfile.objects.get(firebase_uid="uid-alice")
    bob = UserProfile.objects.get(firebase_uid="uid-bob")
    carla = UserProfile.objects.get(firebase_uid="uid-carla")

    res = client.get("/api/v1/summary", **alice_headers)
    assert res.status_code == 200
    payload = res.json()

    assert payload["group_id"] == str(default_group.id)
    assert payload["total_brews"] == 5
    assert payload["total_cups"] == 8
    assert payload["total_tastings"] == 5

    # Alice: 3 cups / 2 tastings, Bob: 3 cups / 2 tastings (tie-break display_name ASC),
    # Carla: 2 cups / 1 tasting
    assert payload["cups_per_user"] == [
        {
            "user": {
                "id": str(alice.id),
                "display_name": "Alice Roaster",
                "avatar_url": "https://example.com/avatars/alice.png",
            },
            "total_cups": 3,
            "tasting_count": 2,
        },
        {
            "user": {
                "id": str(bob.id),
                "display_name": "Bob Brewer",
                "avatar_url": "https://example.com/avatars/bob.png",
            },
            "total_cups": 3,
            "tasting_count": 2,
        },
        {
            "user": {
                "id": str(carla.id),
                "display_name": "Carla Barista",
                "avatar_url": "https://example.com/avatars/carla.png",
            },
            "total_cups": 2,
            "tasting_count": 1,
        },
    ]

    # AeroPress: 2 brews, 5 cups; Chemex: 1 brew, 0 cups
    # Hario V60: 2 brews, 3 cups (brew_a1 has 2 tastings -> still counted as 1 brew)
    assert payload["favorite_methods"] == [
        {"method_name": "AeroPress", "brew_count": 2, "total_cups": 5},
        {"method_name": "Hario V60", "brew_count": 2, "total_cups": 3},
        {"method_name": "Chemex", "brew_count": 1, "total_cups": 0},
    ]

    # Unrated coffee is excluded; archived coffee_b (4.5) ranks above active coffee_a (4.0)
    assert len(payload["top_rated_coffees"]) == 2
    assert payload["top_rated_coffees"][0] == {
        "coffee_id": coffee_b["id"],
        "origin": "Kirinyaga, Kenya",
        "roaster": "Tim Wendelboe",
        "varietal_or_process": "SL28 / Washed",
        "roast_date": "2026-12-08",
        "bag_image_path": None,
        "is_active": False,
        "brew_count": 1,
        "tasting_count": 2,
        "total_cups": 3,
        "average_rating": pytest.approx(4.5),
    }
    assert payload["top_rated_coffees"][1] == {
        "coffee_id": coffee_a["id"],
        "origin": "Huila, Colombia",
        "roaster": "La Palma",
        "varietal_or_process": "Pink Bourbon / Washed",
        "roast_date": "2026-12-10",
        "bag_image_path": "coffee-bags/huila.jpg",
        "is_active": True,
        "brew_count": 3,
        "tasting_count": 3,
        "total_cups": 5,
        "average_rating": pytest.approx(4.0),
    }


@pytest.mark.django_db
def test_summary_date_range_filtering_and_validation(client, alice_headers, bob_headers):
    coffee_1 = _create_coffee(client, alice_headers, origin="Colombia", roaster="Roaster A")
    coffee_2 = _create_coffee(client, bob_headers, origin="Ethiopia", roaster="Roaster B")

    b_early = _create_brew(
        client, alice_headers, coffee_1["id"], brew_date="2026-12-10", method_name="Chemex"
    )
    b_mid = _create_brew(
        client, bob_headers, coffee_1["id"], brew_date="2026-12-15", method_name="Hario V60"
    )
    b_late = _create_brew(
        client, alice_headers, coffee_2["id"], brew_date="2026-12-20", method_name="AeroPress"
    )

    _put_tasting(client, alice_headers, b_early["id"], cup_count=1, rating=3)
    _put_tasting(client, bob_headers, b_mid["id"], cup_count=2, rating=5)
    _put_tasting(client, alice_headers, b_late["id"], cup_count=4, rating=4)

    # from_date only (inclusive of 2026-12-15)
    from_res = client.get("/api/v1/summary?from_date=2026-12-15", **alice_headers)
    assert from_res.status_code == 200
    from_data = from_res.json()
    assert from_data["from_date"] == "2026-12-15"
    assert from_data["to_date"] is None
    assert from_data["total_brews"] == 2
    assert from_data["total_cups"] == 6
    assert from_data["total_tastings"] == 2
    assert [m["method_name"] for m in from_data["favorite_methods"]] == [
        "AeroPress",
        "Hario V60",
    ]

    # to_date only (inclusive of 2026-12-15)
    to_res = client.get("/api/v1/summary?to_date=2026-12-15", **alice_headers)
    assert to_res.status_code == 200
    to_data = to_res.json()
    assert to_data["from_date"] is None
    assert to_data["to_date"] == "2026-12-15"
    assert to_data["total_brews"] == 2
    assert to_data["total_cups"] == 3
    assert to_data["total_tastings"] == 2
    assert len(to_data["top_rated_coffees"]) == 1
    assert to_data["top_rated_coffees"][0]["coffee_id"] == coffee_1["id"]
    assert to_data["top_rated_coffees"][0]["average_rating"] == pytest.approx(4.0)

    # Bounded inclusive window
    bounded_res = client.get(
        "/api/v1/summary?from_date=2026-12-15&to_date=2026-12-15",
        **alice_headers,
    )
    assert bounded_res.status_code == 200
    bounded = bounded_res.json()
    assert bounded["total_brews"] == 1
    assert bounded["total_cups"] == 2
    assert bounded["total_tastings"] == 1
    assert bounded["favorite_methods"] == [
        {"method_name": "Hario V60", "brew_count": 1, "total_cups": 2}
    ]

    # Non-matching window returns empty aggregates cleanly
    empty_res = client.get(
        "/api/v1/summary?from_date=2026-12-25&to_date=2026-12-30",
        **alice_headers,
    )
    assert empty_res.status_code == 200
    assert empty_res.json()["total_brews"] == 0
    assert empty_res.json()["total_cups"] == 0
    assert empty_res.json()["total_tastings"] == 0
    assert empty_res.json()["cups_per_user"] == []
    assert empty_res.json()["favorite_methods"] == []
    assert empty_res.json()["top_rated_coffees"] == []

    # Inverted date range returns 200 empty summary consistently with /coffees/{id}
    inverted_res = client.get(
        "/api/v1/summary?from_date=2026-12-20&to_date=2026-12-10",
        **alice_headers,
    )
    assert inverted_res.status_code == 200
    assert inverted_res.json()["total_brews"] == 0
    assert inverted_res.json()["cups_per_user"] == []

    # Malformed date parameters return 422
    assert client.get("/api/v1/summary?from_date=not-a-date", **alice_headers).status_code == 422
    assert client.get("/api/v1/summary?to_date=2026-99-99", **alice_headers).status_code == 422


@pytest.mark.django_db
def test_summary_isolates_foreign_group_data(client, alice_headers, default_group):
    other_group = Group.objects.create(name="Club Externo", slug="club-externo")
    foreign_user = UserProfile.objects.create(
        firebase_uid="uid-foreign-summary",
        email="foreign.summary@example.com",
        display_name="Foreign User",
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
        method_name="Syphon",
        grind_size=GrindSize.MEDIUM,
        dose_grams=Decimal("15.00"),
        yield_grams=Decimal("240.00"),
        logged_by=foreign_user,
    )
    CupTasting.objects.create(
        brew_round=foreign_brew,
        taster=foreign_user,
        cup_count=10,
        rating=5,
        flavor_notes=["chocolate"],
    )

    coffee = _create_coffee(client, alice_headers, origin="Cauca, Colombia", roaster="Local")
    brew = _create_brew(client, alice_headers, coffee["id"], method_name="Hario V60")
    _put_tasting(client, alice_headers, brew["id"], cup_count=1, rating=4)

    res = client.get("/api/v1/summary", **alice_headers)
    assert res.status_code == 200
    payload = res.json()
    assert payload["group_id"] == str(default_group.id)
    assert payload["total_brews"] == 1
    assert payload["total_cups"] == 1
    assert payload["total_tastings"] == 1
    assert len(payload["cups_per_user"]) == 1
    assert payload["favorite_methods"] == [
        {"method_name": "Hario V60", "brew_count": 1, "total_cups": 1}
    ]
    assert len(payload["top_rated_coffees"]) == 1
    assert payload["top_rated_coffees"][0]["coffee_id"] == coffee["id"]


@pytest.mark.django_db
def test_summary_has_constant_query_count_without_n_plus_one(
    client, alice_headers, bob_headers, auth_headers_factory, default_group
):
    carla_headers = auth_headers_factory(
        uid="uid-carla-q",
        email="carla.q@example.com",
        name="Carla Q",
        token="token-carla-q",
        group=default_group,
    )

    # Pre-provision Alice's profile so auth executes its steady-state query count
    assert client.get("/api/v1/me", **alice_headers).status_code == 200

    coffee_1 = _create_coffee(client, alice_headers, origin="Coffee 1")
    brew_1 = _create_brew(client, alice_headers, coffee_1["id"], method_name="Hario V60")
    _put_tasting(client, alice_headers, brew_1["id"], cup_count=2, rating=5)

    with CaptureQueriesContext(connection) as small_ctx:
        small_res = client.get("/api/v1/summary", **alice_headers)
    assert small_res.status_code == 200

    # Scale up coffees, brews, users, and tastings significantly
    for idx in range(4):
        c = _create_coffee(client, alice_headers, origin=f"Coffee Extra {idx}")
        b1 = _create_brew(client, bob_headers, c["id"], method_name=f"Method {idx}")
        b2 = _create_brew(client, carla_headers, c["id"], method_name="Hario V60")
        _put_tasting(client, alice_headers, b1["id"], cup_count=1, rating=4)
        _put_tasting(client, bob_headers, b1["id"], cup_count=2, rating=5)
        _put_tasting(client, carla_headers, b2["id"], cup_count=3, rating=3)

    with CaptureQueriesContext(connection) as large_ctx:
        large_res = client.get("/api/v1/summary", **alice_headers)
    assert large_res.status_code == 200
    assert large_res.json()["total_brews"] == 9
    assert large_res.json()["total_tastings"] == 13

    assert len(small_ctx) == len(large_ctx) == 5


def test_openapi_schema_exposes_summary_endpoint_and_schemas(client):
    schema = client.get("/api/v1/openapi.json").json()

    assert "/api/v1/summary" in schema["paths"]
    summary_op = schema["paths"]["/api/v1/summary"]["get"]
    assert "Summary" in summary_op["tags"]

    param_names = {param["name"] for param in summary_op.get("parameters", [])}
    assert {"from_date", "to_date"}.issubset(param_names)

    for schema_name in (
        "GroupSummaryOut",
        "UserCupSummaryOut",
        "MethodSummaryOut",
        "TopRatedCoffeeOut",
    ):
        assert schema_name in schema["components"]["schemas"]
