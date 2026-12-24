"""Management command to bootstrap platform admins and group/coffee roles."""

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from coffee.models import (
    Group,
    GroupMembership,
    GroupRole,
    UserProfile,
    all_coffee_roles,
    normalize_coffee_roles,
)


def _parse_coffee_roles_arg(raw_value: str | None) -> list[str] | None:
    if raw_value is None:
        return None
    stripped = raw_value.strip()
    if not stripped:
        return []
    tokens = [token.strip() for token in stripped.split(",") if token.strip()]
    try:
        return normalize_coffee_roles(tokens)
    except ValidationError as exc:
        raise CommandError("; ".join(exc.messages)) from exc


class Command(BaseCommand):
    """Promote/revoke platform admins and assign group_role / coffee_roles."""

    help = (
        "Manage UserProfile.is_platform_admin and GroupMembership roles "
        "(group_role and coffee_roles)."
    )

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--email",
            required=True,
            help="Email address of an existing UserProfile.",
        )
        admin_group = parser.add_mutually_exclusive_group()
        admin_group.add_argument(
            "--platform-admin",
            action="store_true",
            help="Grant UserProfile.is_platform_admin = True.",
        )
        admin_group.add_argument(
            "--revoke-platform-admin",
            action="store_true",
            help="Revoke UserProfile.is_platform_admin = False.",
        )
        parser.add_argument(
            "--group-slug",
            default=None,
            help="Target Group.slug for group role or coffee role assignment.",
        )
        parser.add_argument(
            "--group-role",
            choices=GroupRole.values,
            default=None,
            help="Governance role to assign inside --group-slug (owner, admin, member).",
        )
        parser.add_argument(
            "--coffee-roles",
            default=None,
            help=(
                "Comma-separated coffee roles to assign "
                "(coffee_dealer,coffee_brewer,coffee_taster). Pass empty string '' to clear all."
            ),
        )

    def handle(self, *args, **options) -> None:
        email = options["email"].strip().lower()
        grant_platform_admin: bool = options["platform_admin"]
        revoke_platform_admin: bool = options["revoke_platform_admin"]
        raw_group_slug: str | None = options["group_slug"]
        group_slug = raw_group_slug.strip() if raw_group_slug is not None else None
        group_role: str | None = options["group_role"]
        parsed_coffee_roles = _parse_coffee_roles_arg(options["coffee_roles"])

        has_platform_action = grant_platform_admin or revoke_platform_admin
        has_membership_change = group_role is not None or parsed_coffee_roles is not None

        if has_membership_change and not group_slug:
            raise CommandError(
                "--group-slug is required when specifying --group-role or --coffee-roles."
            )
        if group_slug and not has_membership_change:
            raise CommandError(
                "Specify --group-role and/or --coffee-roles when passing --group-slug."
            )
        if not has_platform_action and not group_slug:
            raise CommandError(
                "No action specified. Pass --platform-admin, --revoke-platform-admin, "
                "or --group-slug with --group-role / --coffee-roles."
            )

        user = UserProfile.objects.filter(email__iexact=email).first()
        if user is None:
            raise CommandError(f"UserProfile not found for email: {email}")

        group: Group | None = None
        if group_slug:
            group = Group.objects.filter(slug=group_slug).first()
            if group is None:
                raise CommandError(f"Group not found for slug: {group_slug}")

        messages: list[str] = []
        with transaction.atomic():
            if grant_platform_admin or revoke_platform_admin:
                target_flag = bool(grant_platform_admin)
                user.is_platform_admin = target_flag
                user.save(update_fields=["is_platform_admin", "updated_at"])
                action_label = "granted" if target_flag else "revoked"
                messages.append(
                    f"is_platform_admin={target_flag} ({action_label}) for {user.email}"
                )

            if group is not None:
                membership = GroupMembership.objects.filter(group=group, user=user).first()
                if membership is None:
                    initial_group_role = group_role or GroupRole.MEMBER
                    if parsed_coffee_roles is not None:
                        initial_coffee_roles = parsed_coffee_roles
                    elif initial_group_role == GroupRole.OWNER:
                        initial_coffee_roles = all_coffee_roles()
                    else:
                        initial_coffee_roles = []
                    membership = GroupMembership.objects.create(
                        group=group,
                        user=user,
                        group_role=initial_group_role,
                        coffee_roles=initial_coffee_roles,
                    )
                    messages.append(
                        f"Created membership for {user.email} in {group.slug}: "
                        f"group_role={membership.group_role}, "
                        f"coffee_roles={membership.coffee_roles}"
                    )
                else:
                    changed_fields: list[str] = []
                    if group_role is not None:
                        membership.group_role = group_role
                        changed_fields.append("group_role")
                    if parsed_coffee_roles is not None:
                        membership.coffee_roles = parsed_coffee_roles
                        changed_fields.append("coffee_roles")
                    membership.save(update_fields=[*changed_fields, "updated_at"])
                    messages.append(
                        f"Updated membership for {user.email} in {group.slug}: "
                        f"group_role={membership.group_role}, "
                        f"coffee_roles={membership.coffee_roles}"
                    )

                if user.active_group_id is None:
                    user.active_group = group
                    user.save(update_fields=["active_group", "updated_at"])
                    messages.append(f"Set active_group={group.slug} for {user.email}")

        for message in messages:
            self.stdout.write(self.style.SUCCESS(message))
