# Specialty Coffee Group Tracker — Feature-by-Feature Implementation Plan

**Reference Specification:** [specialty_coffee_group_tracker_technical_specification.md](./specialty_coffee_group_tracker_technical_specification.md) (MVP v1.0)  
**Target Stack:** Python 3.12+, Django 5.1+, Django Ninja, `uv`, Supabase (PostgreSQL, Storage, Realtime), Firebase Admin SDK, Docker, GCP Cloud Run

---

## Execution Strategy (Vertical Slices)

This project is built **feature by feature** using vertical slices. Every phase delivers a complete, runnable increment—models and migrations, Pydantic schemas, service/business logic, API endpoints, Django Admin registration, and `pytest` coverage—so the codebase stays verified and deployable at the end of each phase.

```mermaid
flowchart LR
    P1["Phase 1: Foundation & Health"] --> P2["Phase 2: Auth & UserProfile"]
    P2 --> P3["Phase 3: Signed Media Uploads"]
    P2 --> P4["Phase 4: Coffee of the Week"]
    P3 --> P4
    P4 --> P5["Phase 5: Brewing Rounds"]
    P3 --> P5
    P5 --> P6["Phase 6: Cup Tastings"]
    P6 --> P7["Phase 7: Group Summary"]
    P6 --> P8["Phase 8: Realtime, Firebase Auth & RLS"]
    P7 --> P9["Phase 9: Docker, Cloud Run & QA"]
    P8 --> P9
```

### Phase Overview

| Phase | Feature / Deliverable | Key Endpoints & Artifacts |
| :--- | :--- | :--- |
| **Phase 1** | Foundation, `uv` Tooling & Health Probes | `pyproject.toml`, `src/config/*`, `GET /health`, `GET /health/ready` |
| **Phase 2** | Identity, Default Group & User Profiles | `Group`, `UserProfile`, `FirebaseBearerAuth`, `GET /me`, `PATCH /me` |
| **Phase 3** | Direct Media Upload Signing | `services/storage.py`, `POST /api/v1/uploads/signed-url` |
| **Phase 4** | Coffee of the Week Management | `CoffeeOfTheWeek`, `/api/v1/coffees` CRUD |
| **Phase 5** | Brewing Rounds ("Method of the Day") | `BrewRound`, `GrindSize`, `/api/v1/brews` CRUD, ratio & `409` delete protection |
| **Phase 6** | Cup Tastings & Participated Brew Search | `CupTasting`, `PUT/DELETE /api/v1/brews/{brew_id}/tastings/me`, live aggregates |
| **Phase 7** | Group Consumption Summary | `GET /api/v1/summary`, `GroupSummaryOut` |
| **Phase 8** | Supabase Realtime, Third-Party Auth & RLS | `supabase_realtime` publication, RLS policies, bucket setup |
| **Phase 9** | Containerization, Cloud Run & MVP QA | `Dockerfile`, `docker-compose.yml`, `README.md`, end-to-end verification |

---

## Phase 1 — Project Foundation, Tooling & Health Checks

**Goal:** Bootstrap the `uv`-managed Python/Django repository, configure Django Ninja under `/api/v1`, and expose unauthenticated liveness and readiness probes for Docker and Cloud Run.

