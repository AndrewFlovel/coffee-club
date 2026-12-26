"""Unit tests for Phase 8 & Phase 16 Supabase Realtime, multi-group RLS SQL, and CLI."""

import re
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError
from django.db import connection as real_connection
from firebase_admin import auth as firebase_auth

from coffee.management.commands.apply_supabase_rls import strip_transaction_wrappers
from coffee.management.commands.verify_supabase_realtime_rls import (
    PRIVATE_ONLY_TABLES,
    REALTIME_TABLES,
    RLS_TABLES,
)
from coffee.management.commands.verify_supabase_realtime_rls import (
    Command as VerifyRLSCommand,
)
from coffee.models import (
    BrewRound,
    CoffeeOfTheWeek,
    CupTasting,
    Group,
    GroupInvite,
    GroupMembership,
    UserProfile,
)

SQL_PATH = settings.REPO_ROOT / "sql" / "supabase_realtime_rls.sql"


def _strip_sql_comments(sql_text: str) -> str:
    """Remove single-line `-- ...` SQL comments for active-statement assertions."""
    return re.sub(r"--.*$", "", sql_text, flags=re.MULTILINE)


class TestSupabaseRealtimeRLSSQL:
    """Validate sql/supabase_realtime_rls.sql against Django ORM models and v2.0 RLS rules."""

    def test_sql_file_exists_and_is_non_empty(self) -> None:
        assert SQL_PATH.is_file()
        content = SQL_PATH.read_text(encoding="utf-8").strip()
        assert content.startswith("--")
        assert "BEGIN;" in content
        assert "COMMIT;" in content

    def test_all_seven_model_tables_enable_rls_without_force(self) -> None:
        active_sql = _strip_sql_comments(SQL_PATH.read_text(encoding="utf-8"))
        models = (
            Group,
            UserProfile,
            GroupMembership,
            GroupInvite,
            CoffeeOfTheWeek,
            BrewRound,
            CupTasting,
        )

        for model in models:
            db_table = model._meta.db_table
            assert f"ALTER TABLE public.{db_table} ENABLE ROW LEVEL SECURITY;" in active_sql

        assert "FORCE ROW LEVEL SECURITY" not in active_sql.upper()

    def test_helper_function_uses_multi_group_membership_and_drops_legacy(self) -> None:
        active_sql = _strip_sql_comments(SQL_PATH.read_text(encoding="utf-8"))
        drop_fn_idx = active_sql.index(
            "DROP FUNCTION IF EXISTS private.coffee_current_user_group_id();"
        )

        for model in (CoffeeOfTheWeek, BrewRound, CupTasting):
            db_table = model._meta.db_table
            policy_name = f"authenticated_group_select_{db_table}"
            drop_policy_idx = active_sql.index(f'DROP POLICY IF EXISTS "{policy_name}"')
            assert drop_policy_idx < drop_fn_idx, (
                f"Policy {policy_name} must be dropped before dropping legacy helper function"
            )

        assert "auth.uid()" not in active_sql
        assert "auth.jwt() ->> 'sub'" in active_sql
        assert "CREATE SCHEMA IF NOT EXISTS private;" in active_sql
        assert (
            "CREATE OR REPLACE FUNCTION private.coffee_user_is_group_member(target_group_id uuid)"
            in active_sql
        )
        assert "RETURNS boolean" in active_sql
        assert "SECURITY DEFINER" in active_sql
        assert "SET search_path = ''" in active_sql
        assert f"FROM public.{GroupMembership._meta.db_table}" in active_sql
        assert f"INNER JOIN public.{UserProfile._meta.db_table}" in active_sql
        assert f"INNER JOIN public.{Group._meta.db_table}" in active_sql
        assert "grp.is_active = true" in active_sql
        assert (
            "GRANT EXECUTE ON FUNCTION private.coffee_user_is_group_member(uuid) TO authenticated;"
            in active_sql
        )

    def test_realtime_tables_have_group_id_replica_identity_and_publication(self) -> None:
        active_sql = _strip_sql_comments(SQL_PATH.read_text(encoding="utf-8"))
        realtime_models = (CoffeeOfTheWeek, BrewRound, CupTasting)

        for model in realtime_models:
            db_table = model._meta.db_table
            assert model._meta.get_field("group").column == "group_id"
            assert f"ALTER TABLE public.{db_table} REPLICA IDENTITY FULL;" in active_sql
            assert f"'{db_table}'" in active_sql

        assert "pubname = 'supabase_realtime'" in active_sql
        assert "ALTER PUBLICATION supabase_realtime ADD TABLE public.%I" in active_sql

    def test_policies_are_idempotent_select_only_for_authenticated_realtime_tables(self) -> None:
        active_sql = _strip_sql_comments(SQL_PATH.read_text(encoding="utf-8"))
        normalized = " ".join(active_sql.split())

        for model in (CoffeeOfTheWeek, BrewRound, CupTasting):
            db_table = model._meta.db_table
            policy_name = f"authenticated_group_select_{db_table}"
            assert f'DROP POLICY IF EXISTS "{policy_name}" ON public.{db_table};' in normalized
            assert (
                f'CREATE POLICY "{policy_name}" ON public.{db_table} '
                "FOR SELECT TO authenticated "
                "USING ((SELECT private.coffee_user_is_group_member(group_id)));"
            ) in normalized

        policy_blocks = re.findall(r"CREATE POLICY\s+[^;]+;", normalized, flags=re.IGNORECASE)
        assert len(policy_blocks) == 3

        for block in policy_blocks:
            upper = block.upper()
            assert "FOR SELECT" in upper
            assert "TO AUTHENTICATED" in upper
            assert "FOR INSERT" not in upper
            assert "FOR UPDATE" not in upper
            assert "FOR DELETE" not in upper
            assert "FOR ALL" not in upper
            assert "TO ANON" not in upper
            assert "PUBLIC.COFFEE_GROUP " not in upper
            assert "PUBLIC.COFFEE_USERPROFILE" not in upper
            assert "PUBLIC.COFFEE_GROUPMEMBERSHIP" not in upper
            assert "PUBLIC.COFFEE_GROUPINVITE" not in upper

    def test_privileges_revoke_writes_and_private_table_reads(self) -> None:
        active_sql = _strip_sql_comments(SQL_PATH.read_text(encoding="utf-8"))
        normalized = " ".join(active_sql.split())

        assert "REVOKE ALL ON TABLE" in normalized
        assert "FROM anon;" in normalized
        assert "REVOKE INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER ON TABLE" in normalized
        assert "FROM authenticated;" in normalized
        assert (
            "REVOKE SELECT ON TABLE public.coffee_group, public.coffee_userprofile, "
            "public.coffee_groupmembership, public.coffee_groupinvite FROM authenticated;"
        ) in normalized
        assert (
            "GRANT SELECT ON TABLE public.coffee_coffeeoftheweek, "
            "public.coffee_brewround, public.coffee_cuptasting TO authenticated;"
        ) in normalized


