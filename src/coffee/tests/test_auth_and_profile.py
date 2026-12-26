"""Tests for Group/UserProfile models, Firebase auth, and /api/v1/me endpoints."""

from importlib import import_module
from unittest.mock import MagicMock, patch

import pytest
from django.apps import apps
from django.contrib import admin
from django.utils import translation
from firebase_admin import auth as firebase_auth

from coffee.auth import get_firebase_app, humanize_email_local_part, resolve_credentials_path
from coffee.models import (
    DEFAULT_GROUP_NAME,
    DEFAULT_GROUP_SLUG,
    Group,
    GroupInvite,
    GroupMembership,
    GroupRole,
    UserProfile,
    all_coffee_roles,
)


@pytest.mark.django_db
def test_models_use_default_coffee_table_names():
    assert Group._meta.db_table == "coffee_group"
    assert UserProfile._meta.db_table == "coffee_userprofile"


@pytest.mark.django_db
def test_default_group_is_seeded_by_migration(default_group):
    assert default_group.slug == DEFAULT_GROUP_SLUG
    assert default_group.name == DEFAULT_GROUP_NAME


@pytest.mark.django_db
def test_seed_migration_is_idempotent_and_reversible():
    seed_migration = import_module("coffee.migrations.0002_seed_default_group")

    seed_migration.seed_default_group(apps, None)
    assert Group.objects.filter(slug=DEFAULT_GROUP_SLUG).count() == 1

    seed_migration.unseed_default_group(apps, None)
    assert Group.objects.filter(slug=DEFAULT_GROUP_SLUG).count() == 0

    seed_migration.seed_default_group(apps, None)
    assert Group.objects.filter(slug=DEFAULT_GROUP_SLUG).count() == 1


@pytest.mark.django_db
def test_spanish_default_group_migration_is_idempotent_and_reversible(default_group):
    spanish_migration = import_module("coffee.migrations.0005_spanish_default_group_name")

    assert default_group.name == "Club de Café"

    spanish_migration.revert_default_group_to_english(apps, None)
    default_group.refresh_from_db()
    assert default_group.name == "Default Coffee Club"

    spanish_migration.rename_default_group_to_spanish(apps, None)
    spanish_migration.rename_default_group_to_spanish(apps, None)
    default_group.refresh_from_db()
    assert default_group.name == "Club de Café"


@pytest.mark.django_db
def test_group_deletion_sets_active_group_null_and_cascades_membership(default_group):
    user = UserProfile.objects.create(
        firebase_uid="uid-set-null",
        email="setnull@example.com",
        display_name="Set Null User",
        active_group=default_group,
    )
    membership = GroupMembership.objects.create(
        group=default_group,
        user=user,
        group_role=GroupRole.MEMBER,
        coffee_roles=all_coffee_roles(),
    )
    membership_id = membership.id

    default_group.delete()

    user.refresh_from_db()
    assert user.active_group_id is None
    assert not GroupMembership.objects.filter(id=membership_id).exists()


@pytest.mark.django_db
@pytest.mark.parametrize("method", ["get", "patch"])
def test_me_requires_authorization_header(client, method):
    response = getattr(client, method)("/api/v1/me")
    assert response.status_code == 401


@pytest.mark.django_db
@pytest.mark.parametrize(
    "auth_header",
    [
        "Basic dXNlcjpwYXNz",
        "Bearer ",
        "Bearer",
    ],
)
def test_me_rejects_malformed_or_empty_bearer_headers(client, mock_firebase_auth, auth_header):
    response = client.get("/api/v1/me", HTTP_AUTHORIZATION=auth_header)
    assert response.status_code == 401


