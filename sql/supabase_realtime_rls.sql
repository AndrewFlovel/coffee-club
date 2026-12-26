-- ============================================================================
-- Specialty Coffee Group Tracker — Supabase Realtime & Row-Level Security (RLS)
-- ============================================================================
-- Idempotent PostgreSQL script to execute against Supabase PostgreSQL AFTER
-- running Django migrations (`python src/manage.py migrate`).
--
-- What this script configures (v2.0 multi-group RLS):
--   1. Drops legacy v1 SELECT policies before replacing the helper function so
--      upgrading a live v1 database never hits a PostgreSQL dependency error.
--   2. Private schema + SECURITY DEFINER helper
--      `private.coffee_user_is_group_member(target_group_id uuid)` verifying
--      membership in an active group via `auth.jwt() ->> 'sub'`.
--   3. Row-Level Security (without FORCE) on all seven `coffee_*` tables so
--      Django's DB role/table owner continues bypassing RLS for ORM operations.
--   4. Defense-in-depth privilege revocation blocking all direct PostgREST
--      writes (`INSERT`, `UPDATE`, `DELETE`) for `anon` and `authenticated`,
--      and blocking all `SELECT` on private tables (`coffee_group`,
--      `coffee_userprofile`, `coffee_groupmembership`, `coffee_groupinvite`).
--   5. Multi-group `SELECT` RLS policies for `authenticated` users on the
--      three Realtime tables only.
--   6. `REPLICA IDENTITY FULL` and `supabase_realtime` publication membership
--      for `coffee_coffeeoftheweek`, `coffee_brewround`, and `coffee_cuptasting`.
--
-- IMPORTANT:
--   - Do NOT enable `FORCE ROW LEVEL SECURITY` on Django-managed tables.
--   - Do NOT use `auth.uid()` (it casts `sub` to uuid and fails on Firebase UIDs).
--   - Firebase users must carry the custom claim `{"role": "authenticated"}`.
-- ============================================================================

BEGIN;

-- 1. Drop existing policies before dropping legacy helper function
DROP POLICY IF EXISTS "authenticated_group_select_coffee_coffeeoftheweek"
    ON public.coffee_coffeeoftheweek;
DROP POLICY IF EXISTS "authenticated_group_select_coffee_brewround"
    ON public.coffee_brewround;
DROP POLICY IF EXISTS "authenticated_group_select_coffee_cuptasting"
    ON public.coffee_cuptasting;

-- 2. Private helper schema & SECURITY DEFINER multi-group membership predicate
-- Keeping this function in `private` avoids nested RLS deadlocks when policies
-- resolve membership via `coffee_groupmembership`, `coffee_userprofile`, and
-- `coffee_group` without exposing those tables or an RPC through PostgREST.
CREATE SCHEMA IF NOT EXISTS private;

REVOKE ALL ON SCHEMA private FROM PUBLIC;
REVOKE ALL ON SCHEMA private FROM anon;
GRANT USAGE ON SCHEMA private TO authenticated;

DROP FUNCTION IF EXISTS private.coffee_current_user_group_id();

CREATE OR REPLACE FUNCTION private.coffee_user_is_group_member(target_group_id uuid)
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
    SELECT EXISTS (
        SELECT 1
        FROM public.coffee_groupmembership AS membership
        INNER JOIN public.coffee_userprofile AS profile
            ON profile.id = membership.user_id
        INNER JOIN public.coffee_group AS grp
            ON grp.id = membership.group_id
        WHERE membership.group_id = target_group_id
          AND profile.firebase_uid = nullif(auth.jwt() ->> 'sub', '')
          AND grp.is_active = true
    );
$$;

REVOKE ALL ON FUNCTION private.coffee_user_is_group_member(uuid) FROM PUBLIC;
REVOKE ALL ON FUNCTION private.coffee_user_is_group_member(uuid) FROM anon;
GRANT EXECUTE ON FUNCTION private.coffee_user_is_group_member(uuid) TO authenticated;

-- 3. Enable Row-Level Security (without FORCE so Django's owner role bypasses RLS)
ALTER TABLE public.coffee_group ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.coffee_userprofile ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.coffee_groupmembership ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.coffee_groupinvite ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.coffee_coffeeoftheweek ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.coffee_brewround ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.coffee_cuptasting ENABLE ROW LEVEL SECURITY;

-- 4. Lock down SQL table privileges for `anon` and `authenticated`
-- All mutations flow exclusively through Django's backend database connection.
REVOKE ALL ON TABLE
    public.coffee_group,
    public.coffee_userprofile,
    public.coffee_groupmembership,
    public.coffee_groupinvite,
    public.coffee_coffeeoftheweek,
    public.coffee_brewround,
    public.coffee_cuptasting
FROM anon;

REVOKE INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER ON TABLE
    public.coffee_group,
    public.coffee_userprofile,
    public.coffee_groupmembership,
    public.coffee_groupinvite,
    public.coffee_coffeeoftheweek,
    public.coffee_brewround,
    public.coffee_cuptasting
FROM authenticated;

REVOKE SELECT ON TABLE
    public.coffee_group,
    public.coffee_userprofile,
    public.coffee_groupmembership,
    public.coffee_groupinvite
FROM authenticated;

GRANT SELECT ON TABLE
    public.coffee_coffeeoftheweek,
    public.coffee_brewround,
    public.coffee_cuptasting
TO authenticated;

-- 5. Idempotent SELECT-only multi-group RLS policies for Realtime tables
-- No INSERT/UPDATE/DELETE policies are created on any table.
-- No policies are created on `coffee_group`, `coffee_userprofile`,
-- `coffee_groupmembership`, or `coffee_groupinvite`.
CREATE POLICY "authenticated_group_select_coffee_coffeeoftheweek"
    ON public.coffee_coffeeoftheweek
    FOR SELECT
    TO authenticated
    USING ((SELECT private.coffee_user_is_group_member(group_id)));

CREATE POLICY "authenticated_group_select_coffee_brewround"
    ON public.coffee_brewround
    FOR SELECT
    TO authenticated
    USING ((SELECT private.coffee_user_is_group_member(group_id)));

CREATE POLICY "authenticated_group_select_coffee_cuptasting"
    ON public.coffee_cuptasting
    FOR SELECT
    TO authenticated
    USING ((SELECT private.coffee_user_is_group_member(group_id)));

-- 6. Enable REPLICA IDENTITY FULL and add Realtime tables to `supabase_realtime`
ALTER TABLE public.coffee_coffeeoftheweek REPLICA IDENTITY FULL;
ALTER TABLE public.coffee_brewround REPLICA IDENTITY FULL;
ALTER TABLE public.coffee_cuptasting REPLICA IDENTITY FULL;

DO $$
DECLARE
    target_table text;
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_publication
        WHERE pubname = 'supabase_realtime'
    ) THEN
        RAISE EXCEPTION 'Publication "supabase_realtime" does not exist in this database.';
    END IF;

    FOREACH target_table IN ARRAY ARRAY[
        'coffee_coffeeoftheweek',
        'coffee_brewround',
        'coffee_cuptasting'
    ]
    LOOP
        IF NOT EXISTS (
            SELECT 1
            FROM pg_publication_tables
            WHERE pubname = 'supabase_realtime'
              AND schemaname = 'public'
              AND tablename = target_table
        ) THEN
            EXECUTE format(
                'ALTER PUBLICATION supabase_realtime ADD TABLE public.%I',
                target_table
            );
        END IF;
    END LOOP;
END;
$$;

COMMIT;