class TestApplySupabaseRLSCommand:
    """Tests for the apply_supabase_rls management command."""

    def test_strip_transaction_wrappers_preserves_inner_sql(self) -> None:
        sample = "-- header\nBEGIN;\nSELECT 1;\nDO $$ BEGIN PERFORM 1; END; $$;\nCOMMIT;\n"
        stripped = strip_transaction_wrappers(sample)
        assert not re.search(r"^\s*BEGIN\s*;\s*$", stripped, flags=re.MULTILINE)
        assert not re.search(r"^\s*COMMIT\s*;\s*$", stripped, flags=re.MULTILINE)
        assert "SELECT 1;" in stripped
        assert "DO $$ BEGIN PERFORM 1; END; $$;" in stripped

    def test_dry_run_prints_sql_without_requiring_postgres(self) -> None:
        out = StringIO()
        call_command("apply_supabase_rls", "--dry-run", stdout=out)
        output = out.getvalue()
        assert "Dry run:" in output
        assert "supabase_realtime" in output
        assert "coffee_user_is_group_member" in output
        assert "ENABLE ROW LEVEL SECURITY" in output

    def test_missing_sql_file_raises_command_error(self, tmp_path: Path) -> None:
        missing = tmp_path / "does_not_exist.sql"
        with pytest.raises(CommandError, match="SQL file not found"):
            call_command("apply_supabase_rls", "--sql-file", str(missing))

    def test_non_postgres_backend_raises_command_error(self) -> None:
        with pytest.raises(CommandError, match="requires PostgreSQL/Supabase"):
            call_command("apply_supabase_rls")

    def test_executes_raw_sql_without_params_on_postgres(self) -> None:
        mock_cursor = MagicMock()
        mock_cursor_cm = MagicMock()
        mock_cursor_cm.__enter__.return_value = mock_cursor
        mock_cursor_cm.__exit__.return_value = False

        mock_conn = MagicMock()
        mock_conn.vendor = "postgresql"
        mock_conn.cursor.return_value = mock_cursor_cm

        out = StringIO()
        with (
            patch(
                "coffee.management.commands.apply_supabase_rls.connection",
                mock_conn,
            ),
            patch(
                "coffee.management.commands.apply_supabase_rls.transaction.atomic",
            ) as mock_atomic,
        ):
            mock_atomic.return_value.__enter__.return_value = None
            mock_atomic.return_value.__exit__.return_value = False
            call_command("apply_supabase_rls", stdout=out)

        mock_atomic.assert_called_once()
        mock_cursor.execute.assert_called_once()
        args, kwargs = mock_cursor.execute.call_args
        assert len(args) == 1
        assert kwargs == {}
        assert "ALTER PUBLICATION supabase_realtime ADD TABLE public.%I" in args[0]
        assert not re.search(r"^\s*BEGIN\s*;\s*$", args[0], flags=re.MULTILINE)
        assert not re.search(r"^\s*COMMIT\s*;\s*$", args[0], flags=re.MULTILINE)
        assert "Successfully applied" in out.getvalue()


