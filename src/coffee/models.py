"""Django ORM models for Specialty Coffee Group Tracker."""

import json
import secrets
import uuid
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from coffee.i18n import bilingual_lazy

DEFAULT_GROUP_NAME = "Club de Café"
DEFAULT_GROUP_SLUG = "default-coffee-club"


class Language(models.TextChoices):
    """Supported interface and API response languages."""

    ES = "es", "Español"
    EN = "en", "English"


class GrindSize(models.TextChoices):
    """Standardized grind sizes with bilingual Spanish/English display labels."""

    EXTRA_COARSE = "extra_coarse", bilingual_lazy("Extra gruesa", "Extra Coarse")
    COARSE = "coarse", bilingual_lazy("Gruesa", "Coarse")
    MEDIUM_COARSE = "medium_coarse", bilingual_lazy("Media-gruesa", "Medium-Coarse")
    MEDIUM = "medium", bilingual_lazy("Media", "Medium")
    MEDIUM_FINE = "medium_fine", bilingual_lazy("Media-fina", "Medium-Fine")
    FINE = "fine", bilingual_lazy("Fina", "Fine")
    EXTRA_FINE = "extra_fine", bilingual_lazy("Extra fina", "Extra Fine")


class MilkType(models.TextChoices):
    """Optional milk types for milk-based coffee preparations."""

    WHOLE = "whole", bilingual_lazy("Leche entera", "Whole milk")
    OAT = "oat", bilingual_lazy("Leche de avena", "Oat milk")
    ALMOND = "almond", bilingual_lazy("Leche de almendra", "Almond milk")
    SOY = "soy", bilingual_lazy("Leche de soya", "Soy milk")
    LACTOSE_FREE = "lactose_free", bilingual_lazy("Leche deslactosada", "Lactose-free milk")


class GroupRole(models.TextChoices):
    """Governance role within a specific group."""

    OWNER = "owner", bilingual_lazy("Propietario", "Owner")
    ADMIN = "admin", bilingual_lazy("Administrador", "Admin")
    MEMBER = "member", bilingual_lazy("Miembro", "Member")


class CoffeeRole(models.TextChoices):
    """Functional coffee-club role (multi-assignable per group)."""

    COFFEE_DEALER = "coffee_dealer", bilingual_lazy("Proveedor de Café", "Coffee Dealer")
    COFFEE_BREWER = "coffee_brewer", bilingual_lazy("Preparador / Barista", "Coffee Brewer")
    COFFEE_TASTER = "coffee_taster", bilingual_lazy("Catador", "Coffee Taster")


class InviteType(models.TextChoices):
    """Invitation delivery/targeting mode (zero SMTP)."""

    LINK = "link", bilingual_lazy("Enlace compartible", "Shareable Link")
    EMAIL = "email", bilingual_lazy("Correo específico", "Targeted Email")


COFFEE_ROLE_ORDER: tuple[str, ...] = (
    CoffeeRole.COFFEE_DEALER.value,
    CoffeeRole.COFFEE_BREWER.value,
    CoffeeRole.COFFEE_TASTER.value,
)
VALID_COFFEE_ROLES: frozenset[str] = frozenset(COFFEE_ROLE_ORDER)

INVITE_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
INVITE_CODE_RAW_LENGTH = 12


def default_invite_coffee_roles() -> list[str]:
    """Return the default coffee roles granted by new group invitations."""
    return [CoffeeRole.COFFEE_TASTER.value]


def all_coffee_roles() -> list[str]:
    """Return all valid coffee roles in canonical order."""
    return list(COFFEE_ROLE_ORDER)


