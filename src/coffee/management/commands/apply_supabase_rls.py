"""Management command to apply Supabase Realtime and RLS SQL idempotently."""

import re
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

DEFAULT_SQL_PATH = settings.REPO_ROOT / "sql" / "supabase_realtime_rls.sql"
_BEGIN_LINE_RE = re.compile(r"^\s*BEGIN\s*;\s*$", re.IGNORECASE | re.MULTILINE)
_COMMIT_LINE_RE = re.compile(r"^\s*COMMIT\s*;\s*$", re.IGNORECASE | re.MULTILINE)


def strip_transaction_wrappers(sql_text: str) -> str:
    """Remove standalone top-level BEGIN;/COMMIT; lines for Django transaction.atomic()."""
    cleaned = _BEGIN_LINE_RE.sub("", sql_text, count=1)
    # Remove the last standalone COMMIT; line (if present) so DO $$ blocks stay intact.
    matches = list(_COMMIT_LINE_RE.finditer(cleaned))
    if matches:
        last_match = matches[-1]
        cleaned = cleaned[: last_match.start()] + cleaned[last_match.end() :]
    return cleaned.strip()


class Command(BaseCommand):
    """Apply the idempotent Supabase Realtime publication and RLS policy SQL script."""

    help = "Apply sql/supabase_realtime_rls.sql idempotently to Supabase PostgreSQL."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--sql-file",
            type=Path,
            default=DEFAULT_SQL_PATH,
            help="Path to the SQL script to execute (default: sql/supabase_realtime_rls.sql).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Print the SQL script contents without executing it against the database.",
        )

    def handle(self, *args, **options) -> None:
        sql_path = Path(options["sql_file"])
        dry_run: bool = options["dry_run"]

        if not sql_path.is_file():
            raise CommandError(f"SQL file not found: {sql_path}")

        sql_text = sql_path.read_text(encoding="utf-8")

        if dry_run:
            self.stdout.write(f"-- Dry run: {sql_path}")
            self.stdout.write(sql_text)
            return

        if connection.vendor != "postgresql":
            raise CommandError(
                "apply_supabase_rls requires PostgreSQL/Supabase "
                f"(current backend: {connection.vendor})."
            )

        sql_body = strip_transaction_wrappers(sql_text)
        if not sql_body:
            raise CommandError(
                f"SQL file is empty after stripping transaction wrappers: {sql_path}"
            )

        with transaction.atomic():
            with connection.cursor() as cursor:
                # Pass no params so psycopg does not interpret `%I` inside DO $$ blocks.
                cursor.execute(sql_body)

        self.stdout.write(
            self.style.SUCCESS(f"Successfully applied Supabase Realtime & RLS SQL from {sql_path}.")
        )