def _make_mock_pg_cursor(
    *,
    publication_tables=REALTIME_TABLES,
    replica_identity="f",
    rls_tables=RLS_TABLES,
    rls_forced=False,
    helper_secdef=True,
    legacy_helper_exists=False,
    policies=None,
    privilege_overrides=None,
    group_id_tables=REALTIME_TABLES,
):
    """Build a cursor mock responding to verify_supabase_realtime_rls catalog queries."""
    if policies is None:
        policies = [
            (table, f"authenticated_group_select_{table}", "SELECT", ["authenticated"])
            for table in REALTIME_TABLES
        ]
    privilege_overrides = privilege_overrides or {}

    last_result: list[tuple] = []

    def execute(sql: str, params=None):
        nonlocal last_result
        if "FROM pg_publication_tables" in sql:
            last_result = [(t,) for t in publication_tables]
        elif "c.relreplident" in sql:
            last_result = [(t, replica_identity) for t in REALTIME_TABLES]
        elif "c.relrowsecurity" in sql:
            last_result = [(t, t in rls_tables, rls_forced) for t in RLS_TABLES]
        elif "FROM pg_proc" in sql and "coffee_user_is_group_member" in sql:
            last_result = [] if helper_secdef is None else [(helper_secdef,)]
        elif "FROM pg_proc" in sql and "coffee_current_user_group_id" in sql:
            last_result = [(True,)] if legacy_helper_exists else []
        elif "FROM pg_policies" in sql:
            last_result = list(policies)
        elif "has_table_privilege('anon'" in sql:
            table, priv = params
            last_result = [(privilege_overrides.get(("anon", table, priv), False),)]
        elif "has_table_privilege('authenticated'" in sql:
            if "'SELECT'" in sql:
                table = params[0]
                default = table.removeprefix("public.") in REALTIME_TABLES
                last_result = [
                    (privilege_overrides.get(("authenticated", table, "SELECT"), default),)
                ]
            else:
                table, priv = params
                last_result = [(privilege_overrides.get(("authenticated", table, priv), False),)]
        elif "FROM information_schema.columns" in sql:
            last_result = [(t,) for t in group_id_tables]
        else:
            raise AssertionError(f"Unexpected SQL query in mock cursor: {sql}")

    cursor = MagicMock()
    cursor.execute.side_effect = execute
    cursor.fetchall.side_effect = lambda: list(last_result)
    cursor.fetchone.side_effect = lambda: last_result[0] if last_result else None

    cm = MagicMock()
    cm.__enter__.return_value = cursor
    cm.__exit__.return_value = False
    return cm


