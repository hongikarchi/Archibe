# backend/ — conventions (shared: Claude Code, Codex, humans)

Loaded on top of the root `AGENTS.md` when working under `backend/`.

## Runtime
- Django 5.2 LTS, Python 3.12 (`backend/.python-version`, CI, prod). Local dev may
  run 3.11. Run via `make backend` / `make dev`; never hand-type `python3`.
- Every URL pattern ends with `/` — `APPEND_SLASH` redirects only GET, not POST.
- JWT: access 1 h, refresh 30 d, rotate + blacklist (`TokenBlacklist` app installed).
- Cache: Django cache abstraction only (`from django.core.cache import cache`).
  Redis in prod via `REDIS_URL`; LocMemCache locally when unset. No direct redis-py.
- Gunicorn `gthread 3x4`, pre-warm on worker init (`gunicorn.conf.py`); env levers
  `PREWARM_ENABLED`, `DB_POOL_ENABLED` — see `backend/railway.toml` comments.

## Databases
- Two aliases. `'default'` = app DB `user_data` (`DB_*`): ORM + migrations.
  `'buildings'` = Make-DB-owned `archi_data` (`BUILDINGS_DB_*`): read-only raw SQL
  via `connections['buildings']`; never ORM, never migrate (`config/db_router.py`).
- PostgreSQL (production: RDS, local: Neon), `sslmode=require`, psycopg 3 (`psycopg[binary,pool]`) with Django's
  built-in pool (`OPTIONS['pool']`, `CONN_MAX_AGE=0`). Raw SQL: `= ANY(%s)` with a
  Python list, never tuple `IN %s`; literal `%` → `%%`; no `psycopg2` imports.
- Any thread you spawn that touches a DB must call `connections.close_all()` in a
  `finally` (returns the pooled connection; a missed call leaks a pool slot).
- Locally `BUILDINGS_DB_HOST` stays on the direct Neon endpoint (not the pooler): the
  HNSW `iterative_scan=strict_order` startup option needs it.
- Roles: runtime `make_web_app` (no DDL, no role mgmt), buildings `make_web`
  (SELECT-only). Migrations run as the owner: `neondb_owner` through
  `make migrate-local` (local child branch), production per
  `docs/runbooks/deploy.md` §4. Nothing
  auto-migrates anywhere. Never put `neondb_owner` in `.env`. Create roles with
  psql `CREATE ROLE … NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION
  NOBYPASSRLS`, not `neonctl roles create`.
- Local `.env` points at a Neon child branch, never at the parent, whose hostname
  contains `broad-hat`. Setup: `docs/runbooks/local-setup.md`.

## Building data
- `canonical_bld_id` only; `is_publishable = true` on every building query;
  `canonical_v2_buildings` is read-only (schema + ownership: `docs/database-schema.md`).
- `images/batch/` POST returns building cards for a `canonical_bld_ids` list.
- Embeddings are pre-computed (HuggingFace API for query embeddings); no
  SentenceTransformers.

## LLM providers
- Parse + board-name: `LLM_PROVIDER=openai` / `gpt-5.4-mini` strict schema in prod
  (env flip, 2026-08-05); code default Gemini (rollback = delete the env var).
  Persona text + images: Gemini, pinned in code. Report prose rules:
  `docs/report-writing.md`.

## Tests and checks
- `./tools/back-validate.sh [app]` = flake8 → migration check → pytest (what the
  maker agents run). CI (`.github/workflows/ci.yml`) is the canonical gate.
- Plain `python -m pytest` runs every app on SQLite in memory: no server, no `.env`.
  `TEST_ON_POSTGRES=1` runs the same tests on the PostgreSQL (with pgvector) named by
  `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_SSLMODE`, in a
  database `test_<DB_NAME>` it creates and drops; CI does this. It stops at once
  unless `DB_HOST` is `localhost` or `127.0.0.1`. The switch is in `tests/database.py`;
  an app's `tests/conftest.py` never touches `DATABASES`.
- `make test-local` passes the online development address and no switch, so it now
  runs on SQLite too; with the switch it is refused.
- Locks (`select_for_update`), races and PostgreSQL-only SQL are tested only with the
  switch on. For a unique or CHECK rule use `refused_by` (`tests/database.py`).
- A model change needs a migration file in the same PR (`makemigrations --check`
  runs in CI). Migration numbering is guarded by the pre-push hook.
