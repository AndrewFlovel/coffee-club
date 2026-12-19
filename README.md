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
├── .dockerignore
├── .env.example
├── .gitignore
├── .python-version
├── docker-compose.yml
├── Dockerfile
├── PLAN.md
├── pyproject.toml
├── README.md
├── specialty_coffee_group_tracker_technical_specification.md
├── Taskfile.yml
├── uv.lock
├── sql/
│   └── supabase_realtime_rls.sql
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
        ├── admin.py
        ├── api.py
        ├── apps.py
        ├── auth.py
        ├── health.py
        ├── i18n.py
        ├── models.py
        ├── schemas.py
        ├── management/
        │   └── commands/
        │       ├── apply_supabase_rls.py
        │       ├── sync_firebase_supabase_claims.py
        │       └── verify_supabase_realtime_rls.py
        ├── migrations/
        │   ├── 0001_initial.py
        │   ├── 0002_seed_default_group.py
        │   ├── 0003_coffeeoftheweek.py
        │   ├── 0004_i18n_and_brewround.py
        │   ├── 0005_spanish_default_group_name.py
        │   └── 0006_cuptasting.py
        ├── services/
        │   ├── __init__.py
        │   └── storage.py
        └── tests/
            ├── conftest.py
            ├── test_auth_and_profile.py
            ├── test_brews.py
            ├── test_coffees.py
            ├── test_health.py
            ├── test_models.py
            ├── test_mvp_acceptance.py
            ├── test_production_settings.py
            ├── test_summary.py
            ├── test_supabase_realtime_rls.py
            ├── test_tastings.py
            └── test_uploads.py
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

### 3. Environment Configuration

Copy [`.env.example`](./.env.example) to `.env` if you want to customize Django settings or connect to external services:

```bash
cp .env.example .env
```

When `DATABASE_URL` is unset or empty, [`src/config/settings.py`](./src/config/settings.py) falls back to a local SQLite database at `db.sqlite3`. When PostgreSQL is configured via `DATABASE_URL`:

- **Port `6543` (Supavisor Transaction Pooler):** configures `CONN_MAX_AGE = 0`, `DISABLE_SERVER_SIDE_CURSORS = True`, and `CONN_HEALTH_CHECKS = False`.
- **Port `5432` (Direct / Session Pooler):** configures `CONN_MAX_AGE = 60`, `CONN_HEALTH_CHECKS = True`, and `DISABLE_SERVER_SIDE_CURSORS = False`.

| Variable | Description |
| :--- | :--- |
| `DJANGO_SECRET_KEY` | Django cryptographic secret key (50+ random chars in production) |
| `DJANGO_DEBUG` | Enable debug mode (`True` / `False`, keep `False` in production) |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated allowed hostnames (`localhost,127.0.0.1,.run.app`) |
| `CORS_ALLOWED_ORIGINS` | Comma-separated allowed frontend origins |
| `CSRF_TRUSTED_ORIGINS` | Comma-separated trusted HTTPS origins for Django Admin CSRF checks (`https://*.run.app`) |
| `DJANGO_SECURE_HTTPS` | Enable Cloud Run HTTPS hardening (`SECURE_SSL_REDIRECT`, secure cookies, HSTS). Keep `False` for local HTTP/Docker; set `True` in Cloud Run. Health probes (`/health`, `/health/ready`) are always exempt from redirects. |
| `DJANGO_LOG_LEVEL` | Console log level (`INFO` by default) |
| `DATABASE_URL` | PostgreSQL connection URI (falls back to SQLite if omitted) |
| `SUPABASE_URL` | Supabase project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase service role key for server-side Storage operations |
| `FIREBASE_PROJECT_ID` | Firebase project ID for ID token verification |
| `GOOGLE_APPLICATION_CREDENTIALS` | Path or raw JSON for Firebase/GCP service account credentials (only needed outside GCP; Cloud Run uses ADC) |

---

## Running the Development Server

```bash
uv run python src/manage.py runserver 0.0.0.0:8080
```

### API Endpoints (MVP)

