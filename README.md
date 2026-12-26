# Specialty Coffee Group Tracker

Full-stack application for tracking a group's specialty coffee beans, brewing rounds ("Method of the Day"), and Google ADK-guided cup tastings. Built with a **Python 3.12+ / Django 5.1+ / Django Ninja** REST API (`uv`, `google-adk`) and a **React 19 + TypeScript + Vite + Tailwind CSS v4** Web SPA (`frontend/`, Spanish `es` primary with dynamic English `en` switching), architected for **Supabase** (PostgreSQL, Storage, Realtime), **Firebase Authentication**, **Docker**, **GCP Cloud Run** (backend), and **Vercel** (frontend SPA).

- **Technical Specification (v1.0 MVP):** [specs/specialty_coffee_group_tracker_technical_specification.md](./specs/specialty_coffee_group_tracker_technical_specification.md)
- **Technical Specification (v2.0 — Planned: Email Verification, Group Management & RBAC Role Assignment):** [specs/v2.0_technical_specification.md](./specs/v2.0_technical_specification.md)
- **Implementation Plan:** [PLAN.md](./PLAN.md)

---

## Tech Stack

- **Language & Tooling:** Python 3.12 (`.python-version`), `uv`
- **Web & API:** Django 5.1+ (`5.2`), Django Ninja (`/api/v1/` with OpenAPI 3.1 docs), `django-cors-headers`
- **Configuration & Serving:** `django-environ`, WhiteNoise, Gunicorn
- **Database & Cloud Integrations:** `psycopg[binary]` (PostgreSQL / Supabase), `supabase-py`, Firebase Admin SDK (`firebase-admin`), Google ADK (`google-adk`)
- **Frontend SPA (`frontend/`):** React 19, TypeScript, Vite, Tailwind CSS v4, `i18next` (`es` default / `en` switcher), Firebase Web SDK, `@supabase/supabase-js`, Lucide Icons
- **Testing & Linting:** `pytest`, `pytest-django`, `ruff` (backend); `vitest`, Testing Library, `eslint`, `tsc` (frontend)

---

## Project Structure