def normalize_coffee_roles(roles: object) -> list[str]:
    """Validate, deduplicate, and canonically sort a list of coffee role values."""
    if not isinstance(roles, list):
        raise ValidationError("coffee_roles must be a list of valid coffee role values.")

    invalid: list[str] = []
    seen: set[str] = set()
    for role in roles:
        if not isinstance(role, str):
            invalid.append(repr(role))
            continue
        cleaned = role.strip()
        if cleaned not in VALID_COFFEE_ROLES:
            invalid.append(cleaned)
            continue
        seen.add(cleaned)

    if invalid:
        raise ValidationError(f"Invalid coffee roles: {', '.join(invalid)}.")

    return [role for role in COFFEE_ROLE_ORDER if role in seen]


def generate_invite_code() -> str:
    """Generate a 12-character unambiguous invite code formatted as XXXX-XXXX-XXXX."""
    raw = "".join(secrets.choice(INVITE_CODE_ALPHABET) for _ in range(INVITE_CODE_RAW_LENGTH))
    return f"{raw[0:4]}-{raw[4:8]}-{raw[8:12]}"


def format_dose_yield_ratio(dose_grams: Decimal, yield_grams: Decimal) -> str:
    """Format yield:dose as '1:X' rounded to one decimal without trailing '.0'."""
    dose = Decimal(str(dose_grams))
    beverage_yield = Decimal(str(yield_grams))
    rounded = round(beverage_yield / dose, 1)
    formatted = f"{rounded:.1f}".removesuffix(".0")
    return f"1:{formatted}"


class UTF8JSONEncoder(json.JSONEncoder):
    """JSON encoder preserving UTF-8 characters (e.g. Spanish accents) in SQLite JSONField."""

    def __init__(self, *args, **kwargs) -> None:
        kwargs["ensure_ascii"] = False
        super().__init__(*args, **kwargs)


class Group(models.Model):
    """Workspace group isolating coffees, brew rounds, and tastings."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True)
    description = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True, db_index=True)
    created_by = models.ForeignKey(
        "UserProfile",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_groups",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        verbose_name = bilingual_lazy("Grupo", "Group")
        verbose_name_plural = bilingual_lazy("Grupos", "Groups")

    def __str__(self) -> str:
        return self.name


class UserProfile(models.Model):
    """Authenticated user profile linked to a Firebase UID and active group."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    firebase_uid = models.CharField(max_length=128, unique=True, db_index=True)
    email = models.EmailField(unique=True)
    display_name = models.CharField(max_length=150)
    avatar_url = models.URLField(blank=True, null=True)  # noqa: DJ001
    preferred_language = models.CharField(
        max_length=5,
        choices=Language.choices,
        default=Language.ES,
    )
    knowledge_level = models.PositiveSmallIntegerField(
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(5)],
    )
    is_platform_admin = models.BooleanField(default=False, db_index=True)
    active_group = models.ForeignKey(
        Group,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="active_users",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_name", "email"]
        verbose_name = bilingual_lazy("Perfil de usuario", "User Profile")
        verbose_name_plural = bilingual_lazy("Perfiles de usuario", "User Profiles")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(knowledge_level__gte=0) & models.Q(knowledge_level__lte=5),
                name="valid_userprofile_knowledge_level_range",
            )
        ]

    def __str__(self) -> str:
        return f"{self.display_name} ({self.email})"

    def save(self, *args, **kwargs) -> None:
        if isinstance(self.email, str):
            self.email = self.email.strip().lower()
        super().save(*args, **kwargs)


