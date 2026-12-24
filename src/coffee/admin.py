"""Django Admin configuration for the coffee app."""

from django.contrib import admin

from coffee.models import (
    BrewRound,
    CoffeeOfTheWeek,
    CupTasting,
    Group,
    GroupInvite,
    GroupMembership,
    UserProfile,
)


class GroupMembershipInline(admin.TabularInline):
    model = GroupMembership
    extra = 0
    fields = ("user", "group_role", "coffee_roles", "invited_by", "joined_at")
    readonly_fields = ("joined_at",)
    autocomplete_fields = ("user", "invited_by")


@admin.register(Group)
class GroupAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "is_active", "created_by", "created_at", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("name", "slug", "description")
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("id", "created_at", "updated_at")
    list_select_related = ("created_by",)
    inlines = [GroupMembershipInline]


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = (
        "display_name",
        "email",
        "is_platform_admin",
        "preferred_language",
        "knowledge_level",
        "firebase_uid",
        "active_group",
        "created_at",
    )
    list_filter = ("is_platform_admin", "preferred_language", "knowledge_level", "active_group")
    search_fields = ("display_name", "email", "firebase_uid")
    readonly_fields = ("id", "created_at", "updated_at")
    list_select_related = ("active_group",)


@admin.register(GroupMembership)
class GroupMembershipAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "group",
        "group_role",
        "coffee_roles",
        "invited_by",
        "joined_at",
        "updated_at",
    )
    list_filter = ("group_role", "group")
    search_fields = ("user__display_name", "user__email", "group__name", "group__slug")
    readonly_fields = ("id", "joined_at", "updated_at")
    list_select_related = ("group", "user", "invited_by")


@admin.register(GroupInvite)
class GroupInviteAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "group",
        "invite_type",
        "invited_email",
        "assigned_group_role",
        "use_count",
        "max_uses",
        "expires_at",
        "revoked_at",
        "declined_at",
        "created_at",
    )
    list_filter = ("invite_type", "assigned_group_role", "group")
    search_fields = ("code", "invited_email", "group__name", "group__slug")
    readonly_fields = ("id", "use_count", "created_at")
    list_select_related = ("group", "created_by")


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