```text
coffee-club/
├── .dockerignore
├── .env.example
├── .gitignore
├── .python-version
├── Dockerfile
├── docker-compose.yml
├── PLAN.md
├── pyproject.toml
├── README.md
├── Taskfile.yml
├── uv.lock
├── specs/
│   ├── specialty_coffee_group_tracker_technical_specification.md
│   └── v2.0_technical_specification.md
├── frontend/
│   ├── Dockerfile
│   ├── nginx.conf.template
│   ├── package.json
│   ├── vercel.json
│   ├── vite.config.ts
│   └── src/
│       ├── api/               # Typed /api/v1 client & schema interfaces
│       ├── components/        # AppShell, LanguageSwitcher, ADK GuidedTastingPanel, modals
│       ├── contexts/          # Auth, UserProfile, /meta, language & Realtime state
│       ├── hooks/             # group_id-scoped Supabase Realtime subscription hook
│       ├── i18n/              # i18next setup + es/en translation catalogs
│       ├── lib/               # Firebase Web Auth & Supabase Storage/Realtime helpers
│       ├── pages/             # Login, Coffees, CoffeeDetail, Brews, BrewDetail, Summary, Profile
│       └── utils/             # Intl date/number formatting & live dose:yield preview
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
        │   ├── 0006_cuptasting.py
        │   └── 0007_userprofile_knowledge_level.py
        ├── services/
        │   ├── __init__.py
        │   ├── storage.py
        │   └── tasting_agent.py
        └── tests/
            ├── conftest.py
            ├── test_auth_and_profile.py
            ├── test_brews.py
            ├── test_coffees.py
            ├── test_deployment_config.py
            ├── test_health.py
            ├── test_models.py
            ├── test_summary.py
            ├── test_supabase_realtime_rls.py
            ├── test_tasting_agent.py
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

- **Port `6543` (Supavisor Transaction Pooler):** configures `CONN_MAX_AGE = 0`, `DISABLE_SERVER_SIDE_CURSORS = True`, `CONN_HEALTH_CHECKS = False`, and `OPTIONS["prepare_threshold"] = None`.
- **Port `5432` (Direct / Session Pooler / local Postgres):** configures `CONN_MAX_AGE = 60`, `CONN_HEALTH_CHECKS = True`, and `DISABLE_SERVER_SIDE_CURSORS = False`.

| Variable | Description |
| :--- | :--- |
| `DJANGO_SECRET_KEY` | Django cryptographic secret key (50+ random chars in production) |
| `DJANGO_DEBUG` | Enable debug mode (`True` / `False`, keep `False` in production) |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated allowed hostnames (`localhost,127.0.0.1,.run.app`) |
| `CORS_ALLOWED_ORIGINS` | Comma-separated allowed frontend origins |
| `CSRF_TRUSTED_ORIGINS` | Optional comma-separated trusted origins for HTTPS CSRF checks (e.g., `https://your-service.run.app`) |
| `DJANGO_SECURE_SSL_REDIRECT` | Override HTTPS redirect behavior (defaults to `True` when `DJANGO_DEBUG=False`; `/health` and `/health/ready` are always exempt) |
| `DJANGO_LOG_LEVEL` | Application log level written to stdout (default: `INFO`) |
| `DATABASE_URL` | PostgreSQL connection URI (falls back to SQLite if omitted) |
| `SUPABASE_URL` | Supabase project URL |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase service role key for server-side Storage operations |
| `FIREBASE_PROJECT_ID` | Firebase project ID for ID token verification |
| `GOOGLE_APPLICATION_CREDENTIALS` | Path or raw JSON for Firebase/GCP service account credentials (only needed outside GCP; Cloud Run uses ADC) |
| `GEMINI_API_KEY` | Optional Gemini Developer API key for the Google ADK guided cup-tasting agent (falls back to localized `es`/`en` deterministic templates when unset or offline) |
| `ADK_MODEL` | Gemini model ID used by Google ADK agents (default: `gemini-2.5-flash`) |
| `GOOGLE_GENAI_USE_VERTEXAI` | Set `True` on GCP Cloud Run to authenticate Google ADK via Vertex AI ADC instead of `GEMINI_API_KEY` (default: `False`) |
| `GOOGLE_CLOUD_PROJECT` | GCP project ID for Vertex AI mode (defaults to `FIREBASE_PROJECT_ID`) |
| `GOOGLE_CLOUD_LOCATION` | GCP region for Vertex AI mode (default: `us-central1`) |
| `VITE_API_BASE_URL` | Frontend base URL for Django API (`http://localhost:8080` locally, your deployed Cloud Run URL on Vercel, or empty when using Vite/Nginx proxy) |
| `VITE_SUPABASE_URL` | Supabase project URL used by the SPA for public Storage image URLs and Realtime WebSockets |
| `VITE_SUPABASE_ANON_KEY` | Supabase anon/public key used to open Realtime channels authenticated with Firebase ID tokens |
| `VITE_FIREBASE_API_KEY` | Firebase Web API key for Google & Email/Password sign-in |
| `VITE_FIREBASE_AUTH_DOMAIN` | Firebase Auth domain (`<project-id>.firebaseapp.com`) |
| `VITE_FIREBASE_PROJECT_ID` | Firebase project ID for the Web SDK |
| `VITE_FIREBASE_APP_ID` | Firebase Web App ID |

---

## Web Frontend SPA (`frontend/`)

The Web SPA launches in **Spanish (`es`) by default** and supports instant switching to **English (`en`)** via the header/login `ES | EN` toggle or Profile settings (`UserProfile.preferred_language`). Switching languages updates all UI copy (`i18next`), `Intl` date/number formatting, `Accept-Language` request headers, localized backend `GrindSize` and `knowledge_levels` (`0–5`) labels from `GET /api/v1/meta`, and active Google ADK guided cup-tasting questions.

