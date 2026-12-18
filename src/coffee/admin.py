"""Django Admin configuration for the coffee app."""

from django.contrib import admin

from coffee.models import CoffeeOfTheWeek, Group, UserProfile


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "created_at")
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("id", "created_at")


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("display_name", "email", "firebase_uid", "default_group", "created_at")
    list_filter = ("default_group",)
    search_fields = ("display_name", "email", "firebase_uid")
    readonly_fields = ("id", "created_at", "updated_at")
    list_select_related = ("default_group",)


@admin.register(CoffeeOfTheWeek)
class CoffeeOfTheWeekAdmin(admin.ModelAdmin):
    list_display = (
        "origin",
        "roaster",
        "varietal_or_process",
        "roast_date",
        "is_active",
        "group",
        "created_by",
        "created_at",
    )
    list_filter = ("is_active", "group", "roast_date")
    search_fields = ("origin", "roaster", "varietal_or_process")
    readonly_fields = ("id", "created_at", "updated_at")
    list_select_related = ("group", "created_by")