class TestVerifySupabaseRealtimeRLSCommand:
    """Tests for the verify_supabase_realtime_rls management command."""

    def test_non_postgres_backend_raises_command_error(self) -> None:
        with pytest.raises(CommandError, match="requires PostgreSQL/Supabase"):
            call_command("verify_supabase_realtime_rls")

    def test_healthy_postgres_catalog_passes(self) -> None:
        mock_conn = MagicMock()
        mock_conn.vendor = "postgresql"
        mock_conn.cursor.return_value = _make_mock_pg_cursor()

        out = StringIO()
        with patch(
            "coffee.management.commands.verify_supabase_realtime_rls.connection",
            mock_conn,
        ):
            call_command("verify_supabase_realtime_rls", stdout=out)

        output = out.getvalue()
        assert "[FAIL]" not in output
        assert "All Supabase Realtime & RLS checks passed." in output

    def test_reports_missing_rls_helpers_and_exposed_private_tables(self) -> None:
        bad_policies = [
            (table, f"authenticated_group_select_{table}", "SELECT", ["authenticated"])
            for table in REALTIME_TABLES
        ] + [
            ("coffee_coffeeoftheweek", "bad_insert_policy", "INSERT", ["authenticated"]),
            ("coffee_groupmembership", "bad_membership_policy", "SELECT", ["authenticated"]),
            ("coffee_groupinvite", "bad_invite_policy", "SELECT", ["authenticated"]),
        ]

        mock_conn = MagicMock()
        mock_conn.vendor = "postgresql"
        mock_conn.cursor.return_value = _make_mock_pg_cursor(
            publication_tables=("coffee_coffeeoftheweek",),
            rls_tables=tuple(t for t in RLS_TABLES if t not in ("coffee_groupinvite",)),
            helper_secdef=False,
            legacy_helper_exists=True,
            policies=bad_policies,
            privilege_overrides={
                ("authenticated", "public.coffee_groupmembership", "SELECT"): True,
                ("authenticated", "public.coffee_groupinvite", "SELECT"): True,
            },
        )

        out = StringIO()
        with patch(
            "coffee.management.commands.verify_supabase_realtime_rls.connection",
            mock_conn,
        ):
            with pytest.raises(CommandError) as exc_info:
                call_command("verify_supabase_realtime_rls", stdout=out)

        error_text = str(exc_info.value)
        assert "public.coffee_brewround" in error_text
        assert "public.coffee_cuptasting" in error_text
        assert "public.coffee_groupinvite has RLS enabled without FORCE" in error_text
        assert (
            "private.coffee_user_is_group_member(uuid) exists with SECURITY DEFINER" in error_text
        )
        assert "Legacy helper private.coffee_current_user_group_id() has been removed" in error_text
        assert "No INSERT/UPDATE/DELETE/ALL RLS policies" in error_text
        assert "coffee_groupmembership" in error_text
        assert "coffee_groupinvite" in error_text
        assert "does not have SELECT on public.coffee_groupmembership" in error_text
        assert "does not have SELECT on public.coffee_groupinvite" in error_text

    @pytest.mark.django_db
    def test_simulate_rls_checks_multigroup_removed_archived_and_rolls_back(self) -> None:
        initial_groups = Group.objects.count()
        initial_users = UserProfile.objects.count()
        initial_memberships = GroupMembership.objects.count()
        initial_coffees = CoffeeOfTheWeek.objects.count()

        real_cursor_fn = real_connection.cursor
        current_role = {"name": None}

        class _SimCursorWrapper:
            def __init__(self, inner) -> None:
                self._inner = inner
                self._rows: list[tuple] = []

            def __enter__(self):
                self._inner.__enter__()
                return self

            def __exit__(self, exc_type, exc, tb):
                return self._inner.__exit__(exc_type, exc, tb)

            def execute(self, sql: str, params=None):
                stripped = sql.strip()
                if stripped == "SET LOCAL ROLE authenticated":
                    current_role["name"] = "authenticated"
                    self._rows = []
                    return
                if stripped == "SET LOCAL ROLE anon":
                    current_role["name"] = "anon"
                    self._rows = []
                    return
                if stripped == "RESET ROLE":
                    current_role["name"] = None
                    self._rows = []
                    return
                if stripped.startswith("SELECT set_config('request.jwt.claims'"):
                    self._rows = []
                    return

                if current_role["name"] == "anon":
                    raise DatabaseError("permission denied for role anon")

                if current_role["name"] == "authenticated":
                    if stripped.startswith(
                        ("INSERT INTO public.", "UPDATE public.", "DELETE FROM public.")
                    ):
                        raise DatabaseError("permission denied for role authenticated")
                    if stripped.startswith("SELECT id FROM public."):
                        table = stripped.removeprefix("SELECT id FROM public.").strip()
                        if table in PRIVATE_ONLY_TABLES:
                            raise DatabaseError(f"permission denied for table {table}")
                        active_group_ids = set(
                            GroupMembership.objects.filter(
                                user__firebase_uid__startswith="rls-verify-user-a-",
                                group__is_active=True,
                            ).values_list("group_id", flat=True)
                        )
                        model_map = {
                            "coffee_coffeeoftheweek": CoffeeOfTheWeek,
                            "coffee_brewround": BrewRound,
                            "coffee_cuptasting": CupTasting,
                        }
                        model = model_map[table]
                        self._rows = [
                            (row_id,)
                            for row_id in model.objects.filter(
                                group_id__in=active_group_ids
                            ).values_list("id", flat=True)
                        ]
                        return

                if params is None:
                    self._inner.execute(sql)
                else:
                    self._inner.execute(sql, params)
                self._rows = []

            def fetchall(self):
                if current_role["name"] is not None:
                    return list(self._rows)
                return self._inner.fetchall()

            def __getattr__(self, name: str):
                return getattr(self._inner, name)

        out = StringIO()
        cmd = VerifyRLSCommand(stdout=out)
        failures: list[str] = []
        with patch.object(
            real_connection,
            "cursor",
            side_effect=lambda: _SimCursorWrapper(real_cursor_fn()),
        ):
            cmd._simulate_rls(failures)

        assert failures == [], f"Unexpected simulation failures: {failures}"
        output = out.getvalue()
        assert "authenticated sees active member groups only on coffee_coffeeoftheweek" in output
        assert "removed member loses SELECT on group_b in coffee_coffeeoftheweek" in output
        assert "authenticated denied SELECT on coffee_groupmembership" in output
        assert "authenticated denied SELECT on coffee_groupinvite" in output
        assert "anon denied SELECT on coffee_groupinvite" in output

        # Verify rollback removed every temporary row
        assert Group.objects.count() == initial_groups
        assert UserProfile.objects.count() == initial_users
        assert GroupMembership.objects.count() == initial_memberships
        assert CoffeeOfTheWeek.objects.count() == initial_coffees