@pytest.mark.django_db
@pytest.mark.parametrize(
    "exc",
    [
        firebase_auth.InvalidIdTokenError("invalid"),
        firebase_auth.ExpiredIdTokenError("expired", cause=None),
        firebase_auth.RevokedIdTokenError("revoked"),
        firebase_auth.UserDisabledError("disabled"),
        ValueError("malformed token"),
    ],
)
def test_me_returns_401_for_invalid_expired_revoked_or_disabled_tokens(
    client, mock_firebase_auth, exc
):
    mock_firebase_auth.register_error("bad-token", exc)

    response = client.get("/api/v1/me", HTTP_AUTHORIZATION="Bearer bad-token")

    assert response.status_code == 401
    assert response.json() == {
        "detail": "Token de Firebase inválido o expirado",
        "code": "invalid_firebase_token",
    }

    en_response = client.get(
        "/api/v1/me",
        HTTP_AUTHORIZATION="Bearer bad-token",
        HTTP_ACCEPT_LANGUAGE="en",
    )
    assert en_response.status_code == 401
    assert en_response.json() == {
        "detail": "Invalid or expired Firebase token",
        "code": "invalid_firebase_token",
    }


@pytest.mark.django_db
@pytest.mark.parametrize(
    "claims",
    [
        {"email": "missing.uid@example.com"},
        {"uid": "uid-no-email"},
        {"uid": "", "email": "empty.uid@example.com"},
        {"uid": "uid-blank-email", "email": "   "},
    ],
)
def test_me_returns_401_when_token_lacks_uid_or_email(client, mock_firebase_auth, claims):
    mock_firebase_auth.register_token("incomplete-token", claims)

    response = client.get("/api/v1/me", HTTP_AUTHORIZATION="Bearer incomplete-token")

    assert response.status_code == 401
    assert response.json() == {
        "detail": "Token de Firebase inválido o expirado",
        "code": "invalid_firebase_token",
    }


@pytest.mark.django_db
def test_me_returns_503_when_certificate_fetch_fails(client, mock_firebase_auth):
    mock_firebase_auth.register_error(
        "cert-error-token",
        firebase_auth.CertificateFetchError("Google certs unreachable", cause=None),
    )

    response = client.get("/api/v1/me", HTTP_AUTHORIZATION="Bearer cert-error-token")

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Servicio de autenticación no disponible",
        "code": "auth_unavailable",
    }

    en_response = client.get(
        "/api/v1/me",
        HTTP_AUTHORIZATION="Bearer cert-error-token",
        HTTP_ACCEPT_LANGUAGE="en",
    )
    assert en_response.status_code == 503
    assert en_response.json() == {
        "detail": "Authentication service unavailable",
        "code": "auth_unavailable",
    }


@pytest.mark.django_db
def test_first_authenticated_request_provisions_profile_with_claims(
    client, mock_firebase_auth, auth_headers_factory, default_group
):
    headers = auth_headers_factory(
        uid="fB9xK2mQpL7vR4nW8tY1zA3cE6hJ",
        email="Andres.Flores@example.com",
        name="Andres Flores",
        picture="https://lh3.googleusercontent.com/a/example-avatar",
        token="andres-token",
    )

    response = client.get("/api/v1/me", **headers)

    assert response.status_code == 200
    payload = response.json()
    assert payload["firebase_uid"] == "fB9xK2mQpL7vR4nW8tY1zA3cE6hJ"
    assert payload["email"] == "andres.flores@example.com"
    assert payload["display_name"] == "Andres Flores"
    assert payload["avatar_url"] == "https://lh3.googleusercontent.com/a/example-avatar"
    assert payload["preferred_language"] == "es"
    assert payload["knowledge_level"] == 0
    assert payload["is_platform_admin"] is False
    assert payload["active_group"] is None
    assert payload["active_membership"] is None
    assert payload["memberships"] == []
    assert payload["pending_invites_count"] == 0
    assert "default_group" not in payload
    assert "created_at" in payload
    assert "updated_at" in payload

    assert len(mock_firebase_auth.calls) == 1
    called_token, called_kwargs = mock_firebase_auth.calls[0]
    assert called_token == "andres-token"
    assert called_kwargs["check_revoked"] is True
    assert UserProfile.objects.count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("email", "name_claim", "expected_display_name"),
    [
        ("andres.flores@example.com", None, "Andres Flores"),
        ("mary_jane-watson@example.com", None, "Mary Jane Watson"),
        ("a..b__c--d@example.com", None, "A B C D"),
        ("john.doe@example.com", "   ", "John Doe"),
    ],
)
def test_display_name_falls_back_to_humanized_email_local_part(
    client, auth_headers_factory, email, name_claim, expected_display_name
):
    headers = auth_headers_factory(
        uid=f"uid-{email}",
        email=email,
        name=name_claim,
    )

    response = client.get("/api/v1/me", **headers)

    assert response.status_code == 200
    data = response.json()
    assert data["display_name"] == expected_display_name
    assert data["avatar_url"] is None


