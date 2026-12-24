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
