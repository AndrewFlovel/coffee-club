"""End-to-end tests covering MVP Acceptance Criteria 1-5 from Section 8 of the spec."""

import json
from types import SimpleNamespace

import pytest

from coffee.models import CupTasting, UserProfile


class _StubBucket:
    def create_signed_upload_url(self, object_path: str) -> dict[str, str]:
        token = "acceptance-signed-token"
        return {
            "signed_url": (
                f"https://test-project.supabase.co/storage/v1/upload/sign/"
                f"coffee-bags/{object_path}?token={token}"
            ),
            "token": token,
            "path": object_path,
        }


class _StubSupabaseClient:
    def __init__(self) -> None:
        self.storage = SimpleNamespace(from_=lambda bucket: _StubBucket())


@pytest.mark.django_db
def test_mvp_acceptance_criteria_1_through_5(
    client,
    alice_headers,
    bob_headers,
    monkeypatch,
):
    # AC1: Unauthenticated requests return 401; valid token auto-creates and reuses UserProfile.
    unauth = client.get("/api/v1/me")
    assert unauth.status_code == 401

    first_me = client.get("/api/v1/me", **alice_headers)
    assert first_me.status_code == 200
    assert UserProfile.objects.count() == 1

    second_me = client.get("/api/v1/me", **alice_headers)
    assert second_me.status_code == 200
    assert second_me.json()["id"] == first_me.json()["id"]
    assert UserProfile.objects.count() == 1

    # AC5: Signed upload URL returns {bucket}/{object_path} stored as-is on CoffeeOfTheWeek.
    monkeypatch.setattr(
        "coffee.services.storage.get_supabase_client",
        lambda: _StubSupabaseClient(),
    )
    upload_res = client.post(
        "/api/v1/uploads/signed-url",
        data=json.dumps(
            {
                "bucket": "coffee-bags",
                "filename": "../../untrusted/bag.jpg",
                "content_type": "image/jpeg",
            }
        ),
        content_type="application/json",
        **alice_headers,
    )
    assert upload_res.status_code == 200
    upload_payload = upload_res.json()
    assert upload_payload["path"].startswith("coffee-bags/")
    assert upload_payload["path"].endswith(".jpg")
    assert upload_payload["signed_url"].startswith("https://")
    assert upload_payload["token"] == "acceptance-signed-token"

    coffee_res = client.post(
        "/api/v1/coffees",
        data=json.dumps(
            {
                "origin": "Huila, Colombia",
                "roaster": "Dak Coffee Roasters",
                "varietal_or_process": "Pink Bourbon / Washed",
                "roast_date": "2026-12-10",
                "bag_image_path": upload_payload["path"],
                "is_active": True,
            }
        ),
        content_type="application/json",
        **alice_headers,
    )
    assert coffee_res.status_code == 201
    coffee_id = coffee_res.json()["id"]
    assert coffee_res.json()["bag_image_path"] == upload_payload["path"]

    # AC2: Invalid grind_size returns 422; dose_yield_ratio persists on create & update.
    bad_grind_res = client.post(
        "/api/v1/brews",
        data=json.dumps(
            {
                "coffee_id": coffee_id,
                "brew_date": "2026-12-16",
                "method_name": "Hario V60",
                "grind_size": "ultra_sandy",
                "dose_grams": 15.0,
                "yield_grams": 240.0,
            }
        ),
        content_type="application/json",
        **alice_headers,
    )
    assert bad_grind_res.status_code == 422

    brew_res = client.post(
        "/api/v1/brews",
        data=json.dumps(
            {
                "coffee_id": coffee_id,
                "brew_date": "2026-12-16",
                "method_name": "Hario V60",
                "grind_size": "medium_fine",
                "dose_grams": 15.0,
                "yield_grams": 240.0,
            }
        ),
        content_type="application/json",
        **alice_headers,
    )
    assert brew_res.status_code == 201
    brew_id = brew_res.json()["id"]
    assert brew_res.json()["dose_yield_ratio"] == "1:16"

    patch_brew_res = client.patch(
        f"/api/v1/brews/{brew_id}",
        data=json.dumps({"yield_grams": 232.5}),
        content_type="application/json",
        **alice_headers,
    )
    assert patch_brew_res.status_code == 200
    assert patch_brew_res.json()["dose_yield_ratio"] == "1:15.5"

    # AC3: Repeated PUT /tastings/me updates in place with a single row; invalid rating -> 422.
    for invalid_rating in (0, 6):
        bad_rating = client.put(
            f"/api/v1/brews/{brew_id}/tastings/me",
            data=json.dumps({"cup_count": 1, "rating": invalid_rating}),
            content_type="application/json",
            **bob_headers,
        )
        assert bad_rating.status_code == 422

    first_tasting = client.put(
        f"/api/v1/brews/{brew_id}/tastings/me",
        data=json.dumps(
            {
                "cup_count": 1,
                "rating": 4,
                "flavor_notes": ["jasmine"],
                "comments": "Bright acidity",
            }
        ),
        content_type="application/json",
        **bob_headers,
    )
    assert first_tasting.status_code == 200

    second_tasting = client.put(
        f"/api/v1/brews/{brew_id}/tastings/me",
        data=json.dumps(
            {
                "cup_count": 2,
                "rating": 5,
                "flavor_notes": ["jasmine", "white peach"],
                "comments": "Even sweeter after cooling",
            }
        ),
        content_type="application/json",
        **bob_headers,
    )
    assert second_tasting.status_code == 200
    assert second_tasting.json()["id"] == first_tasting.json()["id"]
    assert second_tasting.json()["cup_count"] == 2
    assert second_tasting.json()["rating"] == 5
    assert CupTasting.objects.count() == 1

    # AC4: Non-owner PATCH/DELETE -> 403; owner DELETE on coffee with brews -> 409 Conflict.
    assert (
        client.patch(
            f"/api/v1/coffees/{coffee_id}",
            data=json.dumps({"is_active": False}),
            content_type="application/json",
            **bob_headers,
        ).status_code
        == 403
    )
    assert client.delete(f"/api/v1/coffees/{coffee_id}", **bob_headers).status_code == 403
    assert (
        client.patch(
            f"/api/v1/brews/{brew_id}",
            data=json.dumps({"method_name": "Chemex"}),
            content_type="application/json",
            **bob_headers,
        ).status_code
        == 403
    )
    assert client.delete(f"/api/v1/brews/{brew_id}", **bob_headers).status_code == 403

    conflict_delete = client.delete(f"/api/v1/coffees/{coffee_id}", **alice_headers)
    assert conflict_delete.status_code == 409
