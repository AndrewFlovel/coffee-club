"""Management command to assign Supabase's required role claim to Firebase users."""

from django.core.management.base import BaseCommand, CommandError
from firebase_admin import auth as firebase_auth

from coffee.auth import get_firebase_app
from coffee.models import UserProfile

SUPABASE_AUTHENTICATED_ROLE = "authenticated"


class Command(BaseCommand):
    """Assign custom claim {'role': 'authenticated'} to Firebase Auth users."""

    help = (
        "Set Firebase custom claim {'role': 'authenticated'} required by Supabase "
        "Third-Party Auth RLS policies (preserving existing custom claims)."
    )

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--uid",
            action="append",
            dest="uids",
            default=None,
            help="Firebase UID to update (may be passed multiple times).",
        )
        parser.add_argument(
            "--all",
            action="store_true",
            dest="sync_all",
            help="Sync all Firebase UIDs stored in UserProfile.",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Preview claim updates without modifying Firebase Auth users.",
        )

    def handle(self, *args, **options) -> None:
        raw_uids: list[str] | None = options["uids"]
        sync_all: bool = options["sync_all"]
        dry_run: bool = options["dry_run"]

        if not raw_uids and not sync_all:
            raise CommandError("Specify at least one --uid <firebase_uid> or pass --all.")

        collected: list[str] = []
        if raw_uids:
            collected.extend(raw_uids)
        if sync_all:
            collected.extend(
                UserProfile.objects.order_by("firebase_uid").values_list("firebase_uid", flat=True)
            )

        uids: list[str] = []
        seen: set[str] = set()
        for uid in collected:
            cleaned = (uid or "").strip()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                uids.append(cleaned)

        if not uids:
            self.stdout.write("No Firebase UIDs found to sync.")
            return

        app = get_firebase_app()
        updated = 0
        already_synced = 0
        failed: list[str] = []

        for uid in uids:
            try:
                user_record = firebase_auth.get_user(uid, app=app)
            except firebase_auth.UserNotFoundError:
                failed.append(uid)
                self.stdout.write(self.style.ERROR(f"[FAIL] Firebase user not found: {uid}"))
                continue

            existing_claims = dict(user_record.custom_claims or {})
            if existing_claims.get("role") == SUPABASE_AUTHENTICATED_ROLE:
                already_synced += 1
                self.stdout.write(f"[SKIP] {uid} already has role={SUPABASE_AUTHENTICATED_ROLE!r}.")
                continue

            updated_claims = {**existing_claims, "role": SUPABASE_AUTHENTICATED_ROLE}
            if dry_run:
                updated += 1
                self.stdout.write(f"[DRY-RUN] Would set custom claims for {uid}: {updated_claims}")
                continue

            firebase_auth.set_custom_user_claims(uid, updated_claims, app=app)
            updated += 1
            self.stdout.write(
                self.style.SUCCESS(f"[UPDATED] Set role={SUPABASE_AUTHENTICATED_ROLE!r} for {uid}.")
            )

        self.stdout.write(
            f"Summary: updated={updated}, already_synced={already_synced}, failed={len(failed)}."
        )
        if updated > 0 and not dry_run:
            self.stdout.write(
                "Note: Affected clients must refresh their ID token "
                "(e.g. `await user.getIdToken(true)`) to receive the new claim."
            )

        if failed:
            raise CommandError(
                f"Failed to sync Firebase claims for {len(failed)} user(s): {', '.join(failed)}"
            )