def test_humanize_email_local_part_handles_punctuation_only_local_part():
    assert humanize_email_local_part("...@example.com") == "..."
    assert humanize_email_local_part("@example.com") == "Miembro del Club de Café"
    with translation.override("en"):
        assert humanize_email_local_part("@example.com") == "Coffee Club Member"


@pytest.mark.django_db
def test_subsequent_requests_reuse_existing_profile_and_preserve_edits(
    client, auth_headers_factory
):
    headers = auth_headers_factory(
        uid="uid-reuse",
        email="reuse.user@example.com",
        name="Original Name",
        picture="https://example.com/original.png",
    )

    first = client.get("/api/v1/me", **headers)
    assert first.status_code == 200
    profile_id = first.json()["id"]

    patched = client.patch(
        "/api/v1/me",
        data={"display_name": "Custom Name"},
        content_type="application/json",
        **headers,
    )
    assert patched.status_code == 200
    assert patched.json()["display_name"] == "Custom Name"

    second = client.get("/api/v1/me", **headers)
    assert second.status_code == 200
    assert second.json()["id"] == profile_id
    assert second.json()["display_name"] == "Custom Name"
    assert UserProfile.objects.filter(firebase_uid="uid-reuse").count() == 1


@pytest.mark.django_db
def test_patch_me_updates_fields_independently_and_allows_clearing_avatar(client, alice_headers):
    initial = client.get("/api/v1/me", **alice_headers).json()

    # Update display_name only
    res_name = client.patch(
        "/api/v1/me",
        data={"display_name": "  Alice Updated  "},
        content_type="application/json",
        **alice_headers,
    )
    assert res_name.status_code == 200
    assert res_name.json()["display_name"] == "Alice Updated"
    assert res_name.json()["avatar_url"] == initial["avatar_url"]

    # Update avatar_url only
    res_avatar = client.patch(
        "/api/v1/me",
        data={"avatar_url": "https://cdn.example.com/new-avatar.jpg"},
        content_type="application/json",
        **alice_headers,
    )
    assert res_avatar.status_code == 200
    assert res_avatar.json()["display_name"] == "Alice Updated"
    assert res_avatar.json()["avatar_url"] == "https://cdn.example.com/new-avatar.jpg"

    # Update both
    res_both = client.patch(
        "/api/v1/me",
        data={
            "display_name": "Alice Final",
            "avatar_url": "https://cdn.example.com/final.png",
        },
        content_type="application/json",
        **alice_headers,
    )
    assert res_both.status_code == 200
    assert res_both.json()["display_name"] == "Alice Final"
    assert res_both.json()["avatar_url"] == "https://cdn.example.com/final.png"

    # Clear avatar_url explicitly with null
    res_clear = client.patch(
        "/api/v1/me",
        data={"avatar_url": None},
        content_type="application/json",
        **alice_headers,
    )
    assert res_clear.status_code == 200
    assert res_clear.json()["display_name"] == "Alice Final"
    assert res_clear.json()["avatar_url"] is None

    # Empty patch payload is a safe no-op
    res_noop = client.patch(
        "/api/v1/me",
        data={},
        content_type="application/json",
        **alice_headers,
    )
    assert res_noop.status_code == 200
    assert res_noop.json()["display_name"] == "Alice Final"
    assert res_noop.json()["avatar_url"] is None