### Tasks
- [x] Initialize `pyproject.toml` and `uv.lock` with runtime dependencies (`Django>=5.1,<6.0`, `django-ninja`, `psycopg[binary]`, `dj-database-url` or `django-environ`, `django-cors-headers`, `firebase-admin`, `supabase`, `gunicorn`, `whitenoise`) and dev dependencies (`pytest`, `pytest-django`, `ruff`).
- [x] Create `.gitignore` and `.env.example` matching Section 7.2 (`DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, `DJANGO_ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, `FIREBASE_PROJECT_ID`, `GOOGLE_APPLICATION_CREDENTIALS`).
- [x] Scaffold `src/manage.py`, `src/config/{settings.py, urls.py, asgi.py, wsgi.py}`, and the `coffee` Django app (`src/coffee/`) so Django generates default `coffee_*` table names without `db_table` overrides.
- [x] Configure `src/config/settings.py`: `TIME_ZONE = "UTC"`, `USE_TZ = True`, CORS via `CORS_ALLOWED_ORIGINS`, `DATABASE_URL` parsing (supporting SQLite fallback for isolated local tests if needed, and PostgreSQL for runtime), and `NinjaAPI` mounted at `/api/v1` (OpenAPI docs at `/api/v1/docs`).
- [x] Implement unauthenticated root health endpoints in `src/config/urls.py` / `src/coffee/health.py`:
  - `GET /health`: returns `200 {"status": "ok"}` without external dependency calls.
  - `GET /health/ready`: runs `SELECT 1` against the default database connection and returns `200 {"status": "ok", "database": "ok"}` or `503 {"status": "error", "database": "unavailable"}`.
- [x] Add `src/coffee/tests/test_health.py` covering `GET /health`, healthy `GET /health/ready`, and simulated DB error `503`.

### Files Created / Updated
- `pyproject.toml`, `uv.lock`, `.env.example`, `.gitignore`
- `src/manage.py`, `src/config/{settings.py, urls.py, asgi.py, wsgi.py}`
- `src/coffee/{__init__.py, apps.py, health.py, tests/test_health.py}`

### Verification / Exit Criteria
- `uv run python src/manage.py check` passes with zero issues.
- `uv run pytest` passes `test_health.py`.
- `/api/v1/docs`, `/health`, and `/health/ready` respond with expected status codes and JSON payloads.

---

## Phase 2 — Feature: Identity, Default Group & User Profiles (`/api/v1/me`)

**Goal:** Seed the workspace's default group via migration, verify Firebase ID tokens via `FirebaseBearerAuth`, auto-provision `UserProfile` records, and expose profile endpoints.

### Tasks
- [x] Define `Group` (`coffee_group`) and `UserProfile` (`coffee_userprofile`) in `src/coffee/models.py` with `UUIDField` primary keys and `default_group = ForeignKey(Group, on_delete=models.PROTECT)`.
- [x] Generate initial schema migration (`0001_initial.py`) and a reversible Django data migration (`0002_seed_default_group.py`) creating `Group(name="Default Coffee Club", slug="default-coffee-club")`.
- [x] Implement `src/coffee/auth.py`:
  - Initialize `firebase_admin` cleanly using `FIREBASE_PROJECT_ID` / ADC (`GOOGLE_APPLICATION_CREDENTIALS` locally or Cloud Run service account in GCP).
  - Implement `FirebaseBearerAuth(HttpBearer)` calling `firebase_admin.auth.verify_id_token(token, check_revoked=True)`, raising `HttpError(401, "Invalid or expired Firebase token")` on invalid/expired/revoked tokens.
  - Auto-provision `UserProfile` via `get_or_create(firebase_uid=...)`, assigning the seeded `"default-coffee-club"` group and setting `request.auth = user_profile`.
  - Add a helper to derive `display_name` from a verbose/humanized version of the email local-part (replacing `.`, `_`, and `-` with spaces and title-casing, e.g., `andres.flores@example.com` -> `"Andres Flores"`) whenever the Firebase token lacks a `name` claim.
- [x] Define `GroupOut`, `UserSummaryOut`, `UserProfileOut`, and `UserProfileUpdateIn` in `src/coffee/schemas.py`.
- [x] Implement `GET /api/v1/me` and `PATCH /api/v1/me` (updating `display_name` and `avatar_url`) in `src/coffee/api.py`.
- [x] Register `Group` and `UserProfile` in `src/coffee/admin.py`.
- [x] Create reusable mocked Firebase auth test fixtures in `src/coffee/tests/conftest.py` and tests in `src/coffee/tests/test_auth_and_profile.py`.

