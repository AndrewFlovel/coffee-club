"""Django ORM models for Specialty Coffee Group Tracker."""

import json
import uuid
from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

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
    slug = models.SlugField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name = bilingual_lazy("Grupo", "Group")
        verbose_name_plural = bilingual_lazy("Grupos", "Groups")

    def __str__(self) -> str:
        return self.name


class UserProfile(models.Model):
    """Authenticated user profile linked to a Firebase UID and default group."""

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
    default_group = models.ForeignKey(
        Group,
        on_delete=models.PROTECT,
        related_name="members",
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
            )
        ]

    def __str__(self) -> str:
        return f"{self.brew_date} - {self.method_name} ({self.dose_yield_ratio})"

    def save(self, *args, **kwargs) -> None:
        if self.coffee_id:
            self.group_id = self.coffee.group_id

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
            kwargs["update_fields"] = list(updated)

        super().save(*args, **kwargs)

    def clean(self) -> None:
        if self.coffee_id:
            self.group_id = self.coffee.group_id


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