All `/api/v1/*` endpoints except `/api/v1/meta`, `/api/v1/docs`, and `/api/v1/openapi.json` require a Firebase ID token (`Authorization: Bearer <ID_TOKEN>`). Responses and error messages default to Spanish (`es`) and switch to English (`en`) via `Accept-Language` or `UserProfile.preferred_language`.

| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Unauthenticated | Liveness probe returning `200 {"status": "ok"}` without DB or external calls |
| `GET` | `/health/ready` | Unauthenticated | Readiness probe executing `SELECT 1` (`200 {"status": "ok", "database": "ok"}` or `503 {"status": "error", "database": "unavailable"}`) |
| `GET` | `/api/v1/docs` | Unauthenticated | Interactive OpenAPI (Swagger UI) documentation |
| `GET` | `/api/v1/openapi.json` | Unauthenticated | OpenAPI 3.1 JSON schema |
| `GET` | `/api/v1/meta` | Unauthenticated | Active language, supported languages, and localized `GrindSize` labels |
| `GET` | `/api/v1/me` | Firebase Bearer | Get or auto-provision current `UserProfile` |
| `PATCH` | `/api/v1/me` | Firebase Bearer | Update `display_name`, `avatar_url`, and/or `preferred_language` |
| `POST` | `/api/v1/uploads/signed-url` | Firebase Bearer | Generate signed Supabase Storage upload URL (`coffee-bags`, `brew-logs`) |
| `GET` | `/api/v1/coffees` | Firebase Bearer | List group coffees (optional `?is_active=true\|false`) |
| `POST` | `/api/v1/coffees` | Firebase Bearer | Create a new coffee entry (`201`) |
| `GET` | `/api/v1/coffees/{coffee_id}` | Firebase Bearer | Retrieve coffee details, facets, and participated brews (`?search=`, `?method_name=`, `?grind_size=`, `?from_date=`, `?to_date=`) |
| `PATCH` | `/api/v1/coffees/{coffee_id}` | Firebase Bearer | Update coffee (owner only; `403` otherwise) |
| `DELETE` | `/api/v1/coffees/{coffee_id}` | Firebase Bearer | Delete coffee (owner only; `409 Conflict` if brew rounds exist) |
| `GET` | `/api/v1/brews` | Firebase Bearer | List brewing rounds (optional `?coffee_id=`, `?brew_date=`) |
| `POST` | `/api/v1/brews` | Firebase Bearer | Log a brewing round with auto-calculated `dose_yield_ratio` (`201`) |
| `GET` | `/api/v1/brews/{brew_id}` | Firebase Bearer | Retrieve brewing round details with all tastings |
| `PATCH` | `/api/v1/brews/{brew_id}` | Firebase Bearer | Update brewing round (owner only; recalculates ratio) |
| `DELETE` | `/api/v1/brews/{brew_id}` | Firebase Bearer | Delete brewing round (owner only; `204`) |
| `PUT` | `/api/v1/brews/{brew_id}/tastings/me` | Firebase Bearer | Upsert current user's combined cup tasting for a brew round |
| `DELETE` | `/api/v1/brews/{brew_id}/tastings/me` | Firebase Bearer | Delete current user's cup tasting (`204`) |
| `GET` | `/api/v1/summary` | Firebase Bearer | Group consumption summary (optional `?from_date=`, `?to_date=`) |
| `*` | `/admin/` | Django session | Django Admin interface |
| `POST` | `/i18n/setlang/` | Django session | Switch Django Admin session language (`es` / `en`) |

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

# Docker & local Compose (Phase 9)
task docker:build
task docker:up
task docker:up:local-db
task docker:migrate
task docker:logs
task docker:down
```

---

## Docker & Local Compose

The production image is defined in [`Dockerfile`](./Dockerfile) (2-stage `python:3.12-slim` + `uv sync --frozen --no-dev`, `libpq5`, build-time `collectstatic` with WhiteNoise, non-root `appuser`, `HEALTHCHECK` against `/health`, and Gunicorn bound to `${PORT:-8080}`).

### Default Local Compose (Uses `.env` `DATABASE_URL` or SQLite)

```bash
# Build and start Django runserver on http://localhost:8080
docker compose up --build

