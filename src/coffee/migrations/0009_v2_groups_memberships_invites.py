# Generated manually for Phase 13 v2.0 multi-group schema.

import uuid

import django.db.models.deletion
from django.db import migrations, models

import coffee.models


class Migration(migrations.Migration):

    dependencies = [
        ("coffee", "0008_brewround_milk_or_other"),
    ]

    operations = [
        migrations.AddField(
            model_name="group",
            name="created_by",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="created_groups",
                to="coffee.userprofile",
            ),
        ),
        migrations.AddField(
            model_name="group",
            name="description",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AddField(
            model_name="group",
            name="is_active",
            field=models.BooleanField(db_index=True, default=True),
        ),
        migrations.AddField(
            model_name="group",
            name="updated_at",
            field=models.DateTimeField(auto_now=True),
        ),
        migrations.AlterField(
            model_name="group",
            name="slug",
            field=models.SlugField(max_length=140, unique=True),
        ),
        migrations.AddField(
            model_name="userprofile",
            name="is_platform_admin",
            field=models.BooleanField(db_index=True, default=False),
        ),
        migrations.RenameField(
            model_name="userprofile",
            old_name="default_group",
            new_name="active_group",
        ),
        migrations.AlterField(
            model_name="userprofile",
            name="active_group",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="active_users",
                to="coffee.group",
            ),
        ),
        migrations.CreateModel(
            name="GroupInvite",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("code", models.CharField(db_index=True, max_length=32, unique=True)),
                (
                    "invite_type",
                    models.CharField(
                        choices=[("link", "Enlace compartible"), ("email", "Correo específico")],
                        default="link",
                        max_length=10,
                    ),
                ),
                (
                    "invited_email",
                    models.EmailField(blank=True, db_index=True, max_length=254, null=True),
                ),
                (
                    "assigned_group_role",
                    models.CharField(
                        choices=[
                            ("owner", "Propietario"),
                            ("admin", "Administrador"),
                            ("member", "Miembro"),
                        ],
                        default="member",
                        max_length=20,
                    ),
                ),
                (
                    "assigned_coffee_roles",
                    models.JSONField(
                        blank=True,
                        default=coffee.models.default_invite_coffee_roles,
                        encoder=coffee.models.UTF8JSONEncoder,
                    ),
                ),
                ("max_uses", models.PositiveIntegerField(blank=True, null=True)),
                ("use_count", models.PositiveIntegerField(default=0)),
                ("expires_at", models.DateTimeField(blank=True, db_index=True, null=True)),
                ("revoked_at", models.DateTimeField(blank=True, null=True)),
                ("declined_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="created_invites",
                        to="coffee.userprofile",
                    ),
                ),
                (
                    "group",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="invites",
                        to="coffee.group",
                    ),
                ),
            ],
            options={
                "verbose_name": "Invitación de grupo",
                "verbose_name_plural": "Invitaciones de grupo",
                "ordering": ["-created_at", "id"],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("assigned_group_role", "owner"), _negated=True),
                        name="groupinvite_no_owner_role",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("max_uses__isnull", True),
                            ("max_uses__gte", 1),
                            _connector="OR",
                        ),
                        name="groupinvite_valid_max_uses",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(
                                ("invite_type", "email"),
                                ("invited_email__isnull", False),
                                models.Q(("invited_email", ""), _negated=True),
                                ("max_uses", 1),
                            ),
                            models.Q(("invite_type", "link"), ("invited_email__isnull", True)),
                            _connector="OR",
                        ),
                        name="groupinvite_type_email_consistency",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="GroupMembership",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                (
                    "group_role",
                    models.CharField(
                        choices=[
                            ("owner", "Propietario"),
                            ("admin", "Administrador"),
                            ("member", "Miembro"),
                        ],
                        db_index=True,
                        default="member",
                        max_length=20,
                    ),
                ),
                (
                    "coffee_roles",
                    models.JSONField(
                        blank=True,
                        default=list,
                        encoder=coffee.models.UTF8JSONEncoder,
                    ),
                ),
                ("joined_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "group",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="memberships",
                        to="coffee.group",
                    ),
                ),
                (
                    "invited_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="sent_group_joins",
                        to="coffee.userprofile",
                    ),
                ),
                (
                    "user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="memberships",
                        to="coffee.userprofile",
                    ),
                ),
            ],
            options={
                "verbose_name": "Membresía de grupo",
                "verbose_name_plural": "Membresías de grupo",
                "ordering": ["joined_at", "id"],
                "indexes": [
                    models.Index(fields=["user", "group"], name="idx_membership_user_group"),
                    models.Index(fields=["group", "group_role"], name="idx_membership_group_role"),
                ],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("group", "user"),
                        name="unique_user_per_group",
                    ),
                ],
            },
        ),
    ]