### Files Created / Updated
- `src/coffee/models.py`, `src/coffee/migrations/0001_initial.py`, `src/coffee/migrations/0002_seed_default_group.py`
- `src/coffee/auth.py`, `src/coffee/schemas.py`, `src/coffee/api.py`, `src/coffee/admin.py`
- `src/coffee/tests/{conftest.py, test_auth_and_profile.py}`

### Verification / Exit Criteria
- Unauthenticated or invalid-token requests return `401`.
- First authenticated request creates `UserProfile` linked to `"default-coffee-club"` and applies the email fallback `display_name` when `name` is missing.
- Subsequent requests reuse the existing `UserProfile` without duplicates; `PATCH /api/v1/me` updates `display_name` / `avatar_url`.

---

## Phase 3 — Feature: Direct Media Upload Signing (`/api/v1/uploads/signed-url`)

**Goal:** Enable direct client uploads to Supabase Storage (`coffee-bags` and `brew-logs`) before implementing Coffee and Brew endpoints that store `{bucket}/{object_path}` values.

### Tasks
- [ ] Implement `src/coffee/services/storage.py` using `supabase-py` (`SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`):
  - Validate `bucket` (`Literal["coffee-bags", "brew-logs"]`) and `content_type` (`"image/jpeg"`, `"image/png"`, `"image/webp"`).
  - Generate a server-side UUID `object_path` (`{uuid}.{ext}`) mapped from `content_type`, ignoring untrusted client filename/path segments to prevent path traversal.
  - Call `storage.from_(bucket).create_signed_upload_url(object_path)` and return `{"signed_url": ..., "token": ..., "object_path": object_path, "path": f"{bucket}/{object_path}"}`.
- [ ] Define `SignedUploadIn` and `SignedUploadOut` schemas in `src/coffee/schemas.py`.
- [ ] Implement `POST /api/v1/uploads/signed-url` protected by `FirebaseBearerAuth` in `src/coffee/api.py`.
- [ ] Add `src/coffee/tests/test_uploads.py` mocking the Supabase client to verify signed URL responses, `{bucket}/{object_path}` formatting, filename sanitization, and `422` validation on invalid buckets or MIME types.

### Files Created / Updated
- `src/coffee/services/{__init__.py, storage.py}`
- `src/coffee/schemas.py`, `src/coffee/api.py`
- `src/coffee/tests/test_uploads.py`

### Verification / Exit Criteria
- Valid requests return `200` with `signed_url`, `token`, `object_path`, and `{bucket}/{object_path}` `path`.
- Unsupported `bucket` or `content_type` values are rejected with `422`; unauthenticated requests return `401`.

---

## Phase 4 — Feature: Coffee of the Week Management (`/api/v1/coffees`)

**Goal:** Deliver full CRUD, multi-active coffee support, as-is `bag_image_path` handling, and owner-only mutation enforcement for `CoffeeOfTheWeek`.

### Tasks
- [ ] Add `CoffeeOfTheWeek` (`coffee_coffeeoftheweek`) to `src/coffee/models.py` and generate migration `0003_coffeeoftheweek.py`:
  - Fields: `id` (`UUIDField`), `group` (`CASCADE`), `origin`, `roaster`, `varietal_or_process`, `roast_date`, `bag_image_path` (nullable, stored/returned as-is `{bucket}/{object_path}`), `is_active` (`default=True`, `db_index=True`; multiple active coffees allowed simultaneously), `created_by` (`PROTECT`), `created_at`, `updated_at`.