class GroupMembership(models.Model):
    """Membership linking a UserProfile to a Group with governance and coffee roles."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    group = models.ForeignKey(
        Group,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    user = models.ForeignKey(
        UserProfile,
        on_delete=models.CASCADE,
        related_name="memberships",
    )
    group_role = models.CharField(
        max_length=20,
        choices=GroupRole.choices,
        default=GroupRole.MEMBER,
        db_index=True,
    )
    coffee_roles = models.JSONField(default=list, blank=True, encoder=UTF8JSONEncoder)
    invited_by = models.ForeignKey(
        UserProfile,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="sent_group_joins",
    )
    joined_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["joined_at", "id"]
        verbose_name = bilingual_lazy("Membresía de grupo", "Group Membership")
        verbose_name_plural = bilingual_lazy("Membresías de grupo", "Group Memberships")
        constraints = [
            models.UniqueConstraint(
                fields=["group", "user"],
                name="unique_user_per_group",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "group"], name="idx_membership_user_group"),
            models.Index(fields=["group", "group_role"], name="idx_membership_group_role"),
        ]

    def __str__(self) -> str:
        return f"{self.user_id} in {self.group_id} ({self.group_role})"

    def save(self, *args, **kwargs) -> None:
        self.coffee_roles = normalize_coffee_roles(self.coffee_roles)
        super().save(*args, **kwargs)

    def clean(self) -> None:
        try:
            self.coffee_roles = normalize_coffee_roles(self.coffee_roles)
        except ValidationError as exc:
            raise ValidationError({"coffee_roles": exc.messages}) from exc

    def has_coffee_role(self, role: CoffeeRole | str) -> bool:
        return str(role) in (self.coffee_roles or [])


class GroupInvite(models.Model):
    """Zero-SMTP group invitation supporting shareable links and targeted email invites."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    group = models.ForeignKey(
        Group,
        on_delete=models.CASCADE,
        related_name="invites",
    )
    code = models.CharField(max_length=32, unique=True, db_index=True)
    invite_type = models.CharField(
        max_length=10,
        choices=InviteType.choices,
        default=InviteType.LINK,
    )
    invited_email = models.EmailField(null=True, blank=True, db_index=True)  # noqa: DJ001
    assigned_group_role = models.CharField(
        max_length=20,
        choices=GroupRole.choices,
        default=GroupRole.MEMBER,
    )
    assigned_coffee_roles = models.JSONField(
        default=default_invite_coffee_roles,
        blank=True,
        encoder=UTF8JSONEncoder,
    )
    max_uses = models.PositiveIntegerField(null=True, blank=True)
    use_count = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(null=True, blank=True, db_index=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    declined_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        UserProfile,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_invites",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "id"]
        verbose_name = bilingual_lazy("Invitación de grupo", "Group Invite")
        verbose_name_plural = bilingual_lazy("Invitaciones de grupo", "Group Invites")
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(assigned_group_role=GroupRole.OWNER),
                name="groupinvite_no_owner_role",
            ),
            models.CheckConstraint(
                condition=models.Q(max_uses__isnull=True) | models.Q(max_uses__gte=1),
                name="groupinvite_valid_max_uses",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(invite_type=InviteType.EMAIL, invited_email__isnull=False)
                    & ~models.Q(invited_email="")
                    & models.Q(max_uses=1)
                )
                | models.Q(invite_type=InviteType.LINK, invited_email__isnull=True),
                name="groupinvite_type_email_consistency",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.code} ({self.invite_type} -> {self.group_id})"

    def save(self, *args, **kwargs) -> None:
        if isinstance(self.invited_email, str):
            self.invited_email = self.invited_email.strip().lower() or None
        self.assigned_coffee_roles = normalize_coffee_roles(self.assigned_coffee_roles)
        if not self.code:
            self.code = generate_invite_code()
        super().save(*args, **kwargs)

    def clean(self) -> None:
        if isinstance(self.invited_email, str):
            self.invited_email = self.invited_email.strip().lower() or None

        errors: dict[str, str | list[str]] = {}
        try:
            self.assigned_coffee_roles = normalize_coffee_roles(self.assigned_coffee_roles)
        except ValidationError as exc:
            errors["assigned_coffee_roles"] = exc.messages

        if self.assigned_group_role == GroupRole.OWNER:
            errors["assigned_group_role"] = "Owner role cannot be assigned via group invite."

        if self.max_uses is not None and self.max_uses < 1:
            errors["max_uses"] = "max_uses must be at least 1 when set."

        if self.invite_type == InviteType.EMAIL:
            if not self.invited_email:
                errors["invited_email"] = "invited_email is required for email invites."
            if self.max_uses != 1:
                errors["max_uses"] = "max_uses must be 1 for email invites."
        elif self.invite_type == InviteType.LINK:
            if self.invited_email is not None:
                errors["invited_email"] = "invited_email must be null for link invites."

        if errors:
            raise ValidationError(errors)

    @property
    def status(self) -> str:
        if self.revoked_at is not None:
            return "revoked"
        if self.declined_at is not None:
            return "declined"
        if self.max_uses is not None and self.use_count >= self.max_uses:
            return "exhausted"
        if self.expires_at is not None and self.expires_at <= timezone.now():
            return "expired"
        return "active"


