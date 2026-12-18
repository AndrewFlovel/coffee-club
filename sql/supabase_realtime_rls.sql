-- ============================================================================
-- Specialty Coffee Group Tracker — Supabase Realtime & Row-Level Security (RLS)
-- ============================================================================
-- Idempotent PostgreSQL script to execute against Supabase PostgreSQL AFTER
-- running Django migrations (`python src/manage.py migrate`).
--
-- What this script configures:
--   1. Private schema + SECURITY DEFINER helper resolving the authenticated
--      Firebase user's `default_group_id` via `auth.jwt() ->> 'sub'`.
--   2. Row-Level Security (without FORCE) on all five `coffee_*` tables so
--      Django's DB role/table owner continues bypassing RLS for ORM operations.
--   3. Defense-in-depth privilege revocation blocking all direct PostgREST
--      writes (`INSERT`, `UPDATE`, `DELETE`) for `anon` and `authenticated`,
--      and blocking all `SELECT` on `coffee_group` and `coffee_userprofile`.
--   4. Group-scoped `SELECT` RLS policies for `authenticated` users on the
--      three Realtime tables only.
--   5. `REPLICA IDENTITY FULL` and `supabase_realtime` publication membership
--      for `coffee_coffeeoftheweek`, `coffee_brewround`, and `coffee_cuptasting`.
--
-- IMPORTANT:
--   - Do NOT enable `FORCE ROW LEVEL SECURITY` on Django-managed tables.
--   - Do NOT use `auth.uid()` (it casts `sub` to uuid and fails on Firebase UIDs).
--   - Firebase users must carry the custom claim `{"role": "authenticated"}`.
-- ============================================================================

BEGIN;

-- 1. Private helper schema & SECURITY DEFINER lookup function
-- Keeping this function in `private` avoids nested RLS deadlocks when policies
-- resolve the caller's group from `public.coffee_userprofile` without exposing
-- `coffee_userprofile` or an RPC endpoint through PostgREST.
CREATE SCHEMA IF NOT EXISTS private;

REVOKE ALL ON SCHEMA private FROM PUBLIC;
REVOKE ALL ON SCHEMA private FROM anon;
GRANT USAGE ON SCHEMA private TO authenticated;

CREATE OR REPLACE FUNCTION private.coffee_current_user_group_id()
RETURNS uuid
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = ''
AS $$
    SELECT profile.default_group_id
    FROM public.coffee_userprofile AS profile
    WHERE profile.firebase_uid = nullif(auth.jwt() ->> 'sub', '')
    LIMIT 1;
$$;

REVOKE ALL ON FUNCTION private.coffee_current_user_group_id() FROM PUBLIC;
REVOKE ALL ON FUNCTION private.coffee_current_user_group_id() FROM anon;
GRANT EXECUTE ON FUNCTION private.coffee_current_user_group_id() TO authenticated;

-- 2. Enable Row-Level Security (without FORCE so Django's owner role bypasses RLS)
ALTER TABLE public.coffee_group ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.coffee_userprofile ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.coffee_coffeeoftheweek ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.coffee_brewround ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.coffee_cuptasting ENABLE ROW LEVEL SECURITY;

-- 3. Lock down SQL table privileges for `anon` and `authenticated`
-- All mutations flow exclusively through Django's backend database connection.
REVOKE ALL ON TABLE
    public.coffee_group,
    public.coffee_userprofile,
    public.coffee_coffeeoftheweek,
    public.coffee_brewround,
    public.coffee_cuptasting
FROM anon;

REVOKE INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER ON TABLE
    public.coffee_group,
    public.coffee_userprofile,
    public.coffee_coffeeoftheweek,
    public.coffee_brewround,
    public.coffee_cuptasting
FROM authenticated;

REVOKE SELECT ON TABLE
    public.coffee_group,
    public.coffee_userprofile
FROM authenticated;

GRANT SELECT ON TABLE
    public.coffee_coffeeoftheweek,
    public.coffee_brewround,
    public.coffee_cuptasting
TO authenticated;

-- 4. Idempotent SELECT-only RLS policies for Realtime tables
-- No INSERT/UPDATE/DELETE policies are created on any table.
-- No policies are created on `coffee_group` or `coffee_userprofile`.
DROP POLICY IF EXISTS "authenticated_group_select_coffee_coffeeoftheweek"
    ON public.coffee_coffeeoftheweek;
CREATE POLICY "authenticated_group_select_coffee_coffeeoftheweek"
    ON public.coffee_coffeeoftheweek
    FOR SELECT
    TO authenticated
    USING (group_id = (SELECT private.coffee_current_user_group_id()));

DROP POLICY IF EXISTS "authenticated_group_select_coffee_brewround"
    ON public.coffee_brewround;
CREATE POLICY "authenticated_group_select_coffee_brewround"
    ON public.coffee_brewround
    FOR SELECT
    TO authenticated
    USING (group_id = (SELECT private.coffee_current_user_group_id()));

DROP POLICY IF EXISTS "authenticated_group_select_coffee_cuptasting"
    ON public.coffee_cuptasting;
CREATE POLICY "authenticated_group_select_coffee_cuptasting"
    ON public.coffee_cuptasting
    FOR SELECT
    TO authenticated
    USING (group_id = (SELECT private.coffee_current_user_group_id()));

-- 5. Enable REPLICA IDENTITY FULL and add Realtime tables to `supabase_realtime`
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