- [ ] Define `CoffeeIn`, `CoffeePatchIn`, `CoffeeOut`, `CoffeeFiltersAppliedOut`, `CoffeeDateRangeOut`, `CoffeeFiltersOut`, and `CoffeeDetailOut` in `src/coffee/schemas.py`.
- [ ] Implement `/api/v1/coffees` endpoints in `src/coffee/api.py`:
  - `GET /coffees`: filter by optional `?is_active=true|false` scoped to `request.auth.default_group_id`, ordered `roast_date DESC, created_at DESC`.
  - `POST /coffees`: return `201: CoffeeOut` assigning `group = request.auth.default_group` and `created_by = request.auth`.
  - `GET /coffees/{coffee_id}`: return `200: CoffeeDetailOut` (initially `brew_count: 0`, `can_delete: coffee.created_by_id == request.auth.id`, empty `filters` & `participated_brews: []`; enriched in Phases 5 and 6).
  - `PATCH /coffees/{coffee_id}`: owner-only (`403` if `coffee.created_by_id != request.auth.id`).
  - `DELETE /coffees/{coffee_id}`: owner-only (`403` for non-owners); returns `204` when unused and `409 Conflict` if protected by dependent rows.
- [ ] Register `CoffeeOfTheWeek` in `src/coffee/admin.py`.
- [ ] Add `src/coffee/tests/test_coffees.py` covering creation, multiple concurrent `is_active=True` coffees, `?is_active` filtering, as-is `bag_image_path`, `PATCH` updates, and `403` ownership checks.

### Files Created / Updated
- `src/coffee/models.py`, `src/coffee/migrations/0003_coffeeoftheweek.py`
- `src/coffee/schemas.py`, `src/coffee/api.py`, `src/coffee/admin.py`
- `src/coffee/tests/test_coffees.py`

### Verification / Exit Criteria
- Multiple active coffees can coexist; `GET /coffees?is_active=true|false` filters accurately.
- Non-owners receive `403` on `PATCH` and `DELETE`.

---

## Phase 5 — Feature: Brewing Rounds / "Method of the Day" (`/api/v1/brews`)

**Goal:** Deliver `BrewRound` CRUD, standardized `GrindSize` validation, auto-calculated `dose_yield_ratio`, denormalized `group_id` sync, `409 Conflict` protection on `DELETE /coffees/{coffee_id}`, and author-side `CoffeeDetailOut` filtering.

### Tasks
- [ ] Add `GrindSize(models.TextChoices)` and `BrewRound` (`coffee_brewround`) to `src/coffee/models.py` and generate migration `0004_brewround.py`:
  - Denormalized `group = ForeignKey(Group, on_delete=models.CASCADE, related_name="brew_rounds")`.
  - Protected coffee link: `coffee = ForeignKey(CoffeeOfTheWeek, on_delete=models.PROTECT, related_name="brew_rounds")`.
  - `dose_grams` & `yield_grams` with `MinValueValidator(Decimal("0.1"))` plus DB `CheckConstraint(condition=Q(dose_grams__gt=0) & Q(yield_grams__gt=0), ...)`.
  - `brew_image_path` stored/returned as-is `{bucket}/{object_path}`.
  - `BrewRound.save()` syncs `self.group_id = self.coffee.group_id` and calculates `dose_yield_ratio` (`round(yield_grams / dose_grams, 1)`, stripping trailing `.0`, e.g., `"1:16"`, `"1:15.5"`).
- [ ] Define `BrewRoundIn`, `BrewRoundPatchIn`, `BrewRoundOut`, and `BrewRoundDetailOut` in `src/coffee/schemas.py`.
- [ ] Implement `/api/v1/brews` endpoints in `src/coffee/api.py`:
  - `GET /brews`: optional `?coffee_id=<uuid>&brew_date=YYYY-MM-DD`, ordered `brew_date DESC, created_at DESC`.
  - `POST /brews`: return `201: BrewRoundOut`.
  - `GET /brews/{brew_id}`: return `200: BrewRoundDetailOut` (`tastings: []` until Phase 6).
  - `PATCH /brews/{brew_id}`: owner-only (`403` for non-owners), recalculates `dose_yield_ratio` on `dose_grams`/`yield_grams` changes.
  - `DELETE /brews/{brew_id}`: owner-only (`403` for non-owners), returns `204`.
