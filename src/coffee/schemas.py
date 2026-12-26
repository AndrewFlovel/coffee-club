"""Pydantic/Ninja schemas for Specialty Coffee Group Tracker."""

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from ninja import Schema
from pydantic import (
    AnyHttpUrl,
    BeforeValidator,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)

from coffee.models import (
    COFFEE_ROLE_ORDER,
    CoffeeRole,
    GrindSize,
    GroupRole,
    InviteType,
    Language,
    MilkType,
)
from coffee.services.storage import UploadBucket, UploadContentType

_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def _strip_blank_to_none(value: object) -> object:
    if isinstance(value, str):
        cleaned = value.strip()
        return cleaned or None
    return value


def _validate_email_address(value: str, field_name: str = "email") -> str:
    cleaned = value.strip().lower()
    if not cleaned:
        raise ValueError(f"{field_name} must not be blank")
    try:
        validate_email(cleaned)
    except DjangoValidationError as exc:
        raise ValueError(f"{field_name} must be a valid email address") from exc
    return cleaned


def _normalize_coffee_role_list(roles: list[CoffeeRole]) -> list[CoffeeRole]:
    seen = {role.value if isinstance(role, CoffeeRole) else str(role) for role in roles}
    return [CoffeeRole(role) for role in COFFEE_ROLE_ORDER if role in seen]


def _validate_slug(value: str) -> str:
    cleaned = value.strip().lower()
    if not cleaned or len(cleaned) > 140 or not _SLUG_RE.match(cleaned):
        raise ValueError("slug must contain lowercase letters, numbers, and hyphens only")
    return cleaned


GrindSizeQuery = Annotated[GrindSize | None, BeforeValidator(_strip_blank_to_none)]
DrinkPreparationCategory = Literal["milk", "specialty"]
KnowledgeTier = Literal["beginner", "intermediate", "advanced"]
QuestionInputType = Literal["single_select", "multi_select", "open"]
InviteStatus = Literal["active", "expired", "exhausted", "revoked", "declined"]
AssignableInviteGroupRole = Literal["member", "admin"]


def resolve_knowledge_tier(knowledge_level: int) -> KnowledgeTier:
    """Map a 0..5 knowledge level to its adaptive question tier."""
    if knowledge_level <= 1:
        return "beginner"
    if knowledge_level <= 3:
        return "intermediate"
    return "advanced"


class GroupOut(Schema):
    id: UUID
    name: str
    slug: str
    description: str = ""
    is_active: bool = True


class UserSummaryOut(Schema):
    id: UUID
    display_name: str
    avatar_url: str | None = None


class MyGroupMembershipOut(Schema):
    group_id: UUID
    group: GroupOut
    group_role: GroupRole
    coffee_roles: list[CoffeeRole]
    member_count: int = 0
    joined_at: datetime


class UserProfileOut(Schema):
    id: UUID
    firebase_uid: str
    email: str
    display_name: str
    avatar_url: str | None = None
    preferred_language: Language
    knowledge_level: int = Field(default=0, ge=0, le=5)
    is_platform_admin: bool = False
    active_group: GroupOut | None = None
    active_membership: MyGroupMembershipOut | None = None
    memberships: list[MyGroupMembershipOut] = Field(default_factory=list)
    pending_invites_count: int = 0
    created_at: datetime
    updated_at: datetime


class UserProfileUpdateIn(Schema):
    display_name: str | None = Field(default=None, max_length=150)
    avatar_url: AnyHttpUrl | None = None
    preferred_language: Language | None = None
    knowledge_level: int | None = Field(default=None, ge=0, le=5)
    active_group_id: UUID | None = None

    @field_validator("knowledge_level", mode="before")
    @classmethod
    def reject_knowledge_level_boolean(cls, value: object) -> object:
        if isinstance(value, bool):
            raise ValueError("knowledge_level must be an integer")
        return value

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
        for field_name in (
            "display_name",
            "preferred_language",
            "knowledge_level",
            "active_group_id",
        ):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


class LanguageOptionOut(Schema):
    code: Language
    label: str


class ChoiceOptionOut(Schema):
    value: str
    label: str


class RoleOptionOut(Schema):
    value: str
    label: str
    description: str


class DrinkPreparationOptionOut(Schema):
    label: str
    category: DrinkPreparationCategory


class KnowledgeLevelOptionOut(Schema):
    level: int = Field(..., ge=0, le=5)
    tier: KnowledgeTier
    label: str


