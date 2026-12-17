"""Seed the default Coffee Club workspace group."""

from django.db import migrations


def seed_default_group(apps, schema_editor):
    Group = apps.get_model("coffee", "Group")
    Group.objects.get_or_create(
        slug="default-coffee-club",
        defaults={"name": "Default Coffee Club"},
    )


def unseed_default_group(apps, schema_editor):
    Group = apps.get_model("coffee", "Group")
    Group.objects.filter(slug="default-coffee-club").delete()


class Migration(migrations.Migration):
    dependencies = [
        ("coffee", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_default_group, reverse_code=unseed_default_group),
    ]
