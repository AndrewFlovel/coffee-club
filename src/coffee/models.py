"""Django ORM models for Specialty Coffee Group Tracker."""

import uuid

from django.db import models

DEFAULT_GROUP_NAME = "Default Coffee Club"
DEFAULT_GROUP_SLUG = "default-coffee-club"


class Group(models.Model):
    """Workspace group isolating coffees, brew rounds, and tastings."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=120)
    slug = models.SlugField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class UserProfile(models.Model):
    """Authenticated user profile linked to a Firebase UID and default group."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    firebase_uid = models.CharField(max_length=128, unique=True, db_index=True)
    email = models.EmailField(unique=True)
    display_name = models.CharField(max_length=150)
    avatar_url = models.URLField(blank=True, null=True)  # noqa: DJ001
    default_group = models.ForeignKey(
        Group,
        on_delete=models.PROTECT,
        related_name="members",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_name", "email"]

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
        verbose_name = "Coffee of the Week"
        verbose_name_plural = "Coffees of the Week"

    def __str__(self) -> str:
        return f"{self.roaster} - {self.origin} ({self.roast_date})"
