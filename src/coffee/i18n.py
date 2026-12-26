"""Bilingual Spanish/English localization helpers without external gettext binaries."""

from django.http import HttpRequest
from django.utils.functional import lazy
from django.utils.translation import get_language
from django.utils.translation.trans_real import parse_accept_lang_header

DEFAULT_LANGUAGE = "es"
SUPPORTED_LANGUAGES = ("es", "en")
LANGUAGE_LABELS = {
    "es": "Español",
    "en": "English",
}

KNOWLEDGE_LEVEL_LABELS: dict[int, tuple[str, str]] = {
    0: (
        "Sin experiencia previa (curioso)",
        "No prior experience (curious)",
    ),
    1: (
        "Principiante (disfruto el café cotidiano)",
        "Beginner (everyday coffee drinker)",
    ),
    2: (
        "Aficionado básico (reconozco sabores generales)",
        "Casual enthusiast (recognizes broad flavors)",
    ),
    3: (
        "Intermedio (familiarizado con métodos y notas)",
        "Intermediate (familiar with brew methods and notes)",
    ),
    4: (
        "Avanzado (catador frecuente / rueda de sabores SCA)",
        "Advanced (frequent taster / SCA flavor wheel)",
    ),
    5: (
        "Experto / Q-Grader (análisis sensorial técnico)",
        "Expert / Q-Grader (technical sensory analysis)",
    ),
}

GROUP_ROLE_DESCRIPTIONS: dict[str, tuple[str, str]] = {
    "owner": (
        "Control total del grupo, miembros y archivo.",
        "Full control over group settings, members, and archiving.",
    ),
    "admin": (
        "Invita miembros, asigna roles de café y modera contenido.",
        "Invites members, assigns coffee roles, and moderates content.",
    ),
    "member": (
        "Lee el historial y actúa según sus roles de café.",
        "Reads group history and participates based on assigned coffee roles.",
    ),
}

COFFEE_ROLE_DESCRIPTIONS: dict[str, tuple[str, str]] = {
    "coffee_dealer": (
        "Registra y gestiona sus cafés de la semana.",
        "Creates and manages their own coffees of the week.",
    ),
    "coffee_brewer": (
        "Registra y gestiona sus rondas de preparación.",
        "Creates and manages their own brewing rounds.",
    ),
    "coffee_taster": (
        "Registra catas y usa la cata guiada por IA.",
        "Logs cup tastings and uses the AI-guided tasting flow.",
    ),
}

DRINK_PREPARATION_PRESETS: tuple[tuple[str, str, str], ...] = (
    # Classic milk drinks
    ("Capuchino", "Cappuccino", "milk"),
    ("Latte", "Latte", "milk"),
    ("Macchiato", "Macchiato", "milk"),
    ("Flat White", "Flat White", "milk"),
    ("Cortado", "Cortado", "milk"),
    ("Moca", "Mocha", "milk"),
    ("Café con Leche", "Café con Leche", "milk"),
    ("Piccolo", "Piccolo", "milk"),
    # Iced & specialty others
    ("Latte frío", "Iced Latte", "specialty"),
    ("Espresso Tonic", "Espresso Tonic", "specialty"),
    ("Affogato", "Affogato", "specialty"),
    ("Cold Brew Tonic", "Cold Brew Tonic", "specialty"),
    ("Americano", "Americano", "specialty"),
)

