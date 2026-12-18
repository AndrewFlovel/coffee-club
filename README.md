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
```

---

## Implementation Roadmap

Development follows vertical slices tracked in [PLAN.md](./PLAN.md):

- **Phase 1 (Complete):** Foundation, `uv` tooling, Django + Django Ninja setup, `/health` & `/health/ready` probes
- **Phase 2:** Identity, default `Group`, Firebase Bearer auth & `UserProfile` (`/api/v1/me`)
- **Phase 3:** Direct media upload signing for Supabase Storage (`/api/v1/uploads/signed-url`)
- **Phase 4:** Coffee of the Week CRUD (`/api/v1/coffees`)
- **Phase 5:** Brewing Rounds ("Method of the Day") & ratio calculation (`/api/v1/brews`)
- **Phase 6:** Cup Tastings upsert & live aggregates (`/api/v1/brews/{brew_id}/tastings/me`)
- **Phase 7:** Group consumption analytics (`/api/v1/summary`)
- **Phase 8:** Supabase Realtime publication, Firebase Third-Party Auth & RLS policies
- **Phase 9:** Dockerfile, `docker-compose.yml`, GCP Cloud Run deployment & final QA