- [ ] Update `CoffeeOfTheWeek` endpoints in `src/coffee/api.py`:
  - `DELETE /coffees/{coffee_id}` catches `ProtectedError` (or checks existing `brew_rounds`) and returns `409 Conflict` guiding clients to archive via `PATCH` `is_active=false`.
  - `GET /coffees/{coffee_id}` computes `brew_count`, `can_delete` (`owner and brew_count == 0`), date-ordered `participated_brews` (`logged_by == request.auth`, `brew_date DESC, created_at DESC`), `filters` facets (`available_methods`, `available_grind_sizes`, `date_range`), and applies `?search=`, `?method_name=`, `?grind_size=`, `?from_date=`, `?to_date=`.
- [ ] Register `BrewRound` in `src/coffee/admin.py`.
- [ ] Add `src/coffee/tests/test_models.py` (ratio formatting, `group_id` sync, zero/negative DB check constraints) and `src/coffee/tests/test_brews.py` (`/brews` CRUD, `422` invalid `grind_size`, `403` ownership, `409` protected coffee deletion, `CoffeeDetailOut` filter facets).

### Files Created / Updated
- `src/coffee/models.py`, `src/coffee/migrations/0004_brewround.py`
- `src/coffee/schemas.py`, `src/coffee/api.py`, `src/coffee/admin.py`
- `src/coffee/tests/{test_models.py, test_brews.py}`

### Verification / Exit Criteria
- Invalid `grind_size` or non-positive `dose_grams`/`yield_grams` returns `422`.
- `dose_yield_ratio` updates accurately on both `POST /brews` and `PATCH /brews/{brew_id}`.
- Deleting a coffee with existing brew rounds returns `409 Conflict` and preserves data.

---

## Phase 6 — Feature: Cup Tastings (`/api/v1/brews/{brew_id}/tastings/me`)

**Goal:** Implement one combined tasting per user per brew round with DB constraints, wire live tasting aggregations into `BrewRoundOut` / `BrewRoundDetailOut`, and complete taster participation + search in `GET /coffees/{coffee_id}`.

### Tasks
- [ ] Add `CupTasting` (`coffee_cuptasting`) to `src/coffee/models.py` and generate migration `0005_cuptasting.py`:
  - Denormalized `group = ForeignKey(Group, on_delete=models.CASCADE, related_name="cup_tastings")` synced in `CupTasting.save()` via `self.group_id = self.brew_round.group_id`.
  - `UniqueConstraint(fields=["brew_round", "taster"], name="unique_taster_per_brew_round")`.
  - Django 5.1+ `CheckConstraint(condition=Q(rating__gte=1) & Q(rating__lte=5), name="valid_tasting_rating_range")`.
  - Django 5.1+ `CheckConstraint(condition=Q(cup_count__gte=1), name="valid_cup_count_min")`.
- [ ] Define `CupTastingUpsertIn` (validating `cup_count >= 1`, `1 <= rating <= 5`, clean string list for `flavor_notes`) and `CupTastingOut` in `src/coffee/schemas.py`.
- [ ] Implement tasting endpoints in `src/coffee/api.py`:
  - `PUT /brews/{brew_id}/tastings/me`: upserts via `CupTasting.objects.update_or_create(brew_round=brew_round, taster=request.auth, defaults=...)` and returns `200: CupTastingOut`.
  - `DELETE /brews/{brew_id}/tastings/me`: deletes current user's tasting for that brew round and returns `204: No Content`.
