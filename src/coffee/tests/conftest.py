"""Reusable pytest fixtures for mocked Firebase authentication."""

from collections.abc import Callable
from typing import Any

import pytest
from django.utils import translation
from firebase_admin import auth as firebase_auth

from coffee.models import DEFAULT_GROUP_SLUG, Group


@pytest.fixture(autouse=True)
def _reset_active_translation():
    """Ensure Django LocaleMiddleware does not leak thread locale across tests."""
    translation.deactivate_all()
    yield
    translation.deactivate_all()


class MockFirebaseAuth:
    """In-memory Firebase token verifier double for API tests."""

    def __init__(self) -> None:
        self._tokens: dict[str, dict[str, Any]] = {}
        self._errors: dict[str, Exception] = {}
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def register_token(self, token: str, claims: dict[str, Any]) -> None:
        self._errors.pop(token, None)
        self._tokens[token] = dict(claims)

    def register_error(self, token: str, error: Exception) -> None:
        self._tokens.pop(token, None)
        self._errors[token] = error

    def verify_id_token(self, id_token: str, **kwargs: Any) -> dict[str, Any]:
        self.calls.append((id_token, kwargs))
        if id_token in self._errors:
            raise self._errors[id_token]
        if id_token in self._tokens:
            return dict(self._tokens[id_token])
        raise firebase_auth.InvalidIdTokenError("Invalid Firebase token")


@pytest.fixture
def default_group(db: Any) -> Group:
    """Return the workspace's seeded default group."""
    return Group.objects.get(slug=DEFAULT_GROUP_SLUG)


@pytest.fixture
def mock_firebase_auth(monkeypatch: pytest.MonkeyPatch) -> MockFirebaseAuth:
    """Patch Firebase SDK app resolution and ID token verification."""
    verifier = MockFirebaseAuth()
    monkeypatch.setattr("coffee.auth.get_firebase_app", lambda: object())
    monkeypatch.setattr("coffee.auth.firebase_auth.verify_id_token", verifier.verify_id_token)
    return verifier


@pytest.fixture
def auth_headers_factory(
    mock_firebase_auth: MockFirebaseAuth,
) -> Callable[..., dict[str, str]]:
    """Return a factory that registers mock Firebase claims and yields Bearer headers."""

    def _make_headers(
        *,
        uid: str,
        email: str,
        name: str | None = None,
        picture: str | None = None,
        email_verified: bool | None = True,
        token: str | None = None,
    ) -> dict[str, str]:
        resolved_token = token or f"token-{uid}"
        claims: dict[str, Any] = {"uid": uid, "email": email}
        if email_verified is not None:
            claims["email_verified"] = email_verified
        if name is not None:
            claims["name"] = name
        if picture is not None:
            claims["picture"] = picture
        mock_firebase_auth.register_token(resolved_token, claims)
        return {"HTTP_AUTHORIZATION": f"Bearer {resolved_token}"}

    return _make_headers


@pytest.fixture
def alice_headers(auth_headers_factory: Callable[..., dict[str, str]]) -> dict[str, str]:
    """Authenticated headers for primary test user Alice."""
    return auth_headers_factory(
        uid="uid-alice",
        email="alice.roaster@example.com",
        name="Alice Roaster",
        picture="https://example.com/avatars/alice.png",
        token="token-alice",
    )


@pytest.fixture
def bob_headers(auth_headers_factory: Callable[..., dict[str, str]]) -> dict[str, str]:
    """Authenticated headers for secondary test user Bob."""
    return auth_headers_factory(
        uid="uid-bob",
        email="bob.brewer@example.com",
        name="Bob Brewer",
        picture="https://example.com/avatars/bob.png",
        token="token-bob",
    )
