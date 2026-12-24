"""Django Admin configuration for the coffee app."""

from django.contrib import admin

from coffee.models import BrewRound, CoffeeOfTheWeek, CupTasting, Group, UserProfile


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "created_at")
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("id", "created_at")


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = (
        "display_name",
        "email",
        "preferred_language",
        "knowledge_level",
        "firebase_uid",
        "default_group",
        "created_at",
    )
    list_filter = ("preferred_language", "knowledge_level", "default_group")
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


@admin.register(BrewRound)
class BrewRoundAdmin(admin.ModelAdmin):
    list_display = (
        "brew_date",
        "method_name",
        "with_milk_or_other",
        "drink_preparation",
        "milk_type",
        "grind_size",
        "dose_grams",
        "yield_grams",
        "dose_yield_ratio",
        "coffee",
        "group",
        "logged_by",
        "created_at",
    )
    list_filter = ("with_milk_or_other", "milk_type", "grind_size", "brew_date", "group")
    search_fields = (
        "method_name",
        "drink_preparation",
        "coffee__origin",
        "coffee__roaster",
        "logged_by__display_name",
    )
    readonly_fields = ("id", "group", "dose_yield_ratio", "created_at", "updated_at")
    list_select_related = ("group", "coffee", "logged_by")


@admin.register(CupTasting)
class CupTastingAdmin(admin.ModelAdmin):
    list_display = (
        "brew_round",
        "taster",
        "cup_count",
        "rating",
        "group",
        "created_at",
        "updated_at",
    )
    list_filter = ("rating", "group", "created_at")
    search_fields = (
        "taster__display_name",
        "taster__email",
        "brew_round__method_name",
        "comments",
    )
    readonly_fields = ("id", "group", "created_at", "updated_at")
    list_select_related = ("group", "brew_round", "taster")