class CoffeeOfTheWeek(models.Model):
    """Specialty coffee bean entry tracked within a group."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    group = models.ForeignKey(
        Group,
        on_delete=models.CASCADE,
        related_name="coffees",
    )
    origin = models.CharField(max_length=150)
    roaster = models.CharField(max_length=150)
    varietal_or_process = models.CharField(max_length=150)
    roast_date = models.DateField()
    bag_image_path = models.CharField(max_length=500, blank=True, null=True)  # noqa: DJ001
    is_active = models.BooleanField(default=True, db_index=True)
    created_by = models.ForeignKey(
        UserProfile,
        on_delete=models.PROTECT,
        related_name="created_coffees",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-roast_date", "-created_at"]
        verbose_name = bilingual_lazy("Café de la semana", "Coffee of the Week")
        verbose_name_plural = bilingual_lazy("Cafés de la semana", "Coffees of the Week")

    def __str__(self) -> str:
        return f"{self.roaster} - {self.origin} ({self.roast_date})"


class BrewRound(models.Model):
    """Brewing round ('Método del Día' / 'Method of the Day') for a coffee."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    group = models.ForeignKey(
        Group,
        on_delete=models.CASCADE,
        related_name="brew_rounds",
    )
    coffee = models.ForeignKey(
        CoffeeOfTheWeek,
        on_delete=models.PROTECT,
        related_name="brew_rounds",
    )
    brew_date = models.DateField(db_index=True)
    method_name = models.CharField(max_length=100)
    with_milk_or_other = models.BooleanField(default=False, db_index=True)
    drink_preparation = models.CharField(max_length=100, blank=True, null=True)  # noqa: DJ001
    milk_type = models.CharField(  # noqa: DJ001
        max_length=20,
        choices=MilkType.choices,
        blank=True,
        null=True,
    )
    grind_size = models.CharField(max_length=20, choices=GrindSize.choices)
    dose_grams = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.1"))],
    )
    yield_grams = models.DecimalField(
        max_digits=6,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.1"))],
    )
    dose_yield_ratio = models.CharField(max_length=20, editable=False)
    brew_image_path = models.CharField(max_length=500, blank=True, null=True)  # noqa: DJ001
    logged_by = models.ForeignKey(
        UserProfile,
        on_delete=models.PROTECT,
        related_name="brew_rounds",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-brew_date", "-created_at"]
        verbose_name = bilingual_lazy("Ronda de preparación", "Brewing Round")
        verbose_name_plural = bilingual_lazy("Rondas de preparación", "Brewing Rounds")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(dose_grams__gt=0) & models.Q(yield_grams__gt=0),
                name="brewround_positive_dose_and_yield",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        with_milk_or_other=False,
                        drink_preparation__isnull=True,
                        milk_type__isnull=True,
                    )
                    | (
                        models.Q(with_milk_or_other=True, drink_preparation__isnull=False)
                        & ~models.Q(drink_preparation="")
                    )
                ),
                name="brewround_drink_prep_matches_toggle",
            ),
        ]

    def __str__(self) -> str:
        if self.with_milk_or_other and self.drink_preparation:
            return (
                f"{self.brew_date} - {self.drink_preparation} "
                f"({self.method_name}, {self.dose_yield_ratio})"
            )
        return f"{self.brew_date} - {self.method_name} ({self.dose_yield_ratio})"

    def save(self, *args, **kwargs) -> None:
        if self.coffee_id:
            self.group_id = self.coffee.group_id

        if isinstance(self.drink_preparation, str):
            self.drink_preparation = self.drink_preparation.strip() or None
        self.milk_type = self.milk_type or None

        if not self.with_milk_or_other:
            self.drink_preparation = None
            self.milk_type = None

        if self.dose_grams is not None and self.yield_grams is not None:
            dose = Decimal(str(self.dose_grams))
            beverage_yield = Decimal(str(self.yield_grams))
            if dose > 0 and beverage_yield > 0:
                self.dose_yield_ratio = format_dose_yield_ratio(dose, beverage_yield)
            else:
                self.dose_yield_ratio = self.dose_yield_ratio or ""

        if "update_fields" in kwargs and kwargs["update_fields"] is not None:
            updated = set(kwargs["update_fields"])
            if updated & {"dose_grams", "yield_grams"}:
                updated.add("dose_yield_ratio")
            if updated & {"coffee", "coffee_id"}:
                updated.add("group")
            if "with_milk_or_other" in updated:
                updated.update({"drink_preparation", "milk_type"})
            kwargs["update_fields"] = list(updated)

        super().save(*args, **kwargs)

    def clean(self) -> None:
        if self.coffee_id:
            self.group_id = self.coffee.group_id

        if isinstance(self.drink_preparation, str):
            self.drink_preparation = self.drink_preparation.strip() or None
        self.milk_type = self.milk_type or None

        errors: dict[str, str] = {}
        if self.with_milk_or_other:
            if not self.drink_preparation:
                errors["drink_preparation"] = (
                    "drink_preparation is required when with_milk_or_other is enabled"
                )
        else:
            if self.drink_preparation:
                errors["drink_preparation"] = (
                    "drink_preparation cannot be set when with_milk_or_other is false"
                )
            if self.milk_type:
                errors["milk_type"] = "milk_type cannot be set when with_milk_or_other is false"

        if errors:
            raise ValidationError(errors)