@pytest.mark.django_db
class TestSyncFirebaseSupabaseClaimsCommand:
    """Tests for the sync_firebase_supabase_claims management command."""

    def test_requires_uid_or_all_flag(self) -> None:
        with pytest.raises(CommandError, match="Specify at least one --uid"):
            call_command("sync_firebase_supabase_claims")

    def test_merges_role_claim_into_existing_custom_claims(self) -> None:
        fake_app = object()
        user_record = SimpleNamespace(custom_claims={"tier": "founder"})
        out = StringIO()

        with (
            patch(
                "coffee.management.commands.sync_firebase_supabase_claims.get_firebase_app",
                return_value=fake_app,
            ),
            patch(
                "coffee.management.commands.sync_firebase_supabase_claims.firebase_auth.get_user",
                return_value=user_record,
            ) as mock_get_user,
            patch(
                "coffee.management.commands.sync_firebase_supabase_claims."
                "firebase_auth.set_custom_user_claims"
            ) as mock_set_claims,
        ):
            call_command("sync_firebase_supabase_claims", "--uid", "fb-uid-123", stdout=out)

        mock_get_user.assert_called_once_with("fb-uid-123", app=fake_app)
        mock_set_claims.assert_called_once_with(
            "fb-uid-123",
            {"tier": "founder", "role": "authenticated"},
            app=fake_app,
        )
        assert "updated=1" in out.getvalue()
        assert "getIdToken(true)" in out.getvalue()

    def test_skips_already_synced_user(self) -> None:
        fake_app = object()
        user_record = SimpleNamespace(custom_claims={"role": "authenticated", "tier": "pro"})
        out = StringIO()

        with (
            patch(
                "coffee.management.commands.sync_firebase_supabase_claims.get_firebase_app",
                return_value=fake_app,
            ),
            patch(
                "coffee.management.commands.sync_firebase_supabase_claims.firebase_auth.get_user",
                return_value=user_record,
            ),
            patch(
                "coffee.management.commands.sync_firebase_supabase_claims."
                "firebase_auth.set_custom_user_claims"
            ) as mock_set_claims,
        ):
            call_command("sync_firebase_supabase_claims", "--uid", "fb-uid-123", stdout=out)

        mock_set_claims.assert_not_called()
        assert "already_synced=1" in out.getvalue()

    def test_dry_run_does_not_update_firebase(self) -> None:
        fake_app = object()
        user_record = SimpleNamespace(custom_claims=None)
        out = StringIO()

        with (
            patch(
                "coffee.management.commands.sync_firebase_supabase_claims.get_firebase_app",
                return_value=fake_app,
            ),
            patch(
                "coffee.management.commands.sync_firebase_supabase_claims.firebase_auth.get_user",
                return_value=user_record,
            ),
            patch(
                "coffee.management.commands.sync_firebase_supabase_claims."
                "firebase_auth.set_custom_user_claims"
            ) as mock_set_claims,
        ):
            call_command(
                "sync_firebase_supabase_claims",
                "--uid",
                "fb-uid-123",
                "--dry-run",
                stdout=out,
            )

        mock_set_claims.assert_not_called()
        assert "[DRY-RUN]" in out.getvalue()
        assert "updated=1" in out.getvalue()

    def test_all_flag_syncs_all_user_profiles(self, default_group: Group) -> None:
        UserProfile.objects.create(
            firebase_uid="uid-alpha",
            email="alpha@example.com",
            display_name="Alpha",
            active_group=default_group,
        )
        UserProfile.objects.create(
            firebase_uid="uid-beta",
            email="beta@example.com",
            display_name="Beta",
            active_group=default_group,
        )

        fake_app = object()
        out = StringIO()

        with (
            patch(
                "coffee.management.commands.sync_firebase_supabase_claims.get_firebase_app",
                return_value=fake_app,
            ),
            patch(
                "coffee.management.commands.sync_firebase_supabase_claims.firebase_auth.get_user",
                return_value=SimpleNamespace(custom_claims={}),
            ) as mock_get_user,
            patch(
                "coffee.management.commands.sync_firebase_supabase_claims."
                "firebase_auth.set_custom_user_claims"
            ) as mock_set_claims,
        ):
            call_command("sync_firebase_supabase_claims", "--all", stdout=out)

        assert mock_get_user.call_count == 2
        assert mock_set_claims.call_count == 2
        mock_set_claims.assert_any_call("uid-alpha", {"role": "authenticated"}, app=fake_app)
        mock_set_claims.assert_any_call("uid-beta", {"role": "authenticated"}, app=fake_app)

    def test_all_flag_with_no_profiles_exits_cleanly(self) -> None:
        out = StringIO()
        with patch(
            "coffee.management.commands.sync_firebase_supabase_claims.get_firebase_app"
        ) as mock_app:
            call_command("sync_firebase_supabase_claims", "--all", stdout=out)

        mock_app.assert_not_called()
        assert "No Firebase UIDs found to sync." in out.getvalue()

    def test_user_not_found_continues_and_raises_command_error(self) -> None:
        fake_app = object()
        out = StringIO()

        def fake_get_user(uid: str, app=None):
            if uid == "missing-uid":
                raise firebase_auth.UserNotFoundError("not found")
            return SimpleNamespace(custom_claims={})

        with (
            patch(
                "coffee.management.commands.sync_firebase_supabase_claims.get_firebase_app",
                return_value=fake_app,
            ),
            patch(
                "coffee.management.commands.sync_firebase_supabase_claims.firebase_auth.get_user",
                side_effect=fake_get_user,
            ),
            patch(
                "coffee.management.commands.sync_firebase_supabase_claims."
                "firebase_auth.set_custom_user_claims"
            ) as mock_set_claims,
        ):
            with pytest.raises(CommandError, match="missing-uid"):
                call_command(
                    "sync_firebase_supabase_claims",
                    "--uid",
                    "missing-uid",
                    "--uid",
                    "valid-uid",
                    stdout=out,
                )

        mock_set_claims.assert_called_once_with(
            "valid-uid",
            {"role": "authenticated"},
            app=fake_app,
        )
        assert "failed=1" in out.getvalue()