### Local Frontend Development

```bash
cd frontend
cp .env.example .env   # or define VITE_* variables in the root .env
npm install

# Start Vite dev server at http://localhost:5173
npm run dev

# Lint, run Vitest unit/component tests, and build production bundle
npm run lint
npm test
npm run build
```

Make sure `http://localhost:5173` (and `http://localhost:3000` if testing the production Nginx container) is included in `CORS_ALLOWED_ORIGINS` in your backend `.env`.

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
| `GET` | `/api/v1/meta` | Unauthenticated | Active language (`es` default / `en`), supported languages, and localized `GrindSize` labels |
| `GET` | `/api/v1/me` | Firebase Bearer | Fetch or auto-provision current `UserProfile` |
| `PATCH` | `/api/v1/me` | Firebase Bearer | Update `display_name`, `avatar_url`, or `preferred_language` |
| `POST` | `/api/v1/uploads/signed-url` | Firebase Bearer | Generate a signed Supabase Storage upload URL (`coffee-bags` or `brew-logs`) |
| `GET` / `POST` | `/api/v1/coffees` | Firebase Bearer | List coffees (optional `?is_active=true\|false`) or create a Coffee of the Week |
| `GET` / `PATCH` / `DELETE` | `/api/v1/coffees/{coffee_id}` | Firebase Bearer | Coffee detail with participated brews & filter facets; owner-only `PATCH`/`DELETE` (`409` if brews exist) |
| `GET` / `POST` | `/api/v1/brews` | Firebase Bearer | List brewing rounds (optional `?coffee_id=&brew_date=`) or log a new round with auto-ratio |
| `GET` / `PATCH` / `DELETE` | `/api/v1/brews/{brew_id}` | Firebase Bearer | Brew detail with tastings & live aggregates; owner-only `PATCH`/`DELETE` |
| `PUT` / `DELETE` | `/api/v1/brews/{brew_id}/tastings/me` | Firebase Bearer | Idempotent upsert or delete of current user's tasting for a brew round |
| `GET` | `/api/v1/brews/{brew_id}/tastings/agent/questions` | Firebase Bearer | Google ADK guided tasting: reads `UserProfile.knowledge_level` (`0–5`) and formats 3 adaptive questions (`es`/`en`) |
| `POST` | `/api/v1/brews/{brew_id}/tastings/agent/submit` | Firebase Bearer | Google ADK guided tasting: formats user answers, validates via `CupTastingUpsertIn`, and upserts `CupTasting` |
| `GET` | `/api/v1/summary` | Firebase Bearer | Group consumption summary (cups per user, favorite methods, top-rated coffees; optional `?from_date=&to_date=`) |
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

# Docker Compose (Phase 9)
task docker:build
task docker:up
task docker:migrate
task docker:logs
task docker:down
task docker:prod:up
task docker:prod:migrate
task docker:prod:down
```

---

## Docker & Local Compose

[`Dockerfile`](./Dockerfile) builds a multi-stage (`builder` + `runtime`) production-hardened image using `python:3.12-slim`, `uv sync --frozen --no-dev`, runtime `libpq5`, build-time `collectstatic` (served via WhiteNoise `CompressedManifestStaticFilesStorage`), a non-root `appuser` (UID `10001`, `--home-dir /app`), a `HEALTHCHECK` against `GET /health`, and Gunicorn listening on `${PORT:-8080}`.

### 1. Local Development (Offline PostgreSQL 16)

By default [`docker-compose.yml`](./docker-compose.yml) starts a local `postgres:16-alpine` container (`db`) and connects `web` to it via `DOCKER_DATABASE_URL`, so you can run and test the API without live Supabase or Firebase credentials:

```bash
# Build and start db + web (applies migrations automatically)
docker compose up --build

# Or run detached
docker compose up --build -d
docker compose logs -f web

