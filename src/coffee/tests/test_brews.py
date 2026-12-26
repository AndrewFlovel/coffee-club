"""Tests for /api/v1/meta, /api/v1/brews CRUD, 409 coffee delete, and coffee detail facets."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from django.contrib import admin

from coffee.models import BrewRound, CoffeeOfTheWeek, GrindSize, Group, UserProfile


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


def test_admin_registers_brew_round_and_supports_spanish_default():
    assert BrewRound in admin.site._registry


@pytest.mark.django_db
def test_admin_login_page_defaults_to_spanish_and_switches_to_english(client):
    es_res = client.get("/admin/login/")
    assert es_res.status_code == 200
    assert 'lang="es"' in es_res.content.decode()

    en_res = client.get("/admin/login/", HTTP_ACCEPT_LANGUAGE="en")
    assert en_res.status_code == 200
    assert 'lang="en"' in en_res.content.decode()


def test_meta_endpoint_defaults_to_spanish_and_switches_to_english(client):
    es_res = client.get("/api/v1/meta")
    assert es_res.status_code == 200
    es_payload = es_res.json()
    assert es_payload["language"] == "es"
    assert es_payload["default_language"] == "es"
    assert es_payload["supported_languages"] == [
        {"code": "es", "label": "Español"},
        {"code": "en", "label": "English"},
    ]
    assert es_payload["grind_sizes"] == [
        {"value": "extra_coarse", "label": "Extra gruesa"},
        {"value": "coarse", "label": "Gruesa"},
        {"value": "medium_coarse", "label": "Media-gruesa"},
        {"value": "medium", "label": "Media"},
        {"value": "medium_fine", "label": "Media-fina"},
        {"value": "fine", "label": "Fina"},
        {"value": "extra_fine", "label": "Extra fina"},
    ]
    assert es_payload["milk_types"] == [
        {"value": "whole", "label": "Leche entera"},
        {"value": "oat", "label": "Leche de avena"},
        {"value": "almond", "label": "Leche de almendra"},
        {"value": "soy", "label": "Leche de soya"},
        {"value": "lactose_free", "label": "Leche deslactosada"},
    ]
    assert {"label": "Capuchino", "category": "milk"} in es_payload["drink_preparations"]
    assert {"label": "Latte frío", "category": "specialty"} in es_payload["drink_preparations"]
    assert len(es_payload["drink_preparations"]) == 13
    assert es_payload["group_roles"] == [
        {
            "value": "owner",
            "label": "Propietario",
            "description": "Control total del grupo, miembros y archivo.",
        },
        {
            "value": "admin",
            "label": "Administrador",
            "description": "Invita miembros, asigna roles de café y modera contenido.",
        },
        {
            "value": "member",
            "label": "Miembro",
            "description": "Lee el historial y actúa según sus roles de café.",
        },
    ]
    assert es_payload["coffee_roles"] == [
        {
            "value": "coffee_dealer",
            "label": "Proveedor de Café",
            "description": "Registra y gestiona sus cafés de la semana.",
        },
        {
            "value": "coffee_brewer",
            "label": "Preparador / Barista",
            "description": "Registra y gestiona sus rondas de preparación.",
        },
        {
            "value": "coffee_taster",
            "label": "Catador",
            "description": "Registra catas y usa la cata guiada por IA.",
        },
    ]

    en_res = client.get("/api/v1/meta", HTTP_ACCEPT_LANGUAGE="en-US,en;q=0.9")
    assert en_res.status_code == 200
    en_payload = en_res.json()
    assert en_payload["language"] == "en"
    assert en_payload["grind_sizes"] == [
        {"value": "extra_coarse", "label": "Extra Coarse"},
        {"value": "coarse", "label": "Coarse"},
        {"value": "medium_coarse", "label": "Medium-Coarse"},
        {"value": "medium", "label": "Medium"},
        {"value": "medium_fine", "label": "Medium-Fine"},
        {"value": "fine", "label": "Fine"},
        {"value": "extra_fine", "label": "Extra Fine"},
    ]
    assert en_payload["milk_types"] == [
        {"value": "whole", "label": "Whole milk"},
        {"value": "oat", "label": "Oat milk"},
        {"value": "almond", "label": "Almond milk"},
        {"value": "soy", "label": "Soy milk"},
        {"value": "lactose_free", "label": "Lactose-free milk"},
    ]
    assert {"label": "Cappuccino", "category": "milk"} in en_payload["drink_preparations"]
    assert {"label": "Iced Latte", "category": "specialty"} in en_payload["drink_preparations"]
    assert en_payload["group_roles"] == [
        {
            "value": "owner",
            "label": "Owner",
            "description": "Full control over group settings, members, and archiving.",
        },
        {
            "value": "admin",
            "label": "Admin",
            "description": "Invites members, assigns coffee roles, and moderates content.",
        },
        {
            "value": "member",
            "label": "Member",
            "description": "Reads group history and participates based on assigned coffee roles.",
        },
    ]
    assert en_payload["coffee_roles"] == [
        {
            "value": "coffee_dealer",
            "label": "Coffee Dealer",
            "description": "Creates and manages their own coffees of the week.",
        },
        {
            "value": "coffee_brewer",
            "label": "Coffee Brewer",
            "description": "Creates and manages their own brewing rounds.",
        },
        {
            "value": "coffee_taster",
            "label": "Coffee Taster",
            "description": "Logs cup tastings and uses the AI-guided tasting flow.",
        },
    ]

    fallback_res = client.get("/api/v1/meta", HTTP_ACCEPT_LANGUAGE="fr-FR,fr;q=0.9")
    assert fallback_res.status_code == 200
    assert fallback_res.json()["language"] == "es"


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("get", "/api/v1/brews", None),
        (
            "post",
            "/api/v1/brews",
            {
                "coffee_id": str(uuid4()),
                "brew_date": "2026-12-16",
                "method_name": "Hario V60",
                "grind_size": "medium_fine",
                "dose_grams": 15.0,
                "yield_grams": 240.0,
            },
        ),
        ("get", f"/api/v1/brews/{uuid4()}", None),
        ("patch", f"/api/v1/brews/{uuid4()}", {"method_name": "AeroPress"}),
        ("delete", f"/api/v1/brews/{uuid4()}", None),
    ],
)
def test_brew_endpoints_require_authentication(client, method, path, body):
    kwargs = {"data": body, "content_type": "application/json"} if body is not None else {}
    response = getattr(client, method)(path, **kwargs)
    assert response.status_code == 401


@pytest.mark.django_db
def test_create_brew_returns_201_calculates_ratio_and_preserves_image_path(
    client, alice_headers, default_group
):
    coffee = _create_coffee(client, alice_headers)
    image_path = "brew-logs/9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d.jpg"

    response = client.post(
        "/api/v1/brews",
        data={
            "coffee_id": coffee["id"],
            "brew_date": "2026-12-16",
            "method_name": "  Hario V60  ",
            "grind_size": "medium_fine",
            "dose_grams": 15.0,
            "yield_grams": 240.0,
            "brew_image_path": image_path,
        },
        content_type="application/json",
        **alice_headers,
    )

    assert response.status_code == 201
    payload = response.json()
    assert set(payload.keys()) == {
        "id",
        "group_id",
        "coffee_id",
        "brew_date",
        "method_name",
        "with_milk_or_other",
        "drink_preparation",
        "milk_type",
        "grind_size",
        "dose_grams",
        "yield_grams",
        "dose_yield_ratio",
        "brew_image_path",
        "logged_by",
        "total_cups",
        "tasting_count",
        "average_rating",
        "can_edit",
        "can_delete",
        "created_at",
        "updated_at",
    }
    assert payload["group_id"] == str(default_group.id)
    assert payload["coffee_id"] == coffee["id"]
    assert payload["brew_date"] == "2026-12-16"
    assert payload["method_name"] == "Hario V60"
    assert payload["with_milk_or_other"] is False
    assert payload["drink_preparation"] is None
    assert payload["milk_type"] is None
    assert payload["grind_size"] == "medium_fine"
    assert isinstance(payload["dose_grams"], float)
    assert isinstance(payload["yield_grams"], float)
    assert payload["dose_grams"] == 15.0
    assert payload["yield_grams"] == 240.0
    assert payload["dose_yield_ratio"] == "1:16"
    assert payload["brew_image_path"] == image_path
    assert payload["total_cups"] == 0
    assert payload["tasting_count"] == 0
    assert payload["average_rating"] is None

    alice = UserProfile.objects.get(firebase_uid="uid-alice")
    assert payload["logged_by"] == {
        "id": str(alice.id),
        "display_name": "Alice Roaster",
        "avatar_url": "https://example.com/avatars/alice.png",
    }


@pytest.mark.django_db
@pytest.mark.parametrize("grind_size", GrindSize.values)
def test_create_brew_accepts_all_standardized_grind_sizes(client, alice_headers, grind_size):
    coffee = _create_coffee(client, alice_headers)
    brew = _create_brew(
        client,
        alice_headers,
        coffee["id"],
        grind_size=grind_size,
        dose_grams=20.0,
        yield_grams=310.0,
    )
    assert brew["grind_size"] == grind_size
    assert brew["dose_yield_ratio"] == "1:15.5"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "overrides",
    [
        {"grind_size": "super_fine"},
        {"grind_size": "COARSE"},
        {"grind_size": ""},
        {"grind_size": None},
        {"dose_grams": 0},
        {"dose_grams": -5},
        {"dose_grams": 0.05},
        {"dose_grams": 15.123},
        {"dose_grams": 10000},
        {"yield_grams": 0},
        {"yield_grams": -1},
        {"yield_grams": 0.09},
        {"yield_grams": 240.123},
        {"yield_grams": 10000},
        {"method_name": ""},
        {"method_name": "   "},
        {"method_name": "x" * 101},
        {"brew_image_path": ""},
        {"brew_image_path": "   "},
        {"brew_image_path": "a" * 501},
        {"brew_date": "not-a-date"},
        {"coffee_id": "not-a-uuid"},
    ],
)
def test_create_brew_rejects_invalid_inputs_with_422(client, alice_headers, overrides):
    coffee = _create_coffee(client, alice_headers)
    payload = {
        "coffee_id": coffee["id"],
        "brew_date": "2026-12-16",
        "method_name": "V60",
        "grind_size": "medium_fine",
        "dose_grams": 15.0,
        "yield_grams": 240.0,
        **overrides,
    }
    res = client.post(
        "/api/v1/brews",
        data=payload,
        content_type="application/json",
        **alice_headers,
    )
    assert res.status_code == 422


@pytest.mark.django_db
def test_list_brews_ordering_filters_and_group_isolation(
    client, alice_headers, bob_headers, default_group
):
    coffee_a = _create_coffee(client, alice_headers, origin="Huila, Colombia")
    coffee_b = _create_coffee(client, bob_headers, origin="Nyeri, Kenya")

    brew_old = _create_brew(
        client,
        alice_headers,
        coffee_a["id"],
        brew_date="2026-12-14",
        method_name="AeroPress",
    )
    brew_same_early = _create_brew(
        client,
        alice_headers,
        coffee_a["id"],
        brew_date="2026-12-16",
        method_name="Hario V60",
    )
    brew_same_late = _create_brew(
        client,
        bob_headers,
        coffee_b["id"],
        brew_date="2026-12-16",
        method_name="Chemex",
    )

    base_time = datetime(2026, 12, 16, 10, 0, 0, tzinfo=UTC)
    BrewRound.objects.filter(id=brew_same_early["id"]).update(created_at=base_time)
    BrewRound.objects.filter(id=brew_same_late["id"]).update(
        created_at=base_time + timedelta(minutes=5)
    )
    BrewRound.objects.filter(id=brew_old["id"]).update(created_at=base_time + timedelta(minutes=10))

    # Foreign group brew must stay invisible
    other_group = Group.objects.create(name="Otro Club", slug="otro-club")
    foreign_user = UserProfile.objects.create(
        firebase_uid="uid-foreign-brew",
        email="foreign.brew@example.com",
        display_name="Foreign Brewer",
        active_group=other_group,
    )
    foreign_coffee = CoffeeOfTheWeek.objects.create(
        group=other_group,
        origin="Foreign",
        roaster="Foreign Roaster",
        varietal_or_process="Washed",
        roast_date=date(2026, 12, 10),
        created_by=foreign_user,
    )
    foreign_brew = BrewRound.objects.create(
        coffee=foreign_coffee,
        brew_date=date(2026, 12, 16),
        method_name="Kalita",
        grind_size=GrindSize.MEDIUM,
        dose_grams=Decimal("15.00"),
        yield_grams=Decimal("240.00"),
        logged_by=foreign_user,
    )

    all_res = client.get("/api/v1/brews", **alice_headers)
    assert all_res.status_code == 200
    assert [item["id"] for item in all_res.json()] == [
        brew_same_late["id"],
        brew_same_early["id"],
        brew_old["id"],
    ]

    by_coffee = client.get(f"/api/v1/brews?coffee_id={coffee_a['id']}", **alice_headers)
    assert by_coffee.status_code == 200
    assert [item["id"] for item in by_coffee.json()] == [
        brew_same_early["id"],
        brew_old["id"],
    ]

    by_date = client.get("/api/v1/brews?brew_date=2026-12-16", **alice_headers)
    assert by_date.status_code == 200
    assert [item["id"] for item in by_date.json()] == [
        brew_same_late["id"],
        brew_same_early["id"],
    ]

    combined = client.get(
        f"/api/v1/brews?coffee_id={coffee_a['id']}&brew_date=2026-12-16",
        **alice_headers,
    )
    assert combined.status_code == 200
    assert [item["id"] for item in combined.json()] == [brew_same_early["id"]]

    assert client.get(f"/api/v1/brews/{foreign_brew.id}", **alice_headers).status_code == 404
    assert (
        client.post(
            "/api/v1/brews",
            data={
                "coffee_id": str(foreign_coffee.id),
                "brew_date": "2026-12-16",
                "method_name": "V60",
                "grind_size": "medium_fine",
                "dose_grams": 15.0,
                "yield_grams": 240.0,
            },
            content_type="application/json",
            **alice_headers,
        ).status_code
        == 404
    )
    assert client.get("/api/v1/brews?coffee_id=bad-uuid", **alice_headers).status_code == 422
    assert client.get("/api/v1/brews?brew_date=bad-date", **alice_headers).status_code == 422


@pytest.mark.django_db
def test_get_brew_detail_returns_tastings_placeholder_and_allows_group_members(
    client, alice_headers, bob_headers
):
    coffee = _create_coffee(client, alice_headers)
    brew = _create_brew(client, alice_headers, coffee["id"])

    detail = client.get(f"/api/v1/brews/{brew['id']}", **bob_headers)
    assert detail.status_code == 200
    payload = detail.json()
    assert payload["id"] == brew["id"]
    assert payload["tastings"] == []
    assert payload["dose_yield_ratio"] == "1:16"

    assert client.get(f"/api/v1/brews/{uuid4()}", **alice_headers).status_code == 404
    assert client.get("/api/v1/brews/not-a-uuid", **alice_headers).status_code == 422


@pytest.mark.django_db
def test_patch_brew_recalculates_ratio_updates_fields_and_enforces_bilingual_403(
    client, alice_headers, bob_headers
):
    coffee_a = _create_coffee(client, alice_headers, origin="Huila")
    coffee_b = _create_coffee(client, bob_headers, origin="Sidama")
    brew = _create_brew(
        client,
        alice_headers,
        coffee_a["id"],
        brew_image_path="brew-logs/initial.jpg",
    )
    brew_id = brew["id"]

    # Non-owner gets 403 in Spanish by default
    forbidden_es = client.patch(
        f"/api/v1/brews/{brew_id}",
        data={"method_name": "Hijacked"},
        content_type="application/json",
        **bob_headers,
    )
    assert forbidden_es.status_code == 403
    assert (
        forbidden_es.json()["detail"]
        == "Solo quien registró esta ronda de preparación puede actualizarla"
    )

    # Non-owner with preferred_language='en' receives English without Accept-Language header
    client.patch(
        "/api/v1/me",
        data={"preferred_language": "en"},
        content_type="application/json",
        **bob_headers,
    )
    forbidden_pref_en = client.patch(
        f"/api/v1/brews/{brew_id}",
        data={"method_name": "Hijacked"},
        content_type="application/json",
        **bob_headers,
    )
    assert forbidden_pref_en.status_code == 403
    assert (
        forbidden_pref_en.json()["detail"]
        == "Only the user who logged this brew round can update it"
    )

    # Accept-Language overrides preferred_language
    forbidden_header_es = client.patch(
        f"/api/v1/brews/{brew_id}",
        data={"method_name": "Hijacked"},
        content_type="application/json",
        HTTP_ACCEPT_LANGUAGE="es",
        **bob_headers,
    )
    assert forbidden_header_es.status_code == 403
    assert (
        forbidden_header_es.json()["detail"]
        == "Solo quien registró esta ronda de preparación puede actualizarla"
    )

    # Owner partial update recalculates dose_yield_ratio and updates fields
    patched = client.patch(
        f"/api/v1/brews/{brew_id}",
        data={
            "coffee_id": coffee_b["id"],
            "method_name": "  Origami  ",
            "grind_size": "coarse",
            "dose_grams": 20.0,
            "yield_grams": 310.0,
            "brew_image_path": None,
        },
        content_type="application/json",
        **alice_headers,
    )
    assert patched.status_code == 200
    data = patched.json()
    assert data["coffee_id"] == coffee_b["id"]
    assert data["method_name"] == "Origami"
    assert data["grind_size"] == "coarse"
    assert data["dose_grams"] == 20.0
    assert data["yield_grams"] == 310.0
    assert data["dose_yield_ratio"] == "1:15.5"
    assert data["brew_image_path"] is None

    db_brew = BrewRound.objects.get(id=brew_id)
    assert db_brew.dose_yield_ratio == "1:15.5"
    assert str(db_brew.coffee_id) == coffee_b["id"]

    # Rejects explicit null on non-nullable fields and invalid grind_size
    for bad_payload in (
        {"grind_size": "invalid"},
        {"grind_size": None},
        {"dose_grams": 0},
        {"dose_grams": None},
        {"yield_grams": None},
        {"method_name": "   "},
        {"coffee_id": None},
    ):
        bad_res = client.patch(
            f"/api/v1/brews/{brew_id}",
            data=bad_payload,
            content_type="application/json",
            **alice_headers,
        )
        assert bad_res.status_code == 422

    assert (
        client.patch(
            f"/api/v1/brews/{uuid4()}",
            data={"method_name": "V60"},
            content_type="application/json",
            **alice_headers,
        ).status_code
        == 404
    )


@pytest.mark.django_db
def test_delete_brew_enforces_ownership_and_deletes_coffee_after_unblocking(
    client, alice_headers, bob_headers
):
    coffee = _create_coffee(client, alice_headers)
    brew = _create_brew(client, bob_headers, coffee["id"])

    # Real (unmocked) 409 Conflict when deleting coffee with an existing brew round
    conflict_es = client.delete(f"/api/v1/coffees/{coffee['id']}", **alice_headers)
    assert conflict_es.status_code == 409
    assert conflict_es.json()["code"] == "coffee_delete_conflict"
    assert "is_active=false" in conflict_es.json()["detail"]
    assert "No se puede eliminar" in conflict_es.json()["detail"]

    conflict_en = client.delete(
        f"/api/v1/coffees/{coffee['id']}",
        HTTP_ACCEPT_LANGUAGE="en",
        **alice_headers,
    )
    assert conflict_en.status_code == 409
    assert conflict_en.json()["code"] == "coffee_delete_conflict"
    assert "Cannot delete coffee with existing brew rounds" in conflict_en.json()["detail"]

    # Alice cannot delete Bob's brew round
    forbidden_brew = client.delete(f"/api/v1/brews/{brew['id']}", **alice_headers)
    assert forbidden_brew.status_code == 403
    assert (
        forbidden_brew.json()["detail"]
        == "Solo quien registró esta ronda de preparación puede eliminarla"
    )

    # Bob deletes his own brew round
    deleted_brew = client.delete(f"/api/v1/brews/{brew['id']}", **bob_headers)
    assert deleted_brew.status_code == 204
    assert not BrewRound.objects.filter(id=brew["id"]).exists()

    # Now Alice can delete the coffee cleanly
    deleted_coffee = client.delete(f"/api/v1/coffees/{coffee['id']}", **alice_headers)
    assert deleted_coffee.status_code == 204
    assert not CoffeeOfTheWeek.objects.filter(id=coffee["id"]).exists()


@pytest.mark.django_db
def test_coffee_detail_enriches_brew_count_can_delete_facets_and_author_filters(
    client, alice_headers, bob_headers
):
    coffee = _create_coffee(client, alice_headers)
    coffee_id = coffee["id"]

    # Initially deletable by owner
    initial_detail = client.get(f"/api/v1/coffees/{coffee_id}", **alice_headers).json()
    assert initial_detail["brew_count"] == 0
    assert initial_detail["can_delete"] is True

    # Alice logs two brews, Bob logs one brew on the same coffee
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

    # Alice sees group-wide brew_count=3, can_delete=False, and her 2 authored brews
    alice_detail = client.get(f"/api/v1/coffees/{coffee_id}", **alice_headers).json()
    assert alice_detail["brew_count"] == 3
    assert alice_detail["can_delete"] is False
    assert [item["id"] for item in alice_detail["participated_brews"]] == [
        alice_v60["id"],
        alice_aero["id"],
    ]
    assert alice_detail["filters"]["available_methods"] == ["AeroPress", "Hario V60"]
    assert alice_detail["filters"]["available_grind_sizes"] == ["fine", "medium_fine"]
    assert alice_detail["filters"]["date_range"] == {
        "min_date": "2026-12-12",
        "max_date": "2026-12-16",
    }

    # Bob sees only his own authored brew (Chemex) in Phase 5, but group brew_count=3
    bob_detail = client.get(f"/api/v1/coffees/{coffee_id}", **bob_headers).json()
    assert bob_detail["brew_count"] == 3
    assert bob_detail["can_delete"] is False
    assert [item["id"] for item in bob_detail["participated_brews"]] == [bob_chemex["id"]]

    # Filtering narrows participated_brews while keeping available facets intact
    filtered = client.get(
        f"/api/v1/coffees/{coffee_id}"
        "?search=v60&method_name=hario%20v60&grind_size=medium_fine"
        "&from_date=2026-12-15&to_date=2026-12-16",
        **alice_headers,
    )
    assert filtered.status_code == 200
    filtered_payload = filtered.json()
    assert [item["id"] for item in filtered_payload["participated_brews"]] == [alice_v60["id"]]
    assert filtered_payload["filters"]["applied"] == {
        "search": "v60",
        "method_name": "hario v60",
        "grind_size": "medium_fine",
        "from_date": "2026-12-15",
        "to_date": "2026-12-16",
    }
    assert filtered_payload["filters"]["available_methods"] == ["AeroPress", "Hario V60"]
    assert filtered_payload["filters"]["available_grind_sizes"] == ["fine", "medium_fine"]

    # Invalid grind_size filter returns 422
    bad_grind = client.get(
        f"/api/v1/coffees/{coffee_id}?grind_size=super_fine",
        **alice_headers,
    )
    assert bad_grind.status_code == 422


def test_openapi_schema_exposes_meta_brew_endpoints_and_i18n_schemas(client):
    schema = client.get("/api/v1/openapi.json").json()

    assert "/api/v1/meta" in schema["paths"]
    assert "Meta" in schema["paths"]["/api/v1/meta"]["get"]["tags"]

    assert "/api/v1/brews" in schema["paths"]
    brews_path = schema["paths"]["/api/v1/brews"]
    assert "get" in brews_path
    assert "post" in brews_path
    assert "Brews" in brews_path["get"]["tags"]
    assert "Brews" in brews_path["post"]["tags"]
    assert "201" in brews_path["post"]["responses"]

    assert "/api/v1/brews/{brew_id}" in schema["paths"]
    brew_detail_path = schema["paths"]["/api/v1/brews/{brew_id}"]
    assert "get" in brew_detail_path
    assert "patch" in brew_detail_path
    assert "delete" in brew_detail_path
    assert "204" in brew_detail_path["delete"]["responses"]

    for schema_name in (
        "ApiMetaOut",
        "LanguageOptionOut",
        "ChoiceOptionOut",
        "DrinkPreparationOptionOut",
        "BrewRoundIn",
        "BrewRoundPatchIn",
        "BrewRoundOut",
        "BrewRoundDetailOut",
        "GrindSize",
        "MilkType",
        "Language",
    ):
        assert schema_name in schema["components"]["schemas"]


@pytest.mark.django_db
def test_milk_and_specialty_brew_crud_validation_filtering_and_search(
    client, alice_headers
):
    coffee = _create_coffee(client, alice_headers)

    # Create classic milk brew (Cappuccino with oat milk)
    capuchino = _create_brew(
        client,
        alice_headers,
        coffee["id"],
        method_name="Espresso",
        with_milk_or_other=True,
        drink_preparation="  Capuchino  ",
        milk_type="oat",
        grind_size="fine",
        dose_grams=18.0,
        yield_grams=36.0,
    )
    assert capuchino["with_milk_or_other"] is True
    assert capuchino["drink_preparation"] == "Capuchino"
    assert capuchino["milk_type"] == "oat"
    assert capuchino["dose_yield_ratio"] == "1:2"

    # Create non-milk specialty brew (Espresso Tonic without milk)
    tonic = _create_brew(
        client,
        alice_headers,
        coffee["id"],
        method_name="Espresso",
        with_milk_or_other=True,
        drink_preparation="Espresso Tonic",
        milk_type=None,
        grind_size="fine",
        dose_grams=18.0,
        yield_grams=40.0,
    )
    assert tonic["with_milk_or_other"] is True
    assert tonic["drink_preparation"] == "Espresso Tonic"
    assert tonic["milk_type"] is None

    # Create standard filter brew
    v60 = _create_brew(client, alice_headers, coffee["id"], method_name="Hario V60")
    assert v60["with_milk_or_other"] is False

    # Reject invalid combinations on POST with 422
    for bad_overrides in (
        {"with_milk_or_other": True, "drink_preparation": None},
        {"with_milk_or_other": True, "drink_preparation": "   "},
        {"with_milk_or_other": False, "drink_preparation": "Latte"},
        {"with_milk_or_other": False, "milk_type": "oat"},
        {"with_milk_or_other": True, "drink_preparation": "Latte", "milk_type": "coconut"},
    ):
        res = client.post(
            "/api/v1/brews",
            data={
                "coffee_id": coffee["id"],
                "brew_date": "2026-12-16",
                "method_name": "Espresso",
                "grind_size": "fine",
                "dose_grams": 18.0,
                "yield_grams": 36.0,
                **bad_overrides,
            },
            content_type="application/json",
            **alice_headers,
        )
        assert res.status_code == 422

    # Filter list endpoint by with_milk_or_other
    only_milk = client.get("/api/v1/brews?with_milk_or_other=true", **alice_headers)
    assert only_milk.status_code == 200
    assert {item["id"] for item in only_milk.json()} == {capuchino["id"], tonic["id"]}

    only_black = client.get("/api/v1/brews?with_milk_or_other=false", **alice_headers)
    assert only_black.status_code == 200
    assert [item["id"] for item in only_black.json()] == [v60["id"]]

    # Coffee detail ?search= matches drink_preparation
    search_cap = client.get(
        f"/api/v1/coffees/{coffee['id']}?search=capuchino",
        **alice_headers,
    )
    assert search_cap.status_code == 200
    assert [item["id"] for item in search_cap.json()["participated_brews"]] == [capuchino["id"]]

    # PATCH validation guards (localized 422)
    missing_prep_patch = client.patch(
        f"/api/v1/brews/{v60['id']}",
        data={"with_milk_or_other": True},
        content_type="application/json",
        **alice_headers,
    )
    assert missing_prep_patch.status_code == 422
    assert "Con leche u otros" in missing_prep_patch.json()["detail"]

    disallowed_patch_en = client.patch(
        f"/api/v1/brews/{v60['id']}",
        data={"drink_preparation": "Latte"},
        content_type="application/json",
        HTTP_ACCEPT_LANGUAGE="en",
        **alice_headers,
    )
    assert disallowed_patch_en.status_code == 422
    assert "with_milk_or_other is false" in disallowed_patch_en.json()["detail"]

    # PATCH toggles ON, updates milk_type, then toggles OFF clearing drink_preparation/milk_type
    toggled_on = client.patch(
        f"/api/v1/brews/{v60['id']}",
        data={
            "with_milk_or_other": True,
            "drink_preparation": "Flat White",
            "milk_type": "whole",
        },
        content_type="application/json",
        **alice_headers,
    )
    assert toggled_on.status_code == 200
    assert toggled_on.json()["with_milk_or_other"] is True
    assert toggled_on.json()["drink_preparation"] == "Flat White"
    assert toggled_on.json()["milk_type"] == "whole"

    toggled_off = client.patch(
        f"/api/v1/brews/{v60['id']}",
        data={"with_milk_or_other": False},
        content_type="application/json",
        **alice_headers,
    )
    assert toggled_off.status_code == 200
    assert toggled_off.json()["with_milk_or_other"] is False
    assert toggled_off.json()["drink_preparation"] is None
    assert toggled_off.json()["milk_type"] is None