class CupTasting(models.Model):
    """Single combined tasting record per user per brew round."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    group = models.ForeignKey(
        Group,
        on_delete=models.CASCADE,
        related_name="cup_tastings",
    )
    brew_round = models.ForeignKey(
        BrewRound,
        on_delete=models.CASCADE,
        related_name="tastings",
    )
    taster = models.ForeignKey(
        UserProfile,
        on_delete=models.CASCADE,
        related_name="cup_tastings",
    )
    cup_count = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    flavor_notes = models.JSONField(default=list, blank=True, encoder=UTF8JSONEncoder)
    comments = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at", "id"]
        verbose_name = bilingual_lazy("Cata de taza", "Cup Tasting")
        verbose_name_plural = bilingual_lazy("Catas de taza", "Cup Tastings")
        constraints = [
            models.UniqueConstraint(
                fields=["brew_round", "taster"],
                name="unique_taster_per_brew_round",
            ),
            models.CheckConstraint(
                condition=models.Q(rating__gte=1) & models.Q(rating__lte=5),
                name="valid_tasting_rating_range",
            ),
            models.CheckConstraint(
                condition=models.Q(cup_count__gte=1),
                name="valid_cup_count_min",
            ),
        ]

    def __str__(self) -> str:
        if self.taster_id:
            return f"{self.taster.display_name} - {self.rating}/5 ({self.cup_count})"
        return f"CupTasting ({self.rating}/5, {self.cup_count})"

    def save(self, *args, **kwargs) -> None:
        if self.brew_round_id:
            self.group_id = self.brew_round.group_id

        if "update_fields" in kwargs and kwargs["update_fields"] is not None:
            updated = set(kwargs["update_fields"])
            if updated & {"brew_round", "brew_round_id"}:
                updated.add("group")
            kwargs["update_fields"] = list(updated)

        super().save(*args, **kwargs)

    def clean(self) -> None:
        if self.brew_round_id:
            self.group_id = self.brew_round.group_id