# Verify probes & docs
curl -i http://localhost:8080/health
curl -i http://localhost:8080/health/ready
curl -i http://localhost:8080/api/v1/meta
curl -i -H "Accept-Language: en" http://localhost:8080/api/v1/meta

# Stop containers
docker compose down
```

- **Optional Firebase credentials:** place your service account JSON inside `./secrets/` (gitignored). It is mounted read-only at `/secrets`.
- **SQL assets:** `./sql` is mounted read-only at `/app/sql` for `apply_supabase_rls`.
- **Connecting to Supabase instead of local Postgres:** set `DOCKER_DATABASE_URL` in your shell to your Supabase PostgreSQL URI (port `5432` or `6543`) when starting Compose.

### 2. Verify the Unmodified Production Image (`--profile prod`)

Run the exact production Gunicorn container (no `./src` bind mount, baked WhiteNoise static assets, non-root `appuser`, and Docker `HEALTHCHECK`) locally over HTTP on port `8081`:

```bash
docker compose --profile prod up --build -d web-prod
docker compose --profile prod exec web-prod id
docker compose --profile prod exec web-prod python src/manage.py migrate --noinput

# Probe Gunicorn, database readiness, and WhiteNoise static assets
curl -i http://localhost:8081/health
curl -i http://localhost:8081/health/ready
curl -i http://localhost:8081/static/admin/css/base.css

# Tear down
docker compose --profile prod down
```

---

## GCP Cloud Run Deployment

Replace placeholders (`PROJECT_ID`, `REGION`, `REPO`, `SERVICE`, `JOB`) with your GCP project values.

### 1. Build & Push to Google Artifact Registry

```bash
export PROJECT_ID="your-gcp-project-id"
export REGION="us-central1"
export REPO="coffee-club"
export IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}/backend:$(git rev-parse --short HEAD)"

gcloud artifacts repositories create "${REPO}" \
  --repository-format=docker \
  --location="${REGION}" \
  --project="${PROJECT_ID}"

gcloud auth configure-docker "${REGION}-docker.pkg.dev"
docker build -t "${IMAGE}" .
docker push "${IMAGE}"
```

### 2. Store Secrets in Secret Manager

Store sensitive runtime values in GCP Secret Manager (use Supabase's Supavisor **transaction pooler port `6543`** for `DATABASE_URL` so Django automatically enables `CONN_MAX_AGE = 0`, `DISABLE_SERVER_SIDE_CURSORS = True`, and `OPTIONS["prepare_threshold"] = None`):

```bash
printf "%s" "$(python -c 'import secrets; print(secrets.token_urlsafe(50))')" | \
  gcloud secrets create django-secret-key --data-file=- --project="${PROJECT_ID}"

printf "%s" "postgresql://postgres.[project-ref]:[password]@aws-0-[region].pooler.supabase.com:6543/postgres" | \
  gcloud secrets create database-url --data-file=- --project="${PROJECT_ID}"

printf "%s" "your-supabase-service-role-key" | \
  gcloud secrets create supabase-service-role-key --data-file=- --project="${PROJECT_ID}"
```

Grant the Cloud Run runtime service account access to read secrets (`roles/secretmanager.secretAccessor`) and verify Firebase Auth tokens (`roles/firebaseauth.viewer` via Application Default Credentials — no static JSON key file needed on GCP).

### 3. Run Database Migrations as a Cloud Run Job (Before Shifting Traffic)

```bash
gcloud run jobs create coffee-club-migrate \
  --image="${IMAGE}" \
  --region="${REGION}" \
  --project="${PROJECT_ID}" \
  --service-account="coffee-club-run@${PROJECT_ID}.iam.gserviceaccount.com" \
  --command="python" \
  --args="src/manage.py,migrate,--noinput" \
  --set-env-vars="DJANGO_DEBUG=False,DJANGO_ALLOWED_HOSTS=.run.app" \
  --set-secrets="DJANGO_SECRET_KEY=django-secret-key:latest,DATABASE_URL=database-url:latest"