@pytest.mark.django_db
@pytest.mark.parametrize(
    "payload",
    [
        {"display_name": "   "},
        {"display_name": ""},
        {"display_name": None},
        {"display_name": "x" * 151},
        {"preferred_language": "fr"},
        {"preferred_language": ""},
        {"preferred_language": None},
        {"knowledge_level": -1},
        {"knowledge_level": 6},
        {"knowledge_level": None},
        {"knowledge_level": True},
        {"knowledge_level": False},
        {"knowledge_level": 2.5},
        {"knowledge_level": "expert"},
        {"avatar_url": "not-a-url"},
        {"avatar_url": "javascript:alert(1)"},
        {"avatar_url": f"https://example.com/{'a' * 190}"},
    ],
)
def test_patch_me_rejects_invalid_inputs_with_422(client, alice_headers, payload):
    response = client.patch(
        "/api/v1/me",
        data=payload,
        content_type="application/json",
        **alice_headers,
    )
    assert response.status_code == 422


@pytest.mark.django_db
def test_patch_me_updates_preferred_language_es_and_en(client, alice_headers):
    initial = client.get("/api/v1/me", **alice_headers)
    assert initial.status_code == 200
    assert initial.json()["preferred_language"] == "es"

    to_en = client.patch(
        "/api/v1/me",
        data={"preferred_language": "en"},
        content_type="application/json",
        **alice_headers,
    )
    assert to_en.status_code == 200
    assert to_en.json()["preferred_language"] == "en"

    persisted = client.get("/api/v1/me", **alice_headers)
    assert persisted.json()["preferred_language"] == "en"

    to_es = client.patch(
        "/api/v1/me",
        data={"preferred_language": "es"},
        content_type="application/json",
        **alice_headers,
    )
    assert to_es.status_code == 200
    assert to_es.json()["preferred_language"] == "es"


@pytest.mark.django_db
@pytest.mark.parametrize("level", [0, 1, 2, 3, 4, 5])
def test_patch_me_updates_knowledge_level_0_to_5(client, alice_headers, level):
    res = client.patch(
        "/api/v1/me",
        data={"knowledge_level": level},
        content_type="application/json",
        **alice_headers,
    )
    assert res.status_code == 200
    assert res.json()["knowledge_level"] == level

    persisted = client.get("/api/v1/me", **alice_headers)
    assert persisted.status_code == 200
    assert persisted.json()["knowledge_level"] == level


def test_get_firebase_app_initializes_from_inline_json_path_or_adc(settings):
    json_creds = '{"type": "service_account", "project_id": "demo"}'
    settings.GOOGLE_APPLICATION_CREDENTIALS = json_creds
    settings.FIREBASE_PROJECT_ID = "coffee-proj"

    with (
        patch("coffee.auth.firebase_admin.get_app", side_effect=ValueError("uninitialized")),
        patch("coffee.auth.credentials.Certificate", return_value="json-cert") as cert_mock,
        patch("coffee.auth.firebase_admin.initialize_app", return_value="app-1") as init_mock,
    ):
        assert get_firebase_app() == "app-1"
        cert_mock.assert_called_once_with({"type": "service_account", "project_id": "demo"})
        init_mock.assert_called_once_with(
            credential="json-cert", options={"projectId": "coffee-proj"}
        )

    settings.GOOGLE_APPLICATION_CREDENTIALS = "/secrets/firebase.json"
    with (
        patch("coffee.auth.firebase_admin.get_app", side_effect=ValueError("uninitialized")),
        patch("coffee.auth.credentials.Certificate", return_value="path-cert") as cert_mock,
        patch("coffee.auth.firebase_admin.initialize_app", return_value="app-2") as init_mock,
    ):
        assert get_firebase_app() == "app-2"
        cert_mock.assert_called_once_with("/secrets/firebase.json")
        init_mock.assert_called_once_with(
            credential="path-cert", options={"projectId": "coffee-proj"}
        )

    settings.GOOGLE_APPLICATION_CREDENTIALS = ""
    settings.FIREBASE_PROJECT_ID = ""
    with (
        patch("coffee.auth.firebase_admin.get_app", side_effect=ValueError("uninitialized")),
        patch("coffee.auth.firebase_admin.initialize_app", return_value="app-3") as init_mock,
    ):
        assert get_firebase_app() == "app-3"
        init_mock.assert_called_once_with(credential=None, options=None)

    existing_app = MagicMock()
    with patch("coffee.auth.firebase_admin.get_app", return_value=existing_app):
        assert get_firebase_app() is existing_app