- [ ] Enrich `BrewRound` and `CoffeeDetailOut` queries in `src/coffee/api.py`:
  - Annotate `BrewRound` querysets with `total_cups = Coalesce(Sum("tastings__cup_count"), 0)`, `tasting_count = Count("tastings")`, and `average_rating = Avg("tastings__rating")` (`null` when `0` tastings).
  - Populate `BrewRoundDetailOut.tastings` ordered deterministically.
  - Expand `GET /coffees/{coffee_id}` participation filter to `Q(logged_by=request.auth) | Q(tastings__taster=request.auth)` (using `.distinct()`), and match `?search=` across `method_name`, `tastings__flavor_notes`, and `tastings__comments`.
- [ ] Register `CupTasting` in `src/coffee/admin.py`.
- [ ] Add `src/coffee/tests/test_tastings.py` and expand `src/coffee/tests/test_models.py` for unique constraint enforcement, `condition=` DB check constraints, idempotent `PUT` updates, `422` rating bounds, aggregated `total_cups`/`average_rating`, and taster participation search/filtering on `GET /coffees/{coffee_id}`.

### Files Created / Updated
- `src/coffee/models.py`, `src/coffee/migrations/0005_cuptasting.py`
- `src/coffee/schemas.py`, `src/coffee/api.py`, `src/coffee/admin.py`
- `src/coffee/tests/{test_models.py, test_tastings.py}`

### Verification / Exit Criteria
- Repeated `PUT /api/v1/brews/{brew_id}/tastings/me` calls update in place with a single row in `coffee_cuptasting`.
- Ratings outside `1..5` or `cup_count < 1` return `422`.
- `BrewRoundOut` aggregates and `CoffeeDetailOut.participated_brews` reflect both logged and tasted rounds.

---

## Phase 7 — Feature: Group Consumption Summary (`/api/v1/summary`)

**Goal:** Provide group-wide consumption analytics across optional date ranges without N+1 query overhead.

### Tasks
- [ ] Define `GroupSummaryOut` (and sub-schemas: `UserCupSummaryOut`, `MethodSummaryOut`, `TopRatedCoffeeOut`) in `src/coffee/schemas.py`.
- [ ] Implement `GET /api/v1/summary` (`?from_date=YYYY-MM-DD&to_date=YYYY-MM-DD`) in `src/coffee/api.py`:
  - Scope queries to `request.auth.default_group_id` and filter by `brew_date` window when `from_date` / `to_date` are provided.
  - Aggregate `cups_per_user` (sum of `CupTasting.cup_count` per taster), `favorite_methods` (brew count and total cups per `method_name`), and `top_rated_coffees` (average rating, total cups, brew count per `CoffeeOfTheWeek`).
- [ ] Add `src/coffee/tests/test_summary.py` verifying empty-group behavior, multi-user totals, method ranking, coffee rating averages, and date-range filtering.

### Files Created / Updated
- `src/coffee/schemas.py`, `src/coffee/api.py`
- `src/coffee/tests/test_summary.py`

### Verification / Exit Criteria
- `/api/v1/summary` handles empty datasets cleanly and returns exact aggregated metrics across date filters.

---

## Phase 8 — Feature: Supabase Realtime, Third-Party Firebase Auth & RLS

**Goal:** Wire Supabase PostgreSQL Realtime broadcasts, Firebase Third-Party Auth JWT validation, Row-Level Security (RLS) policies, and Storage bucket setup so clients receive live `group_id`-scoped updates without bypassing Django for writes.