gcloud run jobs execute coffee-club-migrate --region="${REGION}" --project="${PROJECT_ID}" --wait
```

*(Optional, after initial migration against Supabase: run `python src/manage.py apply_supabase_rls` via a one-off job execution; `/app/sql` is baked into the image.)*

### 4. Deploy the Cloud Run Service with Probes

Configure startup/liveness probes on `GET /health` and readiness checks on `GET /health/ready`. Both paths are exempted from `SECURE_SSL_REDIRECT` in [`src/config/settings.py`](./src/config/settings.py):

```bash
gcloud run deploy coffee-club-api \
  --image="${IMAGE}" \
  --region="${REGION}" \
  --project="${PROJECT_ID}" \
  --service-account="coffee-club-run@${PROJECT_ID}.iam.gserviceaccount.com" \
  --allow-unauthenticated \
  --port=8080 \
  --set-env-vars="DJANGO_DEBUG=False,DJANGO_ALLOWED_HOSTS=.run.app,CORS_ALLOWED_ORIGINS=https://your-app.vercel.app,CSRF_TRUSTED_ORIGINS=https://your-service.run.app,SUPABASE_URL=https://[project-ref].supabase.co,FIREBASE_PROJECT_ID=your-firebase-project-id" \
  --set-secrets="DJANGO_SECRET_KEY=django-secret-key:latest,DATABASE_URL=database-url:latest,SUPABASE_SERVICE_ROLE_KEY=supabase-service-role-key:latest" \
  --startup-probe="httpGet.path=/health,httpGet.port=8080,initialDelaySeconds=5,periodSeconds=5,failureThreshold=6" \
  --liveness-probe="httpGet.path=/health,httpGet.port=8080,periodSeconds=30,failureThreshold=3" \
  --readiness-probe="httpGet.path=/health/ready,httpGet.port=8080,periodSeconds=10,failureThreshold=3"
```

---

## Vercel Frontend Deployment

Deploy the `frontend/` SPA to Vercel alongside the Cloud Run backend.

### 1. Project Settings

Import the repository in Vercel and configure the following build settings:

- **Root Directory:** `frontend`
- **Framework Preset:** `Vite`
- **Build Command:** `npm run build`
- **Output Directory:** `dist`

### 2. SPA Routing (`frontend/vercel.json`)

[`frontend/vercel.json`](./frontend/vercel.json) defines a catch-all rewrite from `/(.*)` to `/index.html` so direct navigation and page refreshes on client-side React Router routes resolve to the SPA instead of returning `404`.

### 3. Environment Variables

Configure the following variables in Vercel (**Settings → Environment Variables**), matching [`frontend/.env.example`](./frontend/.env.example):

- `VITE_API_BASE_URL` (your deployed Cloud Run backend URL, e.g., `https://your-service.run.app`)
- `VITE_SUPABASE_URL`
- `VITE_SUPABASE_ANON_KEY`
- `VITE_FIREBASE_API_KEY`
- `VITE_FIREBASE_AUTH_DOMAIN`
- `VITE_FIREBASE_PROJECT_ID`
- `VITE_FIREBASE_APP_ID`

### 4. Post-Deployment Wiring

- Add the Vercel origin (`https://<your-app>.vercel.app`) to `CORS_ALLOWED_ORIGINS` on the Cloud Run backend service.
- Add the Vercel domain under **Firebase Console → Authentication → Settings → Authorized domains** so Firebase sign-in works from the deployed frontend.

---

## Supabase Realtime, Third-Party Firebase Auth, RLS & Storage Setup

> **Prerequisite:** Apply Django migrations to your Supabase PostgreSQL database **before** running the SQL script below so all `coffee_*` tables and `group_id` columns exist:
>
> ```bash
> uv run python src/manage.py migrate
> ```

### 1. Apply Realtime Publication & RLS (`sql/supabase_realtime_rls.sql`)