def test_resolve_credentials_path_handles_windows_relative_and_docker_paths(
    settings, tmp_path, monkeypatch
):
    repo_root = tmp_path / "repo"
    creds_file = repo_root / "secrets" / "test-firebase-sa.json"
    creds_file.parent.mkdir(parents=True)
    creds_file.write_text('{"type": "service_account"}', encoding="utf-8")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    settings.REPO_ROOT = repo_root

    # Windows backslash relative path resolves via REPO_ROOT on host or /secrets in Docker
    assert resolve_credentials_path(r"secrets\test-firebase-sa.json") == str(creds_file)

    # POSIX container path resolves via REPO_ROOT when /secrets does not exist on host
    assert resolve_credentials_path("/secrets/test-firebase-sa.json") == str(creds_file)

    # Non-existent paths fall back to the forward-slash normalized string
    assert (
        resolve_credentials_path(r"missing\dir\service-account.json")
        == "missing/dir/service-account.json"
    )


def test_admin_registers_group_and_user_profile():
    assert Group in admin.site._registry
    assert UserProfile in admin.site._registry
    assert GroupMembership in admin.site._registry
    assert GroupInvite in admin.site._registry
    profile_admin = admin.site._registry[UserProfile]
    assert "knowledge_level" in profile_admin.list_display
    assert "knowledge_level" in profile_admin.list_filter
    assert "is_platform_admin" in profile_admin.list_display
    assert "is_platform_admin" in profile_admin.list_filter
    assert "active_group" in profile_admin.list_display


def test_openapi_schema_exposes_me_endpoints_with_bearer_auth(client):
    schema = client.get("/api/v1/openapi.json").json()

    assert "/api/v1/me" in schema["paths"]
    me_ops = schema["paths"]["/api/v1/me"]
    assert "get" in me_ops
    assert "patch" in me_ops
    assert "Profile" in me_ops["get"]["tags"]
    assert "Profile" in me_ops["patch"]["tags"]
    assert "FirebaseBearerAuth" in schema["components"]["securitySchemes"]


@pytest.mark.django_db
def test_unverified_email_token_returns_403_and_creates_no_profile(client, auth_headers_factory):
    headers = auth_headers_factory(
        uid="uid-unverified",
        email="unverified@example.com",
        name="Unverified User",
        email_verified=False,
    )

    es_response = client.get("/api/v1/me", **headers)
    assert es_response.status_code == 403
    assert es_response.json() == {
        "detail": "Debes verificar tu correo electrónico antes de continuar.",
        "code": "email_not_verified",
    }

    en_response = client.get("/api/v1/me", HTTP_ACCEPT_LANGUAGE="en", **headers)
    assert en_response.status_code == 403
    assert en_response.json() == {
        "detail": "You must verify your email address before continuing.",
        "code": "email_not_verified",
    }

    assert UserProfile.objects.filter(firebase_uid="uid-unverified").count() == 0


@pytest.mark.django_db
@pytest.mark.parametrize(
    "email_verified_claim",
    [
        "MISSING",
        None,
        "true",
        1,
    ],
)
def test_missing_or_non_boolean_email_verified_claim_returns_403(
    client, mock_firebase_auth, email_verified_claim
):
    claims: dict[str, object] = {
        "uid": "uid-bad-claim",
        "email": "bad.claim@example.com",
    }
    if email_verified_claim != "MISSING":
        claims["email_verified"] = email_verified_claim
    mock_firebase_auth.register_token("token-bad-claim", claims)

    response = client.get("/api/v1/me", HTTP_AUTHORIZATION="Bearer token-bad-claim")

    assert response.status_code == 403
    assert response.json()["code"] == "email_not_verified"
    assert UserProfile.objects.filter(firebase_uid="uid-bad-claim").count() == 0