# Run migrations inside the container
docker compose exec api python manage.py migrate --noinput
```

Local `./src`, `./sql` (read-only), and `./secrets` (read-only, matching `GOOGLE_APPLICATION_CREDENTIALS=/secrets/firebase-service-account.json`) are mounted automatically.

### Offline Local PostgreSQL (`local-db` Profile)

```bash
# Start PostgreSQL 16-alpine and the API container
docker compose --profile local-db up -d db

# Apply migrations against the local Postgres container
docker compose --profile local-db run --rm \
  -e DATABASE_URL=postgresql://coffee:coffee@db:5432/coffee_club \
  api python manage.py migrate --noinput

# Start the API server pointing at local Postgres
docker compose --profile local-db run --rm -p 8080:8080 \
  -e DATABASE_URL=postgresql://coffee:coffee@db:5432/coffee_club \
  api

# Tear down containers and local database volume
docker compose --profile local-db down -v
```

### Local Production Image Smoke Test (Gunicorn + WhiteNoise)

```bash
docker build -t coffee-club-api:local .

# Verify non-root execution and Django deploy checks
docker run --rm coffee-club-api:local id
docker run --rm \
  -e DJANGO_DEBUG=False \
  -e DJANGO_SECURE_HTTPS=True \
  -e DJANGO_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(50))')" \
  coffee-club-api:local python manage.py check --deploy

# Run Gunicorn production entrypoint locally (HTTP, so DJANGO_SECURE_HTTPS=False)
docker run --rm -p 8080:8080 \
  -e DJANGO_DEBUG=False \
  -e DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1 \
  coffee-club-api:local
```

Verify probes and static assets:
- `GET http://127.0.0.1:8080/health` → `200 {"status": "ok"}`
- `GET http://127.0.0.1:8080/health/ready` → `200 {"status": "ok", "database": "ok"}`
- `GET http://127.0.0.1:8080/api/v1/meta` → `200` (Spanish default)
- `GET http://127.0.0.1:8080/static/admin/css/base.css` → `200` (served by WhiteNoise)

---

## GCP Cloud Run Deployment

Replace placeholders (`<PROJECT_ID>`, `<REGION>`, `<REPO>`, `<SERVICE_NAME>`, `<SUPABASE_REF>`, `<FIREBASE_PROJECT_ID>`, `<FRONTEND_URL>`) with your values.

### 1. Build & Push Image to Artifact Registry

```bash
gcloud artifacts repositories create <REPO> \
  --repository-format=docker \
  --location=<REGION> \
  --project=<PROJECT_ID>

gcloud auth configure-docker <REGION>-docker.pkg.dev

IMAGE="<REGION>-docker.pkg.dev/<PROJECT_ID>/<REPO>/coffee-club-api:v1"
docker build -t "$IMAGE" .
docker push "$IMAGE"
```

### 2. Provision Secret Manager Secrets

Use the **Supavisor transaction pooler URL (port `6543`)** for `DATABASE_URL` so Cloud Run automatically sets `CONN_MAX_AGE = 0` and `DISABLE_SERVER_SIDE_CURSORS = True`.

```bash
printf '%s' '<STRONG_50+_CHAR_SECRET>' | gcloud secrets create coffee-django-secret-key --data-file=- --project=<PROJECT_ID>
printf '%s' 'postgresql://postgres.<SUPABASE_REF>:<PASSWORD>@aws-0-<SB_REGION>.pooler.supabase.com:6543/postgres' | gcloud secrets create coffee-database-url --data-file=- --project=<PROJECT_ID>
printf '%s' '<SUPABASE_SERVICE_ROLE_KEY>' | gcloud secrets create coffee-supabase-service-role-key --data-file=- --project=<PROJECT_ID>
```

### 3. Configure Cloud Run Service Account (No Static JSON Key Needed)

On GCP, leave `GOOGLE_APPLICATION_CREDENTIALS` unset so `firebase-admin` uses Application Default Credentials (ADC):