### Tasks
- [ ] Create `sql/supabase_realtime_rls.sql` (and document/apply idempotently):
  - Add `coffee_coffeeoftheweek`, `coffee_brewround`, and `coffee_cuptasting` to the `supabase_realtime` publication.
  - Enable RLS on `coffee_group`, `coffee_userprofile`, `coffee_coffeeoftheweek`, `coffee_brewround`, and `coffee_cuptasting`.
  - Deny all direct PostgREST writes (`INSERT`, `UPDATE`, `DELETE`) for `anon` and `authenticated` roles (writes occur exclusively via Django's DB role).
  - Grant `SELECT` RLS policies on `coffee_coffeeoftheweek`, `coffee_brewround`, and `coffee_cuptasting` only to `authenticated` users whose Firebase JWT `sub` (`auth.jwt() ->> 'sub'`) maps to a `coffee_userprofile.firebase_uid` belonging to the row's `group_id`.
- [ ] Document Supabase Storage bucket provisioning (`coffee-bags` and `brew-logs`) and Supabase Auth Third-Party Firebase provider setup (`FIREBASE_PROJECT_ID`).
- [ ] Verify Realtime subscription filtering by `group_id` across all three Realtime-enabled tables (`coffee_coffeeoftheweek`, `coffee_brewround`, `coffee_cuptasting`).

### Files Created / Updated
- `sql/supabase_realtime_rls.sql`
- `README.md` (Supabase setup section)

### Verification / Exit Criteria
- Direct PostgREST `INSERT`/`UPDATE`/`DELETE` calls using `anon` or `authenticated` JWTs are rejected by RLS.
- Authenticated Firebase clients receive `postgres_changes` events filtered by `group_id`.

---

## Phase 9 — Containerization, GCP Cloud Run Readiness & Final MVP Verification

**Goal:** Package the application in a production-hardened Docker image using `uv`, configure local Compose and GCP Cloud Run deployment, and pass every MVP acceptance criterion.

### Tasks
- [ ] Configure production DB & static settings in `src/config/settings.py`:
  - Support Supavisor transaction pooler (port `6543`) with `DISABLE_SERVER_SIDE_CURSORS = True` and `CONN_MAX_AGE = 0` (vs. `CONN_MAX_AGE = 60` on port `5432`).
  - Configure `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")` and WhiteNoise static file serving for Django Admin / OpenAPI assets.
- [ ] Create `.dockerignore` and `Dockerfile`:
  - Base image `python:3.12-slim` with `uv` binary, `pyproject.toml`, and `uv.lock`.
  - Run `uv sync --frozen --no-dev` alongside `libpq` runtime libs, copy `src/`, run `collectstatic --noinput`, switch to non-root `appuser`.
  - Define `HEALTHCHECK` calling `GET /health` and entrypoint `gunicorn config.wsgi:application --bind 0.0.0.0:${PORT:-8080} --workers 2 --threads 4`.
- [ ] Create `docker-compose.yml` mapping `8080:8080`, loading `.env`, mounting local Firebase service account credentials, and running `python manage.py runserver 0.0.0.0:8080` (with optional local PostgreSQL service for offline development).
- [ ] Write `README.md` covering local `uv` setup, running `pytest` / `ruff`, `docker compose` usage, GCP Artifact Registry push, Secret Manager bindings, Cloud Run migration job (`python manage.py migrate --noinput`), and Cloud Run startup/liveness (`/health`) + readiness (`/health/ready`) probe configuration.
- [ ] Run final verification pass against all 6 Acceptance Criteria in Section 8 of the specification:
  1. `401` on unauthenticated requests; auto-created and reused `UserProfile`.
  2. Invalid `grind_size` returns `422`; `dose_yield_ratio` persists accurately on create and update.
  3. Idempotent `PUT /api/v1/brews/{brew_id}/tastings/me` updates in place; invalid ratings (`<1` or `>5`) return `422`.
  4. `403` on unauthorized `PATCH` / `DELETE` across coffees and brew rounds; `409` when deleting a coffee with brews.
  5. `POST /api/v1/uploads/signed-url` returns valid signed upload payload with `{bucket}/{object_path}`.
  6. Identical Docker image builds and passes migrations, `/health`, and `/health/ready` locally and on Cloud Run.

### Files Created / Updated
- `Dockerfile`, `.dockerignore`, `docker-compose.yml`, `README.md`
- `src/config/settings.py`

### Verification / Exit Criteria
- `uv run ruff check .` and `uv run pytest` pass cleanly with zero failures.
- `docker compose up --build` starts cleanly, applies migrations, and passes `/health` and `/health/ready`.