@pytest.mark.django_db
def test_unverified_token_blocked_on_domain_routes_while_public_routes_work(
    client, auth_headers_factory
):
    headers = auth_headers_factory(
        uid="uid-unverified-domain",
        email="domain@example.com",
        email_verified=False,
    )

    coffees_res = client.get("/api/v1/coffees", **headers)
    assert coffees_res.status_code == 403
    assert coffees_res.json()["code"] == "email_not_verified"

    brews_res = client.get("/api/v1/brews", **headers)
    assert brews_res.status_code == 403
    assert brews_res.json()["code"] == "email_not_verified"

    assert client.get("/api/v1/meta", **headers).status_code == 200
    assert client.get("/health").status_code == 200
    assert UserProfile.objects.filter(firebase_uid="uid-unverified-domain").count() == 0


@pytest.mark.django_db
def test_existing_profile_blocked_when_token_unverified_and_reused_once_verified(
    client, auth_headers_factory, default_group
):
    existing = UserProfile.objects.create(
        firebase_uid="uid-existing-unverified",
        email="existing@example.com",
        display_name="Existing User",
        active_group=default_group,
    )

    unverified_headers = auth_headers_factory(
        uid="uid-existing-unverified",
        email="existing@example.com",
        email_verified=False,
        token="token-existing-unverified",
    )
    blocked = client.get("/api/v1/me", **unverified_headers)
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "email_not_verified"

    existing.refresh_from_db()
    assert existing.display_name == "Existing User"

    verified_headers = auth_headers_factory(
        uid="uid-existing-unverified",
        email="existing@example.com",
        email_verified=True,
        token="token-existing-verified",
    )
    allowed = client.get("/api/v1/me", **verified_headers)
    assert allowed.status_code == 200
    assert allowed.json()["id"] == str(existing.id)
    assert UserProfile.objects.filter(firebase_uid="uid-existing-unverified").count() == 1


@pytest.mark.django_db
def test_enforce_email_verification_setting_can_be_disabled(
    client, settings, auth_headers_factory
):
    settings.ENFORCE_EMAIL_VERIFICATION = False
    headers = auth_headers_factory(
        uid="uid-verification-off",
        email="off@example.com",
        email_verified=False,
    )

    response = client.get("/api/v1/me", **headers)

    assert response.status_code == 200
    assert UserProfile.objects.filter(firebase_uid="uid-verification-off").count() == 1