```bash
SA_EMAIL="coffee-api-sa@<PROJECT_ID>.iam.gserviceaccount.com"

gcloud iam service-accounts create coffee-api-sa \
  --display-name="Coffee Club API Runtime" \
  --project=<PROJECT_ID>

# Grant read access to secrets
for SECRET in coffee-django-secret-key coffee-database-url coffee-supabase-service-role-key; do
  gcloud secrets add-iam-policy-binding "$SECRET" \
    --member="serviceAccount:${SA_EMAIL}" \
    --role="roles/secretmanager.secretAccessor" \
    --project=<PROJECT_ID>
done

# Grant Firebase Authentication Admin (for verify_id_token with check_revoked=True)
gcloud projects add-iam-policy-binding <FIREBASE_PROJECT_ID> \
  --member="serviceAccount:${SA_EMAIL}" \
  --role="roles/firebaseauth.viewer"
```

### 4. Run Database Migrations as a Cloud Run Job (Pre-Traffic)

```bash
gcloud run jobs create coffee-club-migrate \
  --image="$IMAGE" \
  --region=<REGION> \
  --project=<PROJECT_ID> \
  --service-account="$SA_EMAIL" \
  --command="python" \
  --args="manage.py,migrate,--noinput" \
  --set-env-vars="DJANGO_DEBUG=False" \
  --set-secrets="DJANGO_SECRET_KEY=coffee-django-secret-key:latest,DATABASE_URL=coffee-database-url:latest"

gcloud run jobs execute coffee-club-migrate --region=<REGION> --project=<PROJECT_ID> --wait
```

*(Optional)* Apply Phase 8 Supabase Realtime & RLS SQL using the same image (since `/app/sql` is baked into the container):

```bash
gcloud run jobs create coffee-club-apply-rls \
  --image="$IMAGE" \
  --region=<REGION> \
  --project=<PROJECT_ID> \
  --service-account="$SA_EMAIL" \
  --command="python" \
  --args="manage.py,apply_supabase_rls" \
  --set-env-vars="DJANGO_DEBUG=False" \
  --set-secrets="DJANGO_SECRET_KEY=coffee-django-secret-key:latest,DATABASE_URL=coffee-database-url:latest"
```

### 5. Deploy the Cloud Run Service with Probes

```bash
gcloud run deploy <SERVICE_NAME> \
  --image="$IMAGE" \
  --region=<REGION> \
  --project=<PROJECT_ID> \
  --service-account="$SA_EMAIL" \
  --port=8080 \
  --allow-unauthenticated \
  --set-env-vars="DJANGO_DEBUG=False,DJANGO_SECURE_HTTPS=True,DJANGO_ALLOWED_HOSTS=.run.app,CSRF_TRUSTED_ORIGINS=https://*.run.app,CORS_ALLOWED_ORIGINS=<FRONTEND_URL>,SUPABASE_URL=https://<SUPABASE_REF>.supabase.co,FIREBASE_PROJECT_ID=<FIREBASE_PROJECT_ID>" \
  --set-secrets="DJANGO_SECRET_KEY=coffee-django-secret-key:latest,DATABASE_URL=coffee-database-url:latest,SUPABASE_SERVICE_ROLE_KEY=coffee-supabase-service-role-key:latest" \
  --startup-probe="httpGet.path=/health,httpGet.port=8080,initialDelaySeconds=5,periodSeconds=5,failureThreshold=12" \
  --liveness-probe="httpGet.path=/health,httpGet.port=8080,periodSeconds=30,timeoutSeconds=5,failureThreshold=3"
```

Configure the **readiness check** (Cloud Run service health / load balancer health check or post-deploy smoke test) against `GET /health/ready` so traffic is only served when PostgreSQL accepts `SELECT 1`.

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
- **Phase 9 (Complete):** Dockerfile, `docker-compose.yml`, production settings hardening, GCP Cloud Run runbook & final MVP QA
- **Phase 10:** Web Frontend SPA (`es` primary / `en` switcher)