class ApiMetaOut(Schema):
    language: Language
    default_language: Language
    supported_languages: list[LanguageOptionOut]
    grind_sizes: list[ChoiceOptionOut]
    milk_types: list[ChoiceOptionOut] = Field(default_factory=list)
    drink_preparations: list[DrinkPreparationOptionOut] = Field(default_factory=list)
    knowledge_levels: list[KnowledgeLevelOptionOut] = Field(default_factory=list)
    group_roles: list[RoleOptionOut] = Field(default_factory=list)
    coffee_roles: list[RoleOptionOut] = Field(default_factory=list)


class GroupCreateIn(Schema):
    name: str = Field(..., min_length=1, max_length=120)
    slug: str | None = Field(default=None, max_length=140)
    description: str = Field(default="", max_length=1000)
    owner_email: str | None = Field(default=None, max_length=254)
    initial_owner_coffee_roles: list[CoffeeRole] | None = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("name must not be blank")
        return cleaned

    @field_validator("slug")
    @classmethod
    def validate_optional_slug(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_slug(value)

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str) -> str:
        return value.strip()

    @field_validator("owner_email")
    @classmethod
    def validate_optional_owner_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_email_address(value, "owner_email")

    @field_validator("initial_owner_coffee_roles")
    @classmethod
    def normalize_initial_coffee_roles(
        cls,
        value: list[CoffeeRole] | None,
    ) -> list[CoffeeRole] | None:
        if value is None:
            return None
        return _normalize_coffee_role_list(value)

    @model_validator(mode="after")
    def reject_null_non_nullable_fields(self) -> "GroupCreateIn":
        for field_name in ("name", "description", "initial_owner_coffee_roles"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


class GroupPatchIn(Schema):
    name: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    is_active: bool | None = None

    @field_validator("name")
    @classmethod
    def validate_optional_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("name must not be blank")
        return cleaned

    @field_validator("description")
    @classmethod
    def clean_optional_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip()

    @model_validator(mode="after")
    def reject_null_non_nullable_fields(self) -> "GroupPatchIn":
        for field_name in ("name", "description", "is_active"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


class GroupDetailOut(GroupOut):
    member_count: int = 0
    owner_count: int = 0
    created_by: UserSummaryOut | None = None
    my_membership: MyGroupMembershipOut | None = None
    created_at: datetime
    updated_at: datetime


class GroupMemberOut(Schema):
    id: UUID
    group_id: UUID
    user: UserSummaryOut
    email: str
    group_role: GroupRole
    coffee_roles: list[CoffeeRole]
    invited_by: UserSummaryOut | None = None
    joined_at: datetime
    updated_at: datetime


class GroupMemberPatchIn(Schema):
    group_role: GroupRole | None = None
    coffee_roles: list[CoffeeRole] | None = None

    @field_validator("coffee_roles")
    @classmethod
    def normalize_roles(cls, value: list[CoffeeRole] | None) -> list[CoffeeRole] | None:
        if value is None:
            return None
        return _normalize_coffee_role_list(value)

    @model_validator(mode="after")
    def reject_null_non_nullable_fields(self) -> "GroupMemberPatchIn":
        for field_name in ("group_role", "coffee_roles"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


class GroupInviteCreateIn(Schema):
    invite_type: InviteType = InviteType.LINK
    invited_email: str | None = Field(default=None, max_length=254)
    assigned_group_role: AssignableInviteGroupRole = "member"
    assigned_coffee_roles: list[CoffeeRole] = Field(
        default_factory=lambda: [CoffeeRole.COFFEE_TASTER]
    )
    max_uses: int | None = Field(default=None, ge=1)
    expires_in_days: int | None = Field(default=7, ge=1, le=365)

    @field_validator("max_uses", "expires_in_days", mode="before")
    @classmethod
    def reject_booleans(cls, value: object, info: ValidationInfo) -> object:
        if isinstance(value, bool):
            raise ValueError(f"{info.field_name} must be an integer")
        return value

    @field_validator("invited_email")
    @classmethod
    def validate_optional_invited_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_email_address(value, "invited_email")

    @field_validator("assigned_coffee_roles")
    @classmethod
    def normalize_assigned_roles(cls, value: list[CoffeeRole]) -> list[CoffeeRole]:
        return _normalize_coffee_role_list(value)

    @model_validator(mode="after")
    def validate_invite_type_rules(self) -> "GroupInviteCreateIn":
        for field_name in ("invite_type", "assigned_group_role", "assigned_coffee_roles"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")

        if self.invite_type == InviteType.EMAIL:
            if not self.invited_email:
                raise ValueError("invited_email is required for email invites")
            self.max_uses = 1
        elif self.invite_type == InviteType.LINK and self.invited_email is not None:
            raise ValueError("invited_email must be null for link invites")

        return self


class GroupInviteOut(Schema):
    id: UUID
    group_id: UUID
    code: str
    join_path: str
    invite_type: InviteType
    invited_email: str | None = None
    assigned_group_role: GroupRole
    assigned_coffee_roles: list[CoffeeRole]
    max_uses: int | None = None
    use_count: int
    status: InviteStatus
    expires_at: datetime | None = None
    revoked_at: datetime | None = None
    declined_at: datetime | None = None
    created_by: UserSummaryOut | None = None
    created_at: datetime


class PendingInviteOut(Schema):
    id: UUID
    code: str
    join_path: str
    group: GroupOut
    assigned_group_role: GroupRole
    assigned_coffee_roles: list[CoffeeRole]
    expires_at: datetime | None = None
    invited_by: UserSummaryOut | None = None
    created_at: datetime


class InvitePreviewOut(Schema):
    id: UUID
    code: str
    invite_type: InviteType
    group: GroupOut
    member_count: int = 0
    assigned_group_role: GroupRole
    assigned_coffee_roles: list[CoffeeRole]
    status: InviteStatus
    expires_at: datetime | None = None
    invited_by: UserSummaryOut | None = None
    already_member: bool = False


class PlatformGroupSummaryOut(GroupOut):
    member_count: int = 0
    owner_count: int = 0
    created_by: UserSummaryOut | None = None
    created_at: datetime
    updated_at: datetime


class AssignGroupOwnerIn(Schema):
    email: str | None = Field(default=None, max_length=254)
    user_id: UUID | None = None
    coffee_roles: list[CoffeeRole] | None = None

    @field_validator("email")
    @classmethod
    def validate_optional_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_email_address(value, "email")

    @field_validator("coffee_roles")
    @classmethod
    def normalize_owner_coffee_roles(
        cls,
        value: list[CoffeeRole] | None,
    ) -> list[CoffeeRole] | None:
        if value is None:
            return None
        return _normalize_coffee_role_list(value)

    @model_validator(mode="after")
    def validate_target_identifier(self) -> "AssignGroupOwnerIn":
        if "coffee_roles" in self.model_fields_set and self.coffee_roles is None:
            raise ValueError("coffee_roles cannot be null")
        if self.email is None and self.user_id is None:
            raise ValueError("Either email or user_id is required")
        return self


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
    code: str | None = None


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
    with_milk_or_other: bool = False
    drink_preparation: str | None = Field(default=None, max_length=100)
    milk_type: MilkType | None = None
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

    @field_validator("drink_preparation", "brew_image_path")
    @classmethod
    def validate_optional_create_text(cls, value: str | None, info: ValidationInfo) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError(f"{info.field_name} must not be blank")
        return cleaned

    @model_validator(mode="after")
    def validate_milk_or_other_fields(self) -> "BrewRoundIn":
        if self.with_milk_or_other:
            if self.drink_preparation is None:
                raise ValueError("drink_preparation is required when with_milk_or_other is true")
        elif self.drink_preparation is not None or self.milk_type is not None:
            raise ValueError(
                "drink_preparation and milk_type cannot be set when with_milk_or_other is false"
            )
        return self


class BrewRoundPatchIn(Schema):
    coffee_id: UUID | None = None
    brew_date: date | None = None
    method_name: str | None = Field(default=None, max_length=100)
    with_milk_or_other: bool | None = None
    drink_preparation: str | None = Field(default=None, max_length=100)
    milk_type: MilkType | None = None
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

    @field_validator("method_name", "drink_preparation", "brew_image_path")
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
            "with_milk_or_other",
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
    with_milk_or_other: bool = False
    drink_preparation: str | None = None
    milk_type: MilkType | None = None
    grind_size: GrindSize
    dose_grams: float
    yield_grams: float
    dose_yield_ratio: str
    brew_image_path: str | None = None
    logged_by: UserSummaryOut
    total_cups: int = 0
    tasting_count: int = 0
    average_rating: float | None = None
    can_edit: bool = False
    can_delete: bool = False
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


class TastingQuestionOut(Schema):
    id: str = Field(..., min_length=1, max_length=32)
    prompt: str = Field(..., min_length=1, max_length=500)
    input_type: QuestionInputType
    options: list[str] = Field(default_factory=list)
    placeholder: str | None = Field(default=None, max_length=250)

    @field_validator("id", "prompt")
    @classmethod
    def validate_non_blank_text(cls, value: str, info: ValidationInfo) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError(f"{info.field_name} must not be blank")
        return cleaned

    @field_validator("placeholder")
    @classmethod
    def normalize_placeholder(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def validate_options_for_input_type(self) -> "TastingQuestionOut":
        cleaned_options: list[str] = []
        seen: set[str] = set()
        for raw_option in self.options:
            item = raw_option.strip()
            if not item:
                continue
            key = item.casefold()
            if key not in seen:
                seen.add(key)
                cleaned_options.append(item)

        if self.input_type in ("single_select", "multi_select"):
            if len(cleaned_options) < 2:
                raise ValueError(f"{self.input_type} questions require at least 2 options")
            self.options = cleaned_options
        else:
            self.options = []
        return self


class TastingAgentQuestionsOut(Schema):
    brew_round_id: UUID
    knowledge_level: int = Field(..., ge=0, le=5)
    knowledge_tier: KnowledgeTier
    language: Language
    cup_count_default: int = Field(default=1, ge=1)
    questions: list[TastingQuestionOut] = Field(..., min_length=3, max_length=3)

    @model_validator(mode="after")
    def validate_questions_and_tier_rules(self) -> "TastingAgentQuestionsOut":
        expected_tier = resolve_knowledge_tier(self.knowledge_level)
        if self.knowledge_tier != expected_tier:
            raise ValueError(
                f"knowledge_tier '{self.knowledge_tier}' does not match "
                f"knowledge_level {self.knowledge_level} (expected '{expected_tier}')"
            )

        ids = [question.id for question in self.questions]
        if len(set(ids)) != len(ids):
            raise ValueError("question ids must be unique")

        open_count = sum(1 for question in self.questions if question.input_type == "open")
        if self.knowledge_tier == "beginner" and open_count != 0:
            raise ValueError("beginner tier (levels 0-1) must contain only selectable questions")
        if self.knowledge_tier == "intermediate" and open_count != 1:
            raise ValueError(
                "intermediate tier (levels 2-3) must contain 2 selectable "
                "questions and 1 open question"
            )
        if self.knowledge_tier == "advanced" and open_count < 2:
            raise ValueError("advanced tier (levels 4-5) must contain at least 2 open questions")

        return self


class TastingQuestionAnswerIn(Schema):
    question_id: str = Field(..., min_length=1, max_length=32)
    prompt: str = Field(..., min_length=1, max_length=500)
    input_type: QuestionInputType
    selected_options: list[str] = Field(default_factory=list)
    open_answer: str = ""

    @field_validator("question_id", "prompt")
    @classmethod
    def validate_required_strings(cls, value: str, info: ValidationInfo) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError(f"{info.field_name} must not be blank")
        return cleaned

    @model_validator(mode="after")
    def validate_answer_matches_input_type(self) -> "TastingQuestionAnswerIn":
        cleaned_options: list[str] = []
        seen: set[str] = set()
        for raw_option in self.selected_options:
            item = raw_option.strip()
            if not item:
                continue
            key = item.casefold()
            if key not in seen:
                seen.add(key)
                cleaned_options.append(item)

        cleaned_open = self.open_answer.strip()

        if self.input_type == "single_select" and len(cleaned_options) != 1:
            raise ValueError("single_select requires exactly 1 selected option")
        if self.input_type == "multi_select" and len(cleaned_options) < 1:
            raise ValueError("multi_select requires at least 1 selected option")
        if self.input_type == "open" and not cleaned_open:
            raise ValueError("open question requires a non-blank open_answer")

        self.selected_options = cleaned_options
        self.open_answer = cleaned_open
        return self


class TastingAgentSubmitIn(Schema):
    cup_count: int = Field(default=1, ge=1)
    rating: int | None = Field(default=None, ge=1, le=5)
    answers: list[TastingQuestionAnswerIn] = Field(..., min_length=3, max_length=3)

    @field_validator("cup_count", "rating", mode="before")
    @classmethod
    def reject_booleans(cls, value: object, info: ValidationInfo) -> object:
        if isinstance(value, bool):
            raise ValueError(f"{info.field_name} must be an integer")
        return value

    @model_validator(mode="after")
    def validate_unique_question_ids(self) -> "TastingAgentSubmitIn":
        question_ids = [answer.question_id for answer in self.answers]
        if len(set(question_ids)) != len(question_ids):
            raise ValueError("answers must reference 3 distinct question_id values")
        return self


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
    can_edit: bool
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
