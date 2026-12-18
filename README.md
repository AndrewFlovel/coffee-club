# Specialty Coffee Group Tracker

Backend REST API for tracking a group's specialty coffee beans, brewing rounds ("Method of the Day"), and cup tastings. Built with **Python 3.12+**, **Django 5.1+**, **Django Ninja**, and **`uv`**, and architected for **Supabase** (PostgreSQL, Storage, Realtime), **Firebase Authentication**, **Docker**, and **GCP Cloud Run**.

- **Technical Specification:** [specialty_coffee_group_tracker_technical_specification.md](./specialty_coffee_group_tracker_technical_specification.md)
- **Implementation Plan:** [PLAN.md](./PLAN.md)

---

## Tech Stack

- **Language & Tooling:** Python 3.12 (`.python-version`), `uv`
- **Web & API:** Django 5.1+ (`5.2`), Django Ninja (`/api/v1/` with OpenAPI 3.1 docs), `django-cors-headers`
- **Configuration & Serving:** `django-environ`, WhiteNoise, Gunicorn
- **Database & Cloud Integrations:** `psycopg[binary]` (PostgreSQL / Supabase), `supabase-py`, Firebase Admin SDK (`firebase-admin`)
- **Testing & Linting:** `pytest`, `pytest-django`, `ruff`

---

## Project Structure

```text
coffee-club/
├── .env.example
├── .gitignore
├── .python-version
├── PLAN.md
├── pyproject.toml
├── README.md
├── specialty_coffee_group_tracker_technical_specification.md
├── uv.lock
└── src/
    ├── manage.py
    ├── config/
    │   ├── __init__.py
    │   ├── asgi.py
    │   ├── settings.py
    │   ├── settings_test.py
    │   ├── urls.py
    │   └── wsgi.py
    └── coffee/
        ├── __init__.py
        ├── api.py
        ├── apps.py
        ├── health.py
        └── tests/
            ├── __init__.py
            └── test_health.py
```

---

## Prerequisites & Local Setup

### 1. Install `uv`

**Windows (PowerShell):**

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

**macOS / Linux:**

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 2. Install Dependencies

`uv sync` automatically provisions Python 3.12 (pinned in `.python-version`) and installs all runtime and development dependencies into `.venv/`:

```bash
uv sync
```

### 3. Environment Configuration (Optional for Phase 1)

Copy [`.env.example`](./.env.example) to `.env` if you want to customize Django settings or connect to external services:

```bash
cp .env.example .env
```

When `DATABASE_URL` is unset or empty, [`src/config/settings.py`](./src/config/settings.py) falls back to a local SQLite database at `db.sqlite3`. When PostgreSQL is configured via `DATABASE_URL`:

- **Port `6543` (Supavisor Transaction Pooler):** configures `CONN_MAX_AGE = 0` and `DISABLE_SERVER_SIDE_CURSORS = True`.
- **Port `5432` (Direct / Session Pooler):** configures `CONN_MAX_AGE = 60`.

| Variable | Description |
| :--- | :--- |
| `DJANGO_SECRET_KEY` | Django cryptographic secret key |
| `DJANGO_DEBUG` | Enable debug mode (`True` / `False`) |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated allowed hostnames |
| `CORS_ALLOWED_ORIGINS` | Comma-separated allowed frontend origins |
| `DATABASE_URL` | PostgreSQL connection URI (falls back to SQLite if omitted) |
| `SUPABASE_URL` | Supabase project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase service role key for server-side Storage operations |
| `FIREBASE_PROJECT_ID` | Firebase project ID for ID token verification |
| `GOOGLE_APPLICATION_CREDENTIALS` | Path to Firebase/GCP service account JSON (for non-GCP environments) |

---

## Running the Development Server

```bash
uv run python src/manage.py runserver 0.0.0.0:8080
```

### Currently Available Endpoints (Phase 1)

| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Unauthenticated | Liveness probe returning `200 {"status": "ok"}` without DB or external calls |
| `GET` | `/health/ready` | Unauthenticated | Readiness probe executing `SELECT 1` (`200 {"status": "ok", "database": "ok"}` or `503 {"status": "error", "database": "unavailable"}`) |
| `GET` | `/api/v1/docs` | Unauthenticated | Interactive OpenAPI (Swagger UI) documentation |
| `GET` | `/api/v1/openapi.json` | Unauthenticated | OpenAPI 3.1 JSON schema |
| `*` | `/admin/` | Django session | Django Admin interface |

---

## Testing, Checks & Linting

Pytest is configured in [`pyproject.toml`](./pyproject.toml) to use [`src/config/settings_test.py`](./src/config/settings_test.py), isolating tests from any `.env` database by using an in-memory SQLite database (or `TEST_DATABASE_URL` if set):

```bash
# Django system checks
uv run python src/manage.py check

# Run test suite (use `uv run python -m pytest` if script trampolines are restricted)
uv run pytest

# Lint and format checks
uv run ruff check .
uv run ruff format --check .
```

### Task Runner (`Taskfile.yml`)

Common Django, testing, and production commands are defined in [`Taskfile.yml`](./Taskfile.yml) (compatible with [Task](https://taskfile.dev/) v3):

```bash
# Testing & QA (uses isolated config.settings_test)
task test
task test:check
task test:migrations
task lint
task qa

# Local development & general Django commands
task dev
task manage -- showmigrations

# Production release & serving
task prod:check
task prod:migrate
task prod:collectstatic
task prod:release
task prod:serve

# Supabase Realtime, RLS & Firebase claims (Phase 8)
task supabase:apply-rls
task supabase:verify-rls
task supabase:verify-rls -- --simulate-rls
task supabase:sync-claims -- --all
```

---

## Supabase Realtime, Third-Party Firebase Auth, RLS & Storage Setup

> **Prerequisite:** Apply Django migrations to your Supabase PostgreSQL database **before** running the SQL script below so all `coffee_*` tables and `group_id` columns exist:
>
> ```bash
> uv run python src/manage.py migrate
> ```

### 1. Apply Realtime Publication & RLS (`sql/supabase_realtime_rls.sql`)

[`sql/supabase_realtime_rls.sql`](./sql/supabase_realtime_rls.sql) is idempotent and configures:

- A `private` schema with a `SECURITY DEFINER` helper `private.coffee_current_user_group_id()` that maps `auth.jwt() ->> 'sub'` (Firebase UID — never `auth.uid()`, which expects a UUID) to `public.coffee_userprofile.default_group_id`.
- Row-Level Security (without `FORCE ROW LEVEL SECURITY`) on `coffee_group`, `coffee_userprofile`, `coffee_coffeeoftheweek`, `coffee_brewround`, and `coffee_cuptasting`, so Django's database role/owner continues bypassing RLS for ORM operations.
- Defense-in-depth privilege revocations blocking all direct PostgREST writes (`INSERT`, `UPDATE`, `DELETE`) for `anon` and `authenticated`, and blocking all `SELECT` access on `coffee_group` and `coffee_userprofile`.
- Group-scoped `SELECT`-only RLS policies for `authenticated` users on `coffee_coffeeoftheweek`, `coffee_brewround`, and `coffee_cuptasting`.
- `REPLICA IDENTITY FULL` and membership in the `supabase_realtime` publication for those three tables.

Apply it using **either** method:

**Option A — Django management command (via `DATABASE_URL`):**

```bash
# Preview SQL without executing
uv run python src/manage.py apply_supabase_rls --dry-run

# Apply idempotently
task supabase:apply-rls
# or: uv run python src/manage.py apply_supabase_rls
```

**Option B — Supabase Dashboard:**

Open **SQL Editor** in your Supabase project, paste the contents of [`sql/supabase_realtime_rls.sql`](./sql/supabase_realtime_rls.sql), and run it.

> **Security note (PostgREST exposed schemas):** All writes must go through Django. Consider restricting exposed schemas in **Settings → Data API** or revoking `anon`/`authenticated` privileges on Django system tables (`auth_*`, `django_*`) in production so only intended tables are reachable through PostgREST.

### 2. Configure Firebase Third-Party Auth in Supabase

1. In the **Supabase Dashboard**, navigate to **Authentication → Sign In / Providers → Third-Party Auth**.
2. Add **Firebase Auth** and enter your `FIREBASE_PROJECT_ID`.
3. Ensure Firebase ID tokens include the custom claim `{"role": "authenticated"}`. By default Firebase tokens omit `role`, which causes Supabase to treat them as `anon` and deny RLS-protected reads.

**Option A — Automatic via Firebase Identity Platform Blocking Functions (recommended for new users):**

```ts
import { beforeUserCreated, beforeUserSignedIn } from "firebase-functions/v2/identity";

export const beforecreated = beforeUserCreated(() => ({
  customClaims: { role: "authenticated" },
}));

export const beforesignedin = beforeUserSignedIn((event) => {
  const existing = event.data?.customClaims ?? {};
  if (existing.role === "authenticated") return {};
  return { customClaims: { ...existing, role: "authenticated" } };
});
```

**Option B — Existing users / Firebase Spark plan (Django CLI):**

```bash
# Preview updates for all UserProfile records
task supabase:sync-claims -- --all --dry-run

# Apply custom claim role="authenticated" (preserves existing custom claims)
task supabase:sync-claims -- --all

# Or target specific Firebase UID(s)
task supabase:sync-claims -- --uid <firebase_uid>
```

After updating claims, affected clients must force-refresh their Firebase ID token (`await user.getIdToken(true)`) before connecting to Supabase Realtime.

### 3. Provision Supabase Storage Buckets (`coffee-bags` and `brew-logs`)

Uploads always flow through Django's `POST /api/v1/uploads/signed-url` using `SUPABASE_SERVICE_ROLE_KEY`. Direct client `INSERT`/`UPDATE`/`DELETE` on `storage.objects` should remain denied.

**Dashboard settings (for both `coffee-bags` and `brew-logs`):**

- **Allowed MIME types:** `image/jpeg`, `image/png`, `image/webp`
- **File size limit:** `5 MB` (recommended)
- **Public vs. Private buckets:**
  - **Public buckets (`public = true`):** Simpler client image rendering via public object URLs; best if bag/brew photos are non-sensitive within the club.
  - **Private buckets (`public = false`):** Require authenticated reads via Supabase signed download URLs or a `SELECT` policy on `storage.objects`.

**Idempotent SQL provisioning:**

```sql
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES
    ('coffee-bags', 'coffee-bags', false, 5242880, ARRAY['image/jpeg', 'image/png', 'image/webp']),
    ('brew-logs',   'brew-logs',   false, 5242880, ARRAY['image/jpeg', 'image/png', 'image/webp'])
ON CONFLICT (id) DO UPDATE SET
    file_size_limit = EXCLUDED.file_size_limit,
    allowed_mime_types = EXCLUDED.allowed_mime_types;

-- Optional: for private buckets, allow authenticated group members to read objects.
-- No INSERT/UPDATE/DELETE policies are added; Django signs uploads via service_role.
DROP POLICY IF EXISTS "authenticated_read_coffee_images" ON storage.objects;
CREATE POLICY "authenticated_read_coffee_images"
    ON storage.objects
    FOR SELECT
    TO authenticated
    USING (
        bucket_id IN ('coffee-bags', 'brew-logs')
        AND (SELECT private.coffee_current_user_group_id()) IS NOT NULL
    );
```

### 4. Client Realtime Subscription Example (`group_id` Filtering)

```ts
import { createClient } from "@supabase/supabase-js";
import { getAuth } from "firebase/auth";

const supabase = createClient(SUPABASE_URL, SUPABASE_ANON_KEY, {
  auth: { persistSession: false },
  accessToken: async () => {
    const user = getAuth().currentUser;
    return user ? await user.getIdToken(false) : null;
  },
});

const realtimeTables = [
  "coffee_coffeeoftheweek",
  "coffee_brewround",
  "coffee_cuptasting",
] as const;

let channel = supabase.channel(`group:${groupId}`);

for (const table of realtimeTables) {
  // INSERT and UPDATE events fully evaluate RLS and support group_id filtering.
  channel = channel
    .on(
      "postgres_changes",
      { event: "INSERT", schema: "public", table, filter: `group_id=eq.${groupId}` },
      (payload) => handleInsert(table, payload.new),
    )
    .on(
      "postgres_changes",
      { event: "UPDATE", schema: "public", table, filter: `group_id=eq.${groupId}` },
      (payload) => handleUpdate(table, payload.new),
    )
    // With RLS enabled, Postgres DELETE events only expose the PK (`payload.old.id`),
    // so non-PK filters like `group_id=eq.*` are not applied server-side on hard deletes.
    // Subscribe without the group_id filter and reconcile by `payload.old.id` in local state.
    .on(
      "postgres_changes",
      { event: "DELETE", schema: "public", table },
      (payload) => handleDelete(table, payload.old.id),
    );
}

channel.subscribe();
```

### 5. Verification Checklist

Run the automated catalog checks (and optional rolled-back RLS role simulation) against your Supabase PostgreSQL database:

```bash
task supabase:verify-rls
task supabase:verify-rls -- --simulate-rls
```

Verify direct PostgREST access is rejected via `curl`:

```bash
# Anon INSERT must be rejected (401/403)
curl -i -X POST "${SUPABASE_URL}/rest/v1/coffee_coffeeoftheweek" \
  -H "apikey: ${SUPABASE_ANON_KEY}" \
  -H "Authorization: Bearer ${SUPABASE_ANON_KEY}" \
  -H "Content-Type: application/json" \
  -d '{"origin":"Blocked","roaster":"Test","varietal_or_process":"Test","roast_date":"2026-12-01"}'

# Authenticated Firebase JWT INSERT/UPDATE/DELETE must be rejected (403)
curl -i -X POST "${SUPABASE_URL}/rest/v1/coffee_coffeeoftheweek" \
  -H "apikey: ${SUPABASE_ANON_KEY}" \
  -H "Authorization: Bearer ${FIREBASE_ID_TOKEN}" \
  -H "Content-Type: application/json" \
  -d '{"origin":"Blocked","roaster":"Test","varietal_or_process":"Test","roast_date":"2026-12-01"}'

# Authenticated Firebase JWT SELECT on private tables must be rejected (403)
curl -i "${SUPABASE_URL}/rest/v1/coffee_group" \
  -H "apikey: ${SUPABASE_ANON_KEY}" \
  -H "Authorization: Bearer ${FIREBASE_ID_TOKEN}"

curl -i "${SUPABASE_URL}/rest/v1/coffee_userprofile" \
  -H "apikey: ${SUPABASE_ANON_KEY}" \
  -H "Authorization: Bearer ${FIREBASE_ID_TOKEN}"
```

---

## Implementation Roadmap

Development follows vertical slices tracked in [PLAN.md](./PLAN.md):

- **Phase 1 (Complete):** Foundation, `uv` tooling, Django + Django Ninja setup, `/health` & `/health/ready` probes
- **Phase 2 (Complete):** Identity, default `Group`, Firebase Bearer auth & `UserProfile` (`/api/v1/me`)
- **Phase 3 (Complete):** Direct media upload signing for Supabase Storage (`/api/v1/uploads/signed-url`)
- **Phase 4 (Complete):** Coffee of the Week CRUD (`/api/v1/coffees`)
- **Phase 5 (Complete):** Backend i18n (`es`/`en`), Brewing Rounds ("Método del Día") & ratio calculation (`/api/v1/brews`)
- **Phase 6 (Complete):** Cup Tastings upsert & live aggregates (`/api/v1/brews/{brew_id}/tastings/me`)
- **Phase 7 (Complete):** Group consumption analytics (`/api/v1/summary`)
- **Phase 8 (Prepared — ready to apply & verify on Supabase):** Supabase Realtime publication, Firebase Third-Party Auth, RLS policies & Storage setup
- **Phase 9:** Dockerfile, `docker-compose.yml`, GCP Cloud Run deployment & final QA
- **Phase 10:** Web Frontend SPA (`es` primary / `en` switcher)
