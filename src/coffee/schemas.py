"""Pydantic/Ninja schemas for Specialty Coffee Group Tracker."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from ninja import Schema
from pydantic import (
    AnyHttpUrl,
    BeforeValidator,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)

from coffee.models import GrindSize, Language
from coffee.services.storage import UploadBucket, UploadContentType


def _strip_blank_to_none(value: object) -> object:
    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned or None
    return value


GrindSizeQuery = Annotated[GrindSize | None, BeforeValidator(_strip_blank_to_none)]


class GroupOut(Schema):
    id: UUID
    name: str
    slug: str


class UserSummaryOut(Schema):
    id: UUID
    display_name: str
    avatar_url: str | None = None


class UserProfileOut(Schema):
    id: UUID
    firebase_uid: str
    email: str
    display_name: str
    avatar_url: str | None = None
    preferred_language: Language
    default_group: GroupOut
    created_at: datetime
    updated_at: datetime


class UserProfileUpdateIn(Schema):
    display_name: str | None = Field(default=None, max_length=150)
    avatar_url: AnyHttpUrl | None = None
    preferred_language: Language | None = None

    @field_validator("display_name")
    @classmethod
    def validate_display_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("display_name must not be blank")
        return cleaned

    @field_validator("avatar_url")
    @classmethod
    def validate_avatar_url_length(cls, value: AnyHttpUrl | None) -> AnyHttpUrl | None:
        if value is not None and len(str(value)) > 200:
            raise ValueError("avatar_url must be at most 200 characters")
        return value

    @model_validator(mode="after")
    def reject_null_non_nullable_fields(self) -> "UserProfileUpdateIn":
        for field_name in ("display_name", "preferred_language"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


class LanguageOptionOut(Schema):
    code: Language
    label: str


class ChoiceOptionOut(Schema):
    value: str
    label: str


class ApiMetaOut(Schema):
    language: Language
    default_language: Language
    supported_languages: list[LanguageOptionOut]
    grind_sizes: list[ChoiceOptionOut]


class SignedUploadIn(Schema):
    bucket: UploadBucket
    filename: str = Field(..., min_length=1, max_length=255)
    content_type: UploadContentType

    @field_validator("filename")
    @classmethod
    def validate_filename(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("filename must not be blank")
        return cleaned

    @field_validator("content_type", mode="before")
    @classmethod
    def normalize_content_type(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value


class SignedUploadOut(Schema):
    signed_url: str
    token: str
    object_path: str
    path: str


class ErrorOut(Schema):
    detail: str


class CoffeeIn(Schema):
    origin: str = Field(..., min_length=1, max_length=150)
    roaster: str = Field(..., min_length=1, max_length=150)
    varietal_or_process: str = Field(..., min_length=1, max_length=150)
    roast_date: date
    bag_image_path: str | None = Field(default=None, max_length=500)
    is_active: bool = True

    @field_validator("origin", "roaster", "varietal_or_process")
    @classmethod
    def validate_required_text(cls, value: str, info: ValidationInfo) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError(f"{info.field_name} must not be blank")
        return cleaned

    @field_validator("bag_image_path")
    @classmethod
    def validate_bag_image_path(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("bag_image_path must not be blank")
        return cleaned


class CoffeePatchIn(Schema):
    origin: str | None = Field(default=None, max_length=150)
    roaster: str | None = Field(default=None, max_length=150)
    varietal_or_process: str | None = Field(default=None, max_length=150)
    roast_date: date | None = None
    bag_image_path: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None

    @field_validator("origin", "roaster", "varietal_or_process", "bag_image_path")
    @classmethod
    def validate_optional_text(cls, value: str | None, info: ValidationInfo) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError(f"{info.field_name} must not be blank")
        return cleaned

    @model_validator(mode="after")
    def reject_null_non_nullable_fields(self) -> "CoffeePatchIn":
        for field_name in ("origin", "roaster", "varietal_or_process", "roast_date", "is_active"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


class CoffeeOut(Schema):
    id: UUID
    group_id: UUID
    origin: str
    roaster: str
    varietal_or_process: str
    roast_date: date
    bag_image_path: str | None = None
    is_active: bool
    created_by: UserSummaryOut
    created_at: datetime
    updated_at: datetime


class BrewRoundIn(Schema):
    coffee_id: UUID
    brew_date: date
    method_name: str = Field(..., min_length=1, max_length=100)
    grind_size: GrindSize
    dose_grams: Decimal = Field(..., ge=Decimal("0.1"), max_digits=6, decimal_places=2)
    yield_grams: Decimal = Field(..., ge=Decimal("0.1"), max_digits=6, decimal_places=2)
    brew_image_path: str | None = Field(default=None, max_length=500)

    @field_validator("method_name")
    @classmethod
    def validate_method_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("method_name must not be blank")
        return cleaned

    @field_validator("brew_image_path")
    @classmethod
    def validate_brew_image_path(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("brew_image_path must not be blank")
        return cleaned


class BrewRoundPatchIn(Schema):
    coffee_id: UUID | None = None
    brew_date: date | None = None
    method_name: str | None = Field(default=None, max_length=100)
    grind_size: GrindSize | None = None
    dose_grams: Decimal | None = Field(
        default=None,
        ge=Decimal("0.1"),
        max_digits=6,
        decimal_places=2,
    )
    yield_grams: Decimal | None = Field(
        default=None,
        ge=Decimal("0.1"),
        max_digits=6,
        decimal_places=2,
    )
    brew_image_path: str | None = Field(default=None, max_length=500)

    @field_validator("method_name", "brew_image_path")
    @classmethod
    def validate_optional_text(cls, value: str | None, info: ValidationInfo) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError(f"{info.field_name} must not be blank")
        return cleaned

    @model_validator(mode="after")
    def reject_null_non_nullable_fields(self) -> "BrewRoundPatchIn":
        for field_name in (
            "coffee_id",
            "brew_date",
            "method_name",
            "grind_size",
            "dose_grams",
            "yield_grams",
        ):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


class BrewRoundOut(Schema):
    id: UUID
    group_id: UUID
    coffee_id: UUID
    brew_date: date
    method_name: str
    grind_size: GrindSize
    dose_grams: float
    yield_grams: float
    dose_yield_ratio: str
    brew_image_path: str | None = None
    logged_by: UserSummaryOut
    total_cups: int = 0
    tasting_count: int = 0
    average_rating: float | None = None
    created_at: datetime
    updated_at: datetime


class CupTastingUpsertIn(Schema):
    cup_count: int = Field(default=1, ge=1)
    rating: int = Field(..., ge=1, le=5)
    flavor_notes: list[str] = Field(default_factory=list)
    comments: str = ""

    @field_validator("cup_count", "rating", mode="before")
    @classmethod
    def reject_booleans(cls, value: object, info: ValidationInfo) -> object:
        if isinstance(value, bool):
            raise ValueError(f"{info.field_name} must be an integer")
        return value

    @field_validator("flavor_notes")
    @classmethod
    def clean_flavor_notes(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for note in value:
            item = note.strip()
            if not item:
                continue
            key = item.casefold()
            if key not in seen:
                seen.add(key)
                cleaned.append(item)
        return cleaned

    @field_validator("comments")
    @classmethod
    def clean_comments(cls, value: str) -> str:
        return value.strip()


class CupTastingOut(Schema):
    id: UUID
    group_id: UUID
    brew_round_id: UUID
    taster: UserSummaryOut
    cup_count: int
    rating: int
    flavor_notes: list[str]
    comments: str
    created_at: datetime
    updated_at: datetime


class BrewRoundDetailOut(BrewRoundOut):
    tastings: list[CupTastingOut] = Field(default_factory=list)


class CoffeeFiltersAppliedOut(Schema):
    search: str | None = None
    method_name: str | None = None
    grind_size: GrindSize | None = None
    from_date: date | None = None
    to_date: date | None = None


class CoffeeDateRangeOut(Schema):
    min_date: date | None = None
    max_date: date | None = None


class CoffeeFiltersOut(Schema):
    applied: CoffeeFiltersAppliedOut
    available_methods: list[str] = Field(default_factory=list)
    available_grind_sizes: list[GrindSize] = Field(default_factory=list)
    date_range: CoffeeDateRangeOut


class CoffeeDetailOut(CoffeeOut):
    brew_count: int = 0
    can_delete: bool
    filters: CoffeeFiltersOut
    participated_brews: list[BrewRoundOut] = Field(default_factory=list)


class UserCupSummaryOut(Schema):
    user: UserSummaryOut
    total_cups: int
    tasting_count: int


class MethodSummaryOut(Schema):
    method_name: str
    brew_count: int
    total_cups: int


class TopRatedCoffeeOut(Schema):
    coffee_id: UUID
    origin: str
    roaster: str
    varietal_or_process: str
    roast_date: date
    bag_image_path: str | None = None
    is_active: bool
    brew_count: int
    tasting_count: int
    total_cups: int
    average_rating: float


class GroupSummaryOut(Schema):
    group_id: UUID
    from_date: date | None = None
    to_date: date | None = None
    total_brews: int = 0
    total_cups: int = 0
    total_tastings: int = 0
    cups_per_user: list[UserCupSummaryOut] = Field(default_factory=list)
    favorite_methods: list[MethodSummaryOut] = Field(default_factory=list)
    top_rated_coffees: list[TopRatedCoffeeOut] = Field(default_factory=list)
