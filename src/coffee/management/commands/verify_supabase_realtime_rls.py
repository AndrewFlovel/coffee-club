"""Management command to verify Supabase Realtime publication, privileges, and RLS."""

import json
import uuid
from datetime import date
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, connection, transaction

from coffee.models import (
    BrewRound,
    CoffeeOfTheWeek,
    CupTasting,
    GrindSize,
    Group,
    GroupMembership,
    GroupRole,
    UserProfile,
)

RLS_TABLES = (
    "coffee_group",
    "coffee_userprofile",
    "coffee_groupmembership",
    "coffee_groupinvite",
    "coffee_coffeeoftheweek",
    "coffee_brewround",
    "coffee_cuptasting",
)
REALTIME_TABLES = (
    "coffee_coffeeoftheweek",
    "coffee_brewround",
    "coffee_cuptasting",
)
PRIVATE_ONLY_TABLES = (
    "coffee_group",
    "coffee_userprofile",
    "coffee_groupmembership",
    "coffee_groupinvite",
)
WRITE_PRIVILEGES = ("INSERT", "UPDATE", "DELETE")


class Command(BaseCommand):
    """Verify Supabase PostgreSQL Realtime publication, RLS policies, and role privileges."""

    help = "Verify Supabase Realtime publication, RLS policies, and privileges for coffee_* tables."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--simulate-rls",
            action="store_true",
            help=(
                "Run a rolled-back behavioral simulation as anon and authenticated roles "
                "using temporary rows across active, non-member, archived, and removed groups."
            ),
        )

    def _record(self, failures: list[str], ok: bool, message: str) -> None:
        if ok:
            self.stdout.write(self.style.SUCCESS(f"[PASS] {message}"))
        else:
            failures.append(message)
            self.stdout.write(self.style.ERROR(f"[FAIL] {message}"))

    def handle(self, *args, **options) -> None:
        if connection.vendor != "postgresql":
            raise CommandError(
                "verify_supabase_realtime_rls requires PostgreSQL/Supabase "
                f"(current backend: {connection.vendor})."
            )

        failures: list[str] = []
        with connection.cursor() as cursor:
            self._check_publication(cursor, failures)
            self._check_replica_identity(cursor, failures)
            self._check_rls_enabled(cursor, failures)
            self._check_helper_function(cursor, failures)
            self._check_policies(cursor, failures)
            self._check_table_privileges(cursor, failures)
            self._check_group_id_columns(cursor, failures)

        if options["simulate_rls"]:
            self._simulate_rls(failures)

        if failures:
            summary = "\n".join(f"  - {item}" for item in failures)
            raise CommandError(
                f"Supabase Realtime/RLS verification failed ({len(failures)} check(s)):\n{summary}"
            )

        self.stdout.write(self.style.SUCCESS("All Supabase Realtime & RLS checks passed."))

    def _check_publication(self, cursor, failures: list[str]) -> None:
        cursor.execute(
            """
            SELECT tablename
            FROM pg_publication_tables
            WHERE pubname = 'supabase_realtime'
              AND schemaname = 'public'
              AND tablename = ANY(%s)
            """,
            [list(REALTIME_TABLES)],
        )
        present = {row[0] for row in cursor.fetchall()}
        for table in REALTIME_TABLES:
            self._record(
                failures,
                table in present,
                f"Publication 'supabase_realtime' includes public.{table}",
            )

    def _check_replica_identity(self, cursor, failures: list[str]) -> None:
        cursor.execute(
            """
            SELECT c.relname, c.relreplident
            FROM pg_class AS c
            JOIN pg_namespace AS n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public'
              AND c.relname = ANY(%s)
            """,
            [list(REALTIME_TABLES)],
        )
        identities = {row[0]: row[1] for row in cursor.fetchall()}
        for table in REALTIME_TABLES:
            self._record(
                failures,
                identities.get(table) == "f",
                f"public.{table} has REPLICA IDENTITY FULL",
            )

    def _check_rls_enabled(self, cursor, failures: list[str]) -> None:
        cursor.execute(
            """
            SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
            FROM pg_class AS c
            JOIN pg_namespace AS n ON n.oid = c.relnamespace
            WHERE n.nspname = 'public'
              AND c.relname = ANY(%s)
            """,
            [list(RLS_TABLES)],
        )
        states = {row[0]: (bool(row[1]), bool(row[2])) for row in cursor.fetchall()}
        for table in RLS_TABLES:
            state = states.get(table)
            enabled = state is not None and state[0]
            not_forced = state is not None and not state[1]
            self._record(
                failures,
                enabled and not_forced,
                f"public.{table} has RLS enabled without FORCE",
            )

    def _check_helper_function(self, cursor, failures: list[str]) -> None:
        cursor.execute(
            """
            SELECT p.prosecdef
            FROM pg_proc AS p
            JOIN pg_namespace AS n ON n.oid = p.pronamespace
            WHERE n.nspname = 'private'
              AND p.proname = 'coffee_user_is_group_member'
            """
        )
        row = cursor.fetchone()
        self._record(
            failures,
            row is not None and bool(row[0]),
            "Helper private.coffee_user_is_group_member(uuid) exists with SECURITY DEFINER",
        )

        cursor.execute(
            """
            SELECT p.prosecdef
            FROM pg_proc AS p
            JOIN pg_namespace AS n ON n.oid = p.pronamespace
            WHERE n.nspname = 'private'
              AND p.proname = 'coffee_current_user_group_id'
            """
        )
        legacy_row = cursor.fetchone()
        self._record(
            failures,
            legacy_row is None,
            "Legacy helper private.coffee_current_user_group_id() has been removed",
        )

    def _check_policies(self, cursor, failures: list[str]) -> None:
        cursor.execute(
            """
            SELECT tablename, policyname, cmd, roles
            FROM pg_policies
            WHERE schemaname = 'public'
              AND tablename = ANY(%s)
            """,
            [list(RLS_TABLES)],
        )
        rows = cursor.fetchall()
        write_policies: list[str] = []
        anon_policies: list[str] = []
        private_policies: list[str] = []
        select_auth_tables: set[str] = set()

        for tablename, policyname, cmd, roles in rows:
            role_set = set(roles or [])
            if cmd in ("INSERT", "UPDATE", "DELETE", "ALL"):
                write_policies.append(f"{tablename}.{policyname} ({cmd})")
            if "anon" in role_set:
                anon_policies.append(f"{tablename}.{policyname}")
            if tablename in PRIVATE_ONLY_TABLES:
                private_policies.append(f"{tablename}.{policyname}")
            if cmd == "SELECT" and "authenticated" in role_set:
                select_auth_tables.add(tablename)

        self._record(
            failures,
            not write_policies,
            "No INSERT/UPDATE/DELETE/ALL RLS policies exist on coffee_* tables"
            + (f" (found: {', '.join(write_policies)})" if write_policies else ""),
        )
        self._record(
            failures,
            not anon_policies,
            "No RLS policies target 'anon' on coffee_* tables"
            + (f" (found: {', '.join(anon_policies)})" if anon_policies else ""),
        )
        self._record(
            failures,
            not private_policies,
            "No RLS policies exist on private coffee_* tables "
            "(coffee_group, coffee_userprofile, coffee_groupmembership, coffee_groupinvite)"
            + (f" (found: {', '.join(private_policies)})" if private_policies else ""),
        )
        for table in REALTIME_TABLES:
            self._record(
                failures,
                table in select_auth_tables,
                f"public.{table} has a SELECT RLS policy for 'authenticated'",
            )

    def _check_table_privileges(self, cursor, failures: list[str]) -> None:
        for table in RLS_TABLES:
            fq_table = f"public.{table}"
            for priv in ("SELECT", *WRITE_PRIVILEGES):
                cursor.execute("SELECT has_table_privilege('anon', %s, %s)", [fq_table, priv])
                has_priv = bool(cursor.fetchone()[0])
                self._record(
                    failures,
                    not has_priv,
                    f"Role 'anon' does not have {priv} on {fq_table}",
                )

            for priv in WRITE_PRIVILEGES:
                cursor.execute(
                    "SELECT has_table_privilege('authenticated', %s, %s)",
                    [fq_table, priv],
                )
                has_priv = bool(cursor.fetchone()[0])
                self._record(
                    failures,
                    not has_priv,
                    f"Role 'authenticated' does not have {priv} on {fq_table}",
                )

        for table in PRIVATE_ONLY_TABLES:
            fq_table = f"public.{table}"
            cursor.execute("SELECT has_table_privilege('authenticated', %s, 'SELECT')", [fq_table])
            has_priv = bool(cursor.fetchone()[0])
            self._record(
                failures,
                not has_priv,
                f"Role 'authenticated' does not have SELECT on {fq_table}",
            )

        for table in REALTIME_TABLES:
            fq_table = f"public.{table}"
            cursor.execute("SELECT has_table_privilege('authenticated', %s, 'SELECT')", [fq_table])
            has_priv = bool(cursor.fetchone()[0])
            self._record(
                failures,
                has_priv,
                f"Role 'authenticated' has SELECT on {fq_table}",
            )

    def _check_group_id_columns(self, cursor, failures: list[str]) -> None:
        cursor.execute(
            """
            SELECT table_name
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND column_name = 'group_id'
              AND table_name = ANY(%s)
            """,
            [list(REALTIME_TABLES)],
        )
        present = {row[0] for row in cursor.fetchall()}
        for table in REALTIME_TABLES:
            self._record(
                failures,
                table in present,
                f"public.{table} has group_id column for Realtime filtering",
            )

    def _expect_db_error(self, label: str, sql: str, failures: list[str], params=None) -> None:
        raised = False
        try:
            with transaction.atomic():
                with connection.cursor() as cursor:
                    if params is None:
                        cursor.execute(sql)
                    else:
                        cursor.execute(sql, params)
        except DatabaseError:
            raised = True
        self._record(failures, raised, label)

    def _simulate_rls(self, failures: list[str]) -> None:
        suffix = uuid.uuid4().hex[:8]
        with transaction.atomic():
            try:
                group_a = Group.objects.create(
                    name=f"RLS Verify A {suffix}",
                    slug=f"rls-verify-a-{suffix}",
                    is_active=True,
                )
                group_b = Group.objects.create(
                    name=f"RLS Verify B {suffix}",
                    slug=f"rls-verify-b-{suffix}",
                    is_active=True,
                )
                group_c = Group.objects.create(
                    name=f"RLS Verify C {suffix}",
                    slug=f"rls-verify-c-{suffix}",
                    is_active=True,
                )
                group_archived = Group.objects.create(
                    name=f"RLS Verify Archived {suffix}",
                    slug=f"rls-verify-archived-{suffix}",
                    is_active=False,
                )
                user_a = UserProfile.objects.create(
                    firebase_uid=f"rls-verify-user-a-{suffix}",
                    email=f"rls-a-{suffix}@example.com",
                    display_name="RLS User A",
                    active_group=group_a,
                )
                user_b = UserProfile.objects.create(
                    firebase_uid=f"rls-verify-user-b-{suffix}",
                    email=f"rls-b-{suffix}@example.com",
                    display_name="RLS User B",
                    active_group=group_c,
                )
                GroupMembership.objects.create(
                    group=group_a,
                    user=user_a,
                    group_role=GroupRole.MEMBER,
                )
                membership_a_b = GroupMembership.objects.create(
                    group=group_b,
                    user=user_a,
                    group_role=GroupRole.MEMBER,
                )
                GroupMembership.objects.create(
                    group=group_archived,
                    user=user_a,
                    group_role=GroupRole.MEMBER,
                )
                GroupMembership.objects.create(
                    group=group_c,
                    user=user_b,
                    group_role=GroupRole.MEMBER,
                )

                coffee_a = CoffeeOfTheWeek.objects.create(
                    group=group_a,
                    origin="Huila",
                    roaster="Roaster A",
                    varietal_or_process="Pink Bourbon",
                    roast_date=date(2026, 12, 1),
                    created_by=user_a,
                )
                coffee_b = CoffeeOfTheWeek.objects.create(
                    group=group_b,
                    origin="Tarrazu",
                    roaster="Roaster B",
                    varietal_or_process="Caturra",
                    roast_date=date(2026, 12, 1),
                    created_by=user_a,
                )
                coffee_c = CoffeeOfTheWeek.objects.create(
                    group=group_c,
                    origin="Yirgacheffe",
                    roaster="Roaster C",
                    varietal_or_process="Heirloom",
                    roast_date=date(2026, 12, 1),
                    created_by=user_b,
                )
                coffee_arch = CoffeeOfTheWeek.objects.create(
                    group=group_archived,
                    origin="Antigua",
                    roaster="Roaster Archived",
                    varietal_or_process="Bourbon",
                    roast_date=date(2026, 12, 1),
                    created_by=user_a,
                )

                brew_a = BrewRound.objects.create(
                    coffee=coffee_a,
                    brew_date=date(2026, 12, 2),
                    method_name="V60",
                    grind_size=GrindSize.MEDIUM_FINE,
                    dose_grams=Decimal("15.00"),
                    yield_grams=Decimal("240.00"),
                    logged_by=user_a,
                )
                brew_b = BrewRound.objects.create(
                    coffee=coffee_b,
                    brew_date=date(2026, 12, 2),
                    method_name="Kalita",
                    grind_size=GrindSize.MEDIUM,
                    dose_grams=Decimal("15.00"),
                    yield_grams=Decimal("250.00"),
                    logged_by=user_a,
                )
                brew_c = BrewRound.objects.create(
                    coffee=coffee_c,
                    brew_date=date(2026, 12, 2),
                    method_name="AeroPress",
                    grind_size=GrindSize.FINE,
                    dose_grams=Decimal("15.00"),
                    yield_grams=Decimal("220.00"),
                    logged_by=user_b,
                )
                brew_arch = BrewRound.objects.create(
                    coffee=coffee_arch,
                    brew_date=date(2026, 12, 2),
                    method_name="Chemex",
                    grind_size=GrindSize.MEDIUM_COARSE,
                    dose_grams=Decimal("30.00"),
                    yield_grams=Decimal("500.00"),
                    logged_by=user_a,
                )

                tasting_a = CupTasting.objects.create(
                    brew_round=brew_a,
                    taster=user_a,
                    cup_count=1,
                    rating=5,
                )
                tasting_b = CupTasting.objects.create(
                    brew_round=brew_b,
                    taster=user_a,
                    cup_count=1,
                    rating=4,
                )
                tasting_c = CupTasting.objects.create(
                    brew_round=brew_c,
                    taster=user_b,
                    cup_count=1,
                    rating=4,
                )
                tasting_arch = CupTasting.objects.create(
                    brew_round=brew_arch,
                    taster=user_a,
                    cup_count=1,
                    rating=5,
                )

                claims = json.dumps({"sub": user_a.firebase_uid, "role": "authenticated"})
                realtime_rows = (
                    (
                        "coffee_coffeeoftheweek",
                        coffee_a.id,
                        coffee_b.id,
                        coffee_c.id,
                        coffee_arch.id,
                    ),
                    ("coffee_brewround", brew_a.id, brew_b.id, brew_c.id, brew_arch.id),
                    (
                        "coffee_cuptasting",
                        tasting_a.id,
                        tasting_b.id,
                        tasting_c.id,
                        tasting_arch.id,
                    ),
                )

                # Pass 1: Multi-group member sees active member groups only; private/write denied
                with transaction.atomic():
                    with connection.cursor() as cursor:
                        cursor.execute("SET LOCAL ROLE authenticated")
                        cursor.execute(
                            "SELECT set_config('request.jwt.claims', %s, true)",
                            [claims],
                        )

                        for table, row_a_id, row_b_id, row_c_id, row_arch_id in realtime_rows:
                            cursor.execute(f"SELECT id FROM public.{table}")
                            visible_ids = {row[0] for row in cursor.fetchall()}
                            self._record(
                                failures,
                                (
                                    row_a_id in visible_ids
                                    and row_b_id in visible_ids
                                    and row_c_id not in visible_ids
                                    and row_arch_id not in visible_ids
                                ),
                                f"RLS simulation: authenticated sees active member groups only "
                                f"on {table}",
                            )

                        for private_table in PRIVATE_ONLY_TABLES:
                            self._expect_db_error(
                                f"RLS simulation: authenticated denied SELECT on {private_table}",
                                f"SELECT id FROM public.{private_table}",
                                failures,
                            )

                        self._expect_db_error(
                            "RLS simulation: authenticated denied INSERT on coffee_coffeeoftheweek",
                            "INSERT INTO public.coffee_coffeeoftheweek "
                            "(id, group_id, origin, roaster, varietal_or_process, roast_date, "
                            "is_active, created_by_id, created_at, updated_at) "
                            "VALUES (%s, %s, 'Test', 'Test', 'Test', '2026-12-01', true, %s, "
                            "NOW(), NOW())",
                            failures,
                            [uuid.uuid4(), group_a.id, user_a.id],
                        )
                        self._expect_db_error(
                            "RLS simulation: authenticated denied UPDATE on coffee_coffeeoftheweek",
                            "UPDATE public.coffee_coffeeoftheweek SET origin = 'Hacked' "
                            "WHERE id = %s",
                            failures,
                            [coffee_a.id],
                        )
                        self._expect_db_error(
                            "RLS simulation: authenticated denied DELETE on coffee_coffeeoftheweek",
                            "DELETE FROM public.coffee_coffeeoftheweek WHERE id = %s",
                            failures,
                            [coffee_a.id],
                        )
                        cursor.execute("RESET ROLE")

                # Pass 2: Removing group_b membership immediately hides group_b rows
                membership_a_b.delete()
                with transaction.atomic():
                    with connection.cursor() as cursor:
                        cursor.execute("SET LOCAL ROLE authenticated")
                        cursor.execute(
                            "SELECT set_config('request.jwt.claims', %s, true)",
                            [claims],
                        )
                        for table, row_a_id, row_b_id, _, _ in realtime_rows:
                            cursor.execute(f"SELECT id FROM public.{table}")
                            visible_ids = {row[0] for row in cursor.fetchall()}
                            self._record(
                                failures,
                                row_a_id in visible_ids and row_b_id not in visible_ids,
                                f"RLS simulation: removed member loses SELECT on group_b "
                                f"in {table}",
                            )
                        cursor.execute("RESET ROLE")

                # Pass 3: anon denied SELECT on Realtime & private tables and denied INSERT
                with transaction.atomic():
                    with connection.cursor() as cursor:
                        cursor.execute("SET LOCAL ROLE anon")
                        for table in (
                            "coffee_coffeeoftheweek",
                            "coffee_groupmembership",
                            "coffee_groupinvite",
                        ):
                            self._expect_db_error(
                                f"RLS simulation: anon denied SELECT on {table}",
                                f"SELECT id FROM public.{table}",
                                failures,
                            )
                        self._expect_db_error(
                            "RLS simulation: anon denied INSERT on coffee_coffeeoftheweek",
                            "INSERT INTO public.coffee_coffeeoftheweek "
                            "(id, group_id, origin, roaster, varietal_or_process, roast_date, "
                            "is_active, created_by_id, created_at, updated_at) "
                            "VALUES (%s, %s, 'Test', 'Test', 'Test', '2026-12-01', true, %s, "
                            "NOW(), NOW())",
                            failures,
                            [uuid.uuid4(), group_a.id, user_a.id],
                        )
                        cursor.execute("RESET ROLE")
            finally:
                transaction.set_rollback(True)
