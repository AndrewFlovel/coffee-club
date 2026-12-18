"""Update seeded default group display name to Spanish ('Club de Café')."""

from django.db import migrations


def rename_default_group_to_spanish(apps, schema_editor):
    Group = apps.get_model("coffee", "Group")
    Group.objects.filter(
        slug="default-coffee-club",
        name="Default Coffee Club",
    ).update(name="Club de Café")


def revert_default_group_to_english(apps, schema_editor):
    Group = apps.get_model("coffee", "Group")
    Group.objects.filter(
        slug="default-coffee-club",
        name="Club de Café",
    ).update(name="Default Coffee Club")


class Migration(migrations.Migration):
    dependencies = [
        ("coffee", "0004_i18n_and_brewround"),
    ]

    operations = [
        migrations.RunPython(
            rename_default_group_to_spanish,
            reverse_code=revert_default_group_to_english,
        ),
    ]
