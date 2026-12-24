"""Firebase Authentication and UserProfile auto-provisioning."""

import json
import re
import threading
from pathlib import Path
from typing import Any

import firebase_admin
from django.conf import settings
from django.http import HttpRequest
from firebase_admin import auth as firebase_auth
from firebase_admin import credentials
from ninja.security import HttpBearer

from coffee.errors import ApiError
from coffee.i18n import get_error_message, translate
from coffee.models import DEFAULT_GROUP_SLUG, Group, UserProfile

_firebase_app_lock = threading.Lock()


def resolve_credentials_path(raw_path: str) -> str:
    """Resolve Windows/relative credential paths across host and Docker (/secrets) layouts."""
    normalized = raw_path.strip().replace("\\", "/")
    relative_part = normalized.lstrip("/").removeprefix("./")

    candidates: list[Path] = [Path(normalized)]
    if relative_part:
        candidates.append(Path("/") / relative_part)
        repo_root = getattr(settings, "REPO_ROOT", None)
        if repo_root:
            candidates.append(Path(repo_root) / relative_part)

    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)

    return normalized


def get_firebase_app() -> firebase_admin.App:
    """Return the default Firebase Admin App, initializing it lazily if needed."""
    try:
        return firebase_admin.get_app()
    except ValueError:
        pass

    with _firebase_app_lock:
        try:
            return firebase_admin.get_app()
        except ValueError:
            pass

        raw_creds = (getattr(settings, "GOOGLE_APPLICATION_CREDENTIALS", "") or "").strip()
        if raw_creds.startswith("{"):
            cred = credentials.Certificate(json.loads(raw_creds))
        elif raw_creds:
            cred = credentials.Certificate(resolve_credentials_path(raw_creds))
        else:
            cred = None

        project_id = (getattr(settings, "FIREBASE_PROJECT_ID", "") or "").strip()
        options = {"projectId": project_id} if project_id else None
        return firebase_admin.initialize_app(credential=cred, options=options)


def humanize_email_local_part(email: str) -> str:
    """Convert an email local-part into a title-cased fallback display name."""
    local_part = email.split("@", 1)[0]
    cleaned = re.sub(r"[._-]+", " ", local_part).strip()
    if cleaned:
        humanized = " ".join(cleaned.split()).title()
    else:
        humanized = local_part.strip() or translate(
            "Miembro del Club de Café",
            "Coffee Club Member",
        )
    return humanized[:150]


def resolve_display_name(decoded_token: dict[str, Any], email: str) -> str:
    """Use the token's name claim when present, otherwise humanize the email."""
    name = decoded_token.get("name")
    if isinstance(name, str) and name.strip():
        return name.strip()[:150]
    return humanize_email_local_part(email)


class FirebaseBearerAuth(HttpBearer):
    """Verify Firebase Bearer ID tokens and attach the UserProfile to request.auth."""

    def authenticate(self, request: HttpRequest, token: str) -> UserProfile:
        token = token.strip()
        if not token:
            raise ApiError(
                401,
                get_error_message("invalid_firebase_token", request=request),
                code="invalid_firebase_token",
            )

        try:
            app = get_firebase_app()
            decoded = firebase_auth.verify_id_token(token, app=app, check_revoked=True)
        except firebase_auth.CertificateFetchError as exc:
            raise ApiError(
                503,
                get_error_message("auth_unavailable", request=request),
                code="auth_unavailable",
            ) from exc
        except (
            ValueError,
            firebase_auth.InvalidIdTokenError,
            firebase_auth.ExpiredIdTokenError,
            firebase_auth.RevokedIdTokenError,
            firebase_auth.UserDisabledError,
        ) as exc:
            raise ApiError(
                401,
                get_error_message("invalid_firebase_token", request=request),
                code="invalid_firebase_token",
            ) from exc

        uid = str(decoded.get("uid") or decoded.get("sub") or "").strip()
        email = str(decoded.get("email") or "").strip().lower()
        if not uid or not email:
            raise ApiError(
                401,
                get_error_message("invalid_firebase_token", request=request),
                code="invalid_firebase_token",
            )

        if (
            getattr(settings, "ENFORCE_EMAIL_VERIFICATION", True)
            and decoded.get("email_verified") is not True
        ):
            raise ApiError(
                403,
                get_error_message("email_not_verified", request=request),
                code="email_not_verified",
            )

        raw_picture = decoded.get("picture")
        avatar_url = (
            raw_picture.strip()[:200]
            if isinstance(raw_picture, str) and raw_picture.strip()
            else None
        )

        default_group = Group.objects.get(slug=DEFAULT_GROUP_SLUG)
        user_profile, _ = UserProfile.objects.select_related("default_group").get_or_create(
            firebase_uid=uid,
            defaults={
                "email": email,
                "display_name": resolve_display_name(decoded, email),
                "avatar_url": avatar_url,
                "default_group": default_group,
            },
        )
        return user_profile
