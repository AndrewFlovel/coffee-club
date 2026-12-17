"""Django Admin configuration for the coffee app."""

from django.contrib import admin

from coffee.models import Group, UserProfile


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