[`sql/supabase_realtime_rls.sql`](./sql/supabase_realtime_rls.sql) is idempotent and configures v2.0 multi-group security:

- Drops legacy v1 policies before removing `private.coffee_current_user_group_id()`, then defines a `SECURITY DEFINER` helper `private.coffee_user_is_group_member(target_group_id uuid)` that checks `public.coffee_groupmembership`, `public.coffee_userprofile`, and `public.coffee_group.is_active = true` using `auth.jwt() ->> 'sub'` (Firebase UID — never `auth.uid()`, which expects a UUID).
- Row-Level Security (without `FORCE ROW LEVEL SECURITY`) on all seven `coffee_*` tables (`coffee_group`, `coffee_userprofile`, `coffee_groupmembership`, `coffee_groupinvite`, `coffee_coffeeoftheweek`, `coffee_brewround`, and `coffee_cuptasting`), so Django's database role/owner continues bypassing RLS for ORM operations.
- Defense-in-depth privilege revocations blocking all direct PostgREST writes (`INSERT`, `UPDATE`, `DELETE`) for `anon` and `authenticated`, and blocking all `SELECT` access on private tables (`coffee_group`, `coffee_userprofile`, `coffee_groupmembership`, and `coffee_groupinvite`).
- Multi-group `SELECT`-only RLS policies for `authenticated` users on `coffee_coffeeoftheweek`, `coffee_brewround`, and `coffee_cuptasting`.
- `REPLICA IDENTITY FULL` and membership in the `supabase_realtime` publication for those three tables.

Verify both catalog configuration and live multi-group / removed-member / archived-group RLS isolation against PostgreSQL with:

```bash
task supabase:verify-rls -- --simulate-rls
# or: uv run python src/manage.py verify_supabase_realtime_rls --simulate-rls
```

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
- **Public buckets (`public = true`):** The Web SPA renders stored `{bucket}/{object_path}` values directly via `${VITE_SUPABASE_URL}/storage/v1/object/public/{bucket}/{object_path}` while keeping direct client uploads disabled (`INSERT`/`UPDATE`/`DELETE` remain restricted to Django's `POST /api/v1/uploads/signed-url` using `service_role`).

**Idempotent SQL provisioning (public read, server-signed write):**

```sql
INSERT INTO storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
VALUES
    ('coffee-bags', 'coffee-bags', true, 5242880, ARRAY['image/jpeg', 'image/png', 'image/webp']),
    ('brew-logs',   'brew-logs',   true, 5242880, ARRAY['image/jpeg', 'image/png', 'image/webp'])
ON CONFLICT (id) DO UPDATE SET
    public = EXCLUDED.public,
    file_size_limit = EXCLUDED.file_size_limit,
    allowed_mime_types = EXCLUDED.allowed_mime_types;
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
- **Phase 8 (Prepared — deferred until Supabase/Firebase cloud setup):** Supabase Realtime publication, Firebase Third-Party Auth, RLS policies & Storage setup
- **Phase 9 (Complete — cloud deploy deferred until Supabase/Firebase setup):** Multi-stage Dockerfile, `docker-compose.yml`, Supavisor/WhiteNoise/proxy hardening, GCP Cloud Run docs & MVP QA
- **Phase 10 (Complete):** Google ADK Guided Cup Tasting Agent (`UserProfile.knowledge_level` `0–5`, `/api/v1/brews/{brew_id}/tastings/agent/*`)
- **Phase 11 (Complete):** Web Frontend SPA (`frontend/`, React + TypeScript + Vite + Tailwind CSS v4 + `i18next`, `es` primary / `en` switchable)
- **v2.0 Phases 12–17 (Planned):** Email verification enforcement (Firebase native link), multi-group management & zero-SMTP invitations, two-dimensional RBAC (`GroupRole` × `CoffeeRole`), multi-group Supabase RLS & Web SPA v2.0 — see [specs/v2.0_technical_specification.md](./specs/v2.0_technical_specification.md) and [PLAN.md](./PLAN.md)