@pytest.mark.django_db
def test_me_includes_memberships_active_membership_and_pending_invite_count(
    client, auth_headers_factory
):
    from datetime import timedelta

    from django.utils import timezone

    from coffee.models import InviteType

    group_a = Group.objects.create(name="Group A", slug="me-group-a")
    group_b = Group.objects.create(name="Group B", slug="me-group-b", is_active=False)
    group_c = Group.objects.create(name="Group C", slug="me-group-c")
    group_d = Group.objects.create(name="Group D", slug="me-group-d", is_active=False)

    headers = auth_headers_factory(
        uid="uid-me-multi",
        email="Me.Multi@example.com",
        name="Me Multi",
        group=group_a,
        group_role=GroupRole.OWNER,
        coffee_roles=["coffee_dealer", "coffee_taster"],
    )
    user = UserProfile.objects.get(firebase_uid="uid-me-multi")
    GroupMembership.objects.create(
        group=group_b,
        user=user,
        group_role=GroupRole.MEMBER,
        coffee_roles=["coffee_taster"],
    )
    # Counted: active email invite for group_c
    GroupInvite.objects.create(
        group=group_c,
        invite_type=InviteType.EMAIL,
        invited_email="me.multi@example.com",
        max_uses=1,
        expires_at=timezone.now() + timedelta(days=3),
    )
    # Excluded: archived group, expired, revoked, declined, already member, link invite
    GroupInvite.objects.create(
        group=group_d,
        invite_type=InviteType.EMAIL,
        invited_email="me.multi@example.com",
        max_uses=1,
    )
    GroupInvite.objects.create(
        group=group_c,
        invite_type=InviteType.EMAIL,
        invited_email="me.multi@example.com",
        max_uses=1,
        expires_at=timezone.now() - timedelta(hours=1),
    )
    GroupInvite.objects.create(
        group=group_c,
        invite_type=InviteType.EMAIL,
        invited_email="me.multi@example.com",
        max_uses=1,
        revoked_at=timezone.now(),
    )
    GroupInvite.objects.create(
        group=group_c,
        invite_type=InviteType.EMAIL,
        invited_email="me.multi@example.com",
        max_uses=1,
        declined_at=timezone.now(),
    )
    GroupInvite.objects.create(
        group=group_a,
        invite_type=InviteType.EMAIL,
        invited_email="me.multi@example.com",
        max_uses=1,
    )
    GroupInvite.objects.create(
        group=group_c,
        invite_type=InviteType.LINK,
    )

    res = client.get("/api/v1/me", **headers)
    assert res.status_code == 200
    data = res.json()
    assert data["pending_invites_count"] == 1
    assert data["active_group"]["id"] == str(group_a.id)
    assert data["active_membership"]["group_id"] == str(group_a.id)
    assert data["active_membership"]["group_role"] == "owner"
    assert data["active_membership"]["coffee_roles"] == ["coffee_dealer", "coffee_taster"]
    assert data["active_membership"]["member_count"] == 1
    assert [m["group_id"] for m in data["memberships"]] == [str(group_a.id), str(group_b.id)]


@pytest.mark.django_db
def test_patch_me_switches_active_group_id_and_enforces_membership(client, auth_headers_factory):
    from uuid import uuid4

    group_active = Group.objects.create(name="Active Club", slug="patch-active")
    group_archived = Group.objects.create(
        name="Archived Club", slug="patch-archived", is_active=False
    )
    group_outsider = Group.objects.create(name="Outsider Club", slug="patch-outsider")

    headers = auth_headers_factory(
        uid="uid-switch",
        email="switch@example.com",
        name="Switch User",
        group=group_active,
    )
    user = UserProfile.objects.get(firebase_uid="uid-switch")
    GroupMembership.objects.create(
        group=group_archived,
        user=user,
        group_role=GroupRole.MEMBER,
        coffee_roles=all_coffee_roles(),
    )

    # Can switch to archived group user belongs to
    switch_arch = client.patch(
        "/api/v1/me",
        data={"active_group_id": str(group_archived.id)},
        content_type="application/json",
        **headers,
    )
    assert switch_arch.status_code == 200
    assert switch_arch.json()["active_group"]["id"] == str(group_archived.id)
    assert switch_arch.json()["active_group"]["is_active"] is False
    assert switch_arch.json()["active_membership"]["group_id"] == str(group_archived.id)

    # Can switch back to active group
    switch_back = client.patch(
        "/api/v1/me",
        data={"active_group_id": str(group_active.id)},
        content_type="application/json",
        **headers,
    )
    assert switch_back.status_code == 200
    assert switch_back.json()["active_group"]["id"] == str(group_active.id)

    # Non-member group or non-existent UUID -> 403 group_membership_required
    for forbidden_id in (str(group_outsider.id), str(uuid4())):
        res = client.patch(
            "/api/v1/me",
            data={"active_group_id": forbidden_id},
            content_type="application/json",
            **headers,
        )
        assert res.status_code == 403
        assert res.json()["code"] == "group_membership_required"

    # Explicit null -> 422
    null_res = client.patch(
        "/api/v1/me",
        data={"active_group_id": None},
        content_type="application/json",
        **headers,
    )
    assert null_res.status_code == 422