MESSAGES: dict[str, tuple[str, str]] = {
    "invalid_firebase_token": (
        "Token de Firebase inválido o expirado",
        "Invalid or expired Firebase token",
    ),
    "auth_unavailable": (
        "Servicio de autenticación no disponible",
        "Authentication service unavailable",
    ),
    "email_not_verified": (
        "Debes verificar tu correo electrónico antes de continuar.",
        "You must verify your email address before continuing.",
    ),
    "platform_admin_required": (
        "Solo los administradores de la plataforma pueden realizar esta acción.",
        "Only platform administrators can perform this action.",
    ),
    "no_active_group": (
        "No tienes un grupo activo seleccionado. Únete a un grupo para continuar.",
        "You do not have an active group selected. Join a group to continue.",
    ),
    "group_membership_required": (
        "No perteneces al grupo solicitado.",
        "You are not a member of the requested group.",
    ),
    "invalid_group_id_header": (
        "El encabezado X-Group-Id debe ser un UUID válido.",
        "The X-Group-Id header must be a valid UUID.",
    ),
    "group_archived": (
        "Este grupo está archivado y se encuentra en modo de solo lectura.",
        "This group is archived and is in read-only mode.",
    ),
    "insufficient_group_role": (
        "No tienes el rol administrativo requerido en este grupo.",
        "You do not have the required group role for this action.",
    ),
    "missing_coffee_role": (
        "No tienes el rol de café requerido en el grupo activo para esta acción.",
        "You do not have the required coffee role in the active group for this action.",
    ),
    "invite_email_mismatch": (
        "Esta invitación pertenece a otro correo electrónico.",
        "This invitation belongs to a different email address.",
    ),
    "invite_invalid": (
        "El código de invitación no es válido.",
        "The invitation code is invalid.",
    ),
    "user_not_found": (
        "No se encontró un usuario registrado y verificado con esos datos.",
        "No registered, verified user was found with those details.",
    ),
    "last_owner_required": (
        "El grupo debe conservar al menos un propietario.",
        "The group must keep at least one owner.",
    ),
    "already_group_member": (
        "Ya eres miembro de este grupo.",
        "You are already a member of this group.",
    ),
    "group_slug_exists": (
        "Ya existe un grupo con ese identificador (slug).",
        "A group with that slug already exists.",
    ),
    "group_slug_invalid": (
        "No se pudo generar un identificador (slug) válido para el grupo.",
        "Could not generate a valid group slug.",
    ),
    "invite_expired": (
        "Esta invitación ha expirado.",
        "This invitation has expired.",
    ),
    "invite_revoked": (
        "Esta invitación fue revocada.",
        "This invitation has been revoked.",
    ),
    "invite_exhausted": (
        "Esta invitación alcanzó el límite máximo de usos.",
        "This invitation has reached its maximum number of uses.",
    ),
    "invite_declined": (
        "Esta invitación ya fue rechazada.",
        "This invitation was already declined.",
    ),
    "storage_unavailable": (
        "Servicio de carga de medios no disponible",
        "Media upload service unavailable",
    ),
    "coffee_update_forbidden": (
        "Solo quien creó este café puede actualizarlo",
        "Only the coffee creator can update this coffee",
    ),
    "coffee_delete_forbidden": (
        "Solo quien creó este café puede eliminarlo",
        "Only the coffee creator can delete this coffee",
    ),
    "coffee_delete_conflict": (
        "No se puede eliminar un café con rondas de preparación existentes; "
        "archívalo estableciendo is_active=false",
        "Cannot delete coffee with existing brew rounds; "
        "archive it by setting is_active=false instead",
    ),
    "brew_update_forbidden": (
        "Solo quien registró esta ronda de preparación puede actualizarla",
        "Only the user who logged this brew round can update it",
    ),
    "brew_delete_forbidden": (
        "Solo quien registró esta ronda de preparación puede eliminarla",
        "Only the user who logged this brew round can delete it",
    ),
    "brew_drink_preparation_required": (
        "Debes indicar el tipo de preparación cuando activas 'Con leche u otros'",
        "drink_preparation is required when with_milk_or_other is enabled",
    ),
    "brew_milk_fields_not_allowed": (
        "No puedes asignar preparación o tipo de leche sin activar 'Con leche u otros'",
        "Cannot set drink_preparation or milk_type when with_milk_or_other is false",
    ),
    "tasting_agent_validation_failed": (
        "Los datos formateados por el agente de cata no superaron la validación",
        "Data formatted by the tasting agent failed validation",
    ),
    "tasting_agent_unavailable": (
        "El agente guiado de cata no está disponible en este momento",
        "Guided tasting agent is currently unavailable",
    ),
}


def normalize_language(lang: str | None) -> str:
    """Normalize a locale tag (e.g. 'es-CO', 'en_US') to 'es' or 'en'."""
    if not lang:
        return DEFAULT_LANGUAGE
    base = lang.strip().lower().split("-", 1)[0].split("_", 1)[0]
    if base in SUPPORTED_LANGUAGES:
        return base
    return DEFAULT_LANGUAGE


def translate(es: str, en: str, lang: str | None = None) -> str:
    """Return Spanish or English text based on explicit lang or Django's active locale."""
    active = normalize_language(lang if lang is not None else get_language())
    return en if active == "en" else es


bilingual_lazy = lazy(translate, str)


def resolve_accept_language(request: HttpRequest) -> str | None:
    """Extract the highest-priority supported language from Accept-Language, if present."""
    header = (request.META.get("HTTP_ACCEPT_LANGUAGE") or "").strip()
    if not header:
        return None
    for lang_code, _ in parse_accept_lang_header(header):
        base = lang_code.strip().lower().split("-", 1)[0].split("_", 1)[0]
        if base in SUPPORTED_LANGUAGES:
            return base
    return None


def resolve_request_language(request: HttpRequest) -> str:
    """Resolve response language: Accept-Language -> auth.preferred_language -> 'es'."""
    header_lang = resolve_accept_language(request)
    if header_lang is not None:
        return header_lang
    auth_profile = getattr(request, "auth", None)
    preferred = getattr(auth_profile, "preferred_language", None)
    if isinstance(preferred, str) and preferred:
        return normalize_language(preferred)
    return DEFAULT_LANGUAGE


def get_error_message(
    key: str,
    *,
    request: HttpRequest | None = None,
    lang: str | None = None,
) -> str:
    """Return a localized API error message for the given message key."""
    es_text, en_text = MESSAGES[key]
    if lang is not None:
        resolved = lang
    elif request is not None:
        resolved = resolve_request_language(request)
    else:
        resolved = None
    return translate(es_text, en_text, lang=resolved)


def get_knowledge_level_label(level: int, *, lang: str | None = None) -> str:
    """Return a localized description for a 0..5 coffee knowledge level."""
    es_text, en_text = KNOWLEDGE_LEVEL_LABELS[level]
    return translate(es_text, en_text, lang=lang)


def get_drink_preparation_presets(*, lang: str | None = None) -> list[dict[str, str]]:
    """Return localized milk and specialty drink preparation presets."""
    return [
        {"label": translate(es_label, en_label, lang=lang), "category": category}
        for es_label, en_label, category in DRINK_PREPARATION_PRESETS
    ]


def get_group_role_description(role: str, *, lang: str | None = None) -> str:
    """Return a localized description for a GroupRole value."""
    es_text, en_text = GROUP_ROLE_DESCRIPTIONS[role]
    return translate(es_text, en_text, lang=lang)


def get_coffee_role_description(role: str, *, lang: str | None = None) -> str:
    """Return a localized description for a CoffeeRole value."""
    es_text, en_text = COFFEE_ROLE_DESCRIPTIONS[role]
    return translate(es_text, en_text, lang=lang)
