# Reversible data migration backfilling v1 users into GroupMembership rows.

from django.db import migrations

ALL_COFFEE_ROLES = ["coffee_dealer", "coffee_brewer", "coffee_taster"]


def backfill_group_memberships(apps, schema_editor):
    UserProfile = apps.get_model("coffee", "UserProfile")
    GroupMembership = apps.get_model("coffee", "GroupMembership")

    for profile in UserProfile.objects.exclude(active_group_id__isnull=True):
        GroupMembership.objects.get_or_create(
            group_id=profile.active_group_id,
            user_id=profile.id,
            defaults={
                "group_role": "member",
                "coffee_roles": list(ALL_COFFEE_ROLES),
            },
        )


def reverse_backfill_group_memberships(apps, schema_editor):
    GroupMembership = apps.get_model("coffee", "GroupMembership")

    for membership in GroupMembership.objects.filter(
        invited_by__isnull=True,
        group_role="member",
    ).select_related("user"):
        if (
            membership.group_id == membership.user.active_group_id
            and membership.coffee_roles == ALL_COFFEE_ROLES
        ):
            membership.delete()


class Migration(migrations.Migration):

    dependencies = [
        ("coffee", "0009_v2_groups_memberships_invites"),
    ]

    operations = [
        migrations.RunPython(
            backfill_group_memberships,
            reverse_code=reverse_backfill_group_memberships,
        ),
    ]
