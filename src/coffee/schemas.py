"""Pydantic/Ninja schemas for Specialty Coffee Group Tracker."""

from datetime import datetime
from uuid import UUID

from ninja import Schema
from pydantic import AnyHttpUrl, Field, field_validator, model_validator

from coffee.services.storage import UploadBucket, UploadContentType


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
    default_group: GroupOut
    created_at: datetime
    updated_at: datetime


class UserProfileUpdateIn(Schema):
    display_name: str | None = Field(default=None, max_length=150)
    avatar_url: AnyHttpUrl | None = None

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
    def reject_null_display_name(self) -> "UserProfileUpdateIn":
        if "display_name" in self.model_fields_set and self.display_name is None:
            raise ValueError("display_name cannot be null")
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
