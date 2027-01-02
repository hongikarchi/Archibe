# building-data/ (Make DB) — rules for every worker

Pipeline that builds the **Archibe** (formerly ArchiTinder) building database: crawl architecture
sites → LLM text + image enrichment → canonical consolidation → load into the PostgreSQL database
`archi_data`. The app in `backend/` and `frontend/` ("make_web" in older documents) reads it.

Loaded on top of the root `AGENTS.md`, which holds the rules for branches, commits, pull requests and
publishing. This file is the only place for the rules of `building-data/`; `CLAUDE.md` loads it.
Paths below are relative to `building-data/`.

## Operating model

- **Who does what** (#541): the office PC holds the raw data and builds new building data as files, with
  their checks. The coordinator session (Make Web 관제탑) loads them into the live database, after the user's
  approval. **The office PC never writes to the live database.**
- **Collaborator ksangjo** owns the app backend / recommendation algorithm and works against the
  database on their own computer, never the live `archi_data`. Ownership, environments, data dictionary and
  dev/prod rules: `docs/HANDOFF_ARCHIBE_DB.md`.
- **State lives in files, never terminal memory.** The durable record is: the data artifacts, the job cards in
  `.claude/ops/jobs/`, and the dashboard. Re-derive state by reading those — never assume in-memory continuity
  between sessions.

## Where the data is

- **Live: `archi_data` on AWS (RDS), since 2026-12-26.** Development: the local database,
  `docs/runbooks/local-setup.md` §4 at the repository root. Neon is no longer used.
- **Current release:** `completeness_c27_cover2026q3`, 39,478 buildings / 36,673 publishable. All tables with
  their columns and row counts: `docs/HANDOFF_ARCHIBE_DB.md` §5. Release history: `docs/schema/CHANGELOG.md`.
- `archi_data` holds architecture data only. `user_data`, a separate database, holds the app's accounts,
  profiles and swipes; nothing here touches it.
- **Logins:** `make_db_loader` writes to `archi_data`, live and local. `make_web` may only SELECT; its settings
  are in the git-ignored `.env.make-web`.
- **Raw data:** `data/` on the office PC, with a copy in S3. What is in it, and what is missing there: `docs/DATA_LAYOUT.md`.

## Pipeline (5 stages — detail in docs/REFERENCE.md)

| Stage | Code | Output |
|---|---|---|
| 1 Crawl | `crawl/{divisare,architizer,archello,metalocus}/` | `data/crawl/<source>.db` |
| 2-3 Enrich | `enrich/`, `tools/d1_enrich_codex.py`, `tools/d2_cover_vision.py` | D-1 text + D-2 image fields |
| 4 Canonical | `canonical/`, `tools/build_strict_canonical.py` | `canonical_buildings_strict_embedded.*.json` |
| 5 Load | `tools/canonical_v2_neon_loader.py`, `tools/canonical_v2_architects_neon_loader.py`, `tools/canonical_v2_tag_stats_build.py`, `tools/vnext_building_images_apply.py`; buildings that are new: `tools/vnext_new_buildings_load.py` | the `canonical_v2_*` tables and `building_images` |

The loaders keep "neon" in their names; they write to whichever PostgreSQL their settings name,
except Neon, which every tool refuses (`open_database` in `tools/canonical_v2_neon_loader.py`).

## Running work

- **Smoke ladder before any large or LLM-cost run:** N=10 (verify schema +
  sample quality + measure tokens/cost per item) → N=100 (failure rate + cost
  extrapolation) → full. Never launch a full LLM run un-smoked — a 2026-05
  incident burned a weekly quota on an unmeasured run.
- **Cost estimate first.** Any run costing more than ~$5 of LLM tokens, or a
  meaningful API-quota fraction, gets a projected-cost line and explicit user
  approval before launch.
- **Batch, not per-item.** Size work in batches (50-500). Steps are idempotent
  (`enrich/tasks_db.py` / resume files) — re-running a completed step is free.
- **Sub-agent concurrency cap ≈ 3-4.** Launching many sub-agents at once hits
  API rate limits (observed 2026-05). Run waves, not floods.
- **Tests:** run `python -m pytest tests` inside this folder (tools: `requirements-dev.txt`); a pull request that changes it runs them on Linux (`.github/workflows/building-data.yml`).
- **Record every non-trivial run** as a job card in `.claude/ops/jobs/`
  (`YYYYMMDD_<slug>.md`: scope, inputs, outputs, cost, result). Two older cards are in `.codex/ops/jobs/`;
  they stay there, and no new ones are added.

## CLI

`run.py` is the legacy-metalocus dispatcher (`run.py --help`). The current
`canonical_v2` pipeline runs through `tools/` scripts — `tools/canonical_v2_*`
(build/QC/completeness), `tools/d1_enrich_codex.py` / `d2_cover_vision.py`
(enrichment) and the loaders of stage 5. `docs/REFERENCE.md` §5 is the map.
Read-only DB inspection: `python tools/canonical_v2_neon_loader.py --inspect-table`.

## Rules

- **Never edit `core/vocab.py`** on your own judgment — vocabulary changes are
  user decisions.
- **Never delete `data/id_registry*.json`** — stable building/architect IDs;
  losing them breaks every downstream join.
- **Never run `git clean` with `-x` or `-X` in the checkout that holds the raw data**
  (`data/`, see `docs/DATA_LAYOUT.md`): git ignores those files, so it deletes them all.
  Older branches do not ignore this data, so on a computer that holds it the line
  `/building-data/data/*` has to be in `.git/info/exclude`, and `git clean` and
  `git add -A` are not used on such branches.
- **Database writes are user-gated.** Never run one (`--upsert --confirm-db-write` or `--apply --confirm-db-write`
  of any loader) without explicit user approval that names it. Always dry-run and present row counts first. On
  the live database even a dry run needs that approval: it locks the rows it touches until it rolls back.
- **Every release that changes `archi_data`** updates `docs/schema/` (`docs/HANDOFF_ARCHIBE_DB.md` §8).
- **Git:** the root `AGENTS.md`; a release of the app: `docs/runbooks/deploy.md` at the repository root. One
  commit per logical change.
- **Plans** (user rule) are in Korean: a short structured explanation (tables / bullets). Put decisions to the
  user one at a time as objective multiple choice, confirm each before the next, and write the formal plan only
  after all are confirmed. Keep plan files concise (no 200-line English dumps).
- **Risky/destructive actions** (file/folder deletes, schema changes, anything
  touching a database, R2, S3 or other shared state) — confirm with the user before acting.

## Known gotchas

- **Which database a tool writes to:** without `--dsn-env`, a loader takes `.env` (git-ignored), where
  `DATABASE_URL` and `DB_URL` win over `DB_*` (`_connect` in `tools/canonical_v2_neon_loader.py`). Pass
  `--dsn-env` wherever a tool has it, and make sure of the target before a write.
- **Re-upsert buildings from c27** (the loader's `DEFAULT_INPUT`), never from c26 or c23_final. c27 lacks the
  five R4 columns by design; the loader adds them from `data/canonical/r4_results.merged.jsonl`. The office PC
  has neither file (`docs/DATA_LAYOUT.md` §2).
- **New buildings** (`bld_1NNNNN`, `arch_1NNNNN`) are added by `tools/vnext_new_buildings_load.py` and are not in c27 or in the
  `building_images` file of 2026-12-29: `tools/vnext_building_images_apply.py sync` with that file would delete their pictures.
  Commands, rules and the undo: `.claude/ops/jobs/20270102_new_buildings_load.md`.
- `image_derived` (the D-2 vision field) is the database's least-reliable
  field — ~24% out-of-controlled-vocabulary. Treat it as advisory; the
  top-level `style/color_tone/atmosphere` (from D-1) are clean. See the audit.
- Don't re-run `enrich/dedup.py` on already-processed buildings.
- `data/` and `images/` stay directly under `building-data/` regardless of which code subpackage
  produced them.
- **A new tool connects through `open_database`** (same file), never `psycopg2.connect`, so that it refuses Neon too.
- **Windows:** run tools with `.venv/Scripts/python.exe` — the system Python lacks `psycopg2`.
- **Architizer picture addresses:** local artifacts (c27, the E1/E2/curated DBs) still hold the closed host
  `architizer-prod.imgix.net`; the database has `images.architizer.com` since 2026-10-16. Whatever is built from
  those artifacts must apply the same mapping (`tools/architizer_image_host_migrate.py`). Source hosts can move
  again; keeping our own copies of the pictures is the durable fix.

## Documents

- `README.md` — what Make DB is + quickstart
- `docs/HANDOFF_ARCHIBE_DB.md` — the database for its users (Korean): ownership, environments, data dictionary,
  sample SQL, caveats, vNext changes, dev/prod rules
- `docs/schema/` — `archi_data.schema.json` snapshot + `CHANGELOG.md` (per release); snapshot and compare with
  `tools/neon_schema_snapshot.py`
- `docs/REFERENCE.md` — schema, vocabularies, tool specs, 5-stage architecture, new-source runbook
- `docs/ARCHITECT_RECOMMENDATION.md` — architects table schema + cold-start + cosine SQL templates
- `docs/MAKEDB_ALGO_SUPPORT_RESPONSE.md` — contract of the three tag tables
- `docs/DATA_LAYOUT.md` — the raw data: where it is, what must stay
- `docs/DATA_QUALITY_BENCHMARK.md` — 10-question make_web benchmark
- `docs/VNEXT_REBUILD_PLAN.md` + `docs/vnext/` (`CONTRACT_*.md`, `PROJECTION_SPEC.md`,
  `BUILDING_IMAGES_DDL.sql`) — vNext rebuild plan and contracts
- `docs/dashboard.html` — pipeline + DB state on the day it was made (regenerate: `python tools/build_dashboard.py`)
- `docs/MIGRATION_WINDOWS.md` — the move from Mac to Windows in 2026-07
- `docs/archive/` — retired docs: source curation (ARCHITIZER_*, DIVISARE_*,
  PROMPT_ARCHITIZER_SOURCE_CURATION), CROSS_SOURCE_IMAGE_*, IMAGE_FINGERPRINT_METHOD,
  HANDOFF_20260731_PARALLEL_SOURCE_CURATION, CROSS_PC_HANDOFF, DIVISARE_IMAGE_IDENTITY_V24, `manifests/`.
  Evidence only; not current guidance. (`docs/vnext/IDENTITY_*_PROTOCOL.md` stay in
  place: tracked `canonical/vnext_identity_*` scripts reference them by path/checksum.)
- `data/reports/db_quality_audit.md` (git-ignored) — 2026-05 database quality audit (verdict: PASS with WARNINGS)
- `.claude/ops/jobs/` — job cards = run history. How the live data came to be:

| When | What | Job card |
|---|---|---|
| 2026-05-24 | app tables and the old `architecture_vectors` dropped from `archi_data`, separate logins | `20260524_neondb_cleanup_role_separation.md` |
| 2026-06-12 | tag tables, material reclassification | `20260612_makeweb_algo_support_tables.md` |
| 2026-06-14 | five R4 axes | `20260614_r4_discriminative_axes.md` |
| 2026-06-14/15 | full audit, typology and material repair; why `style` was left as it is | `20260614_full_census_audit.md`, `20260615_audit_remediation_F1_F3.md` |
| 2026-06-19/21 | accuracy measured, typology refined; which fields pictures cannot verify | `20260619_accuracy_eval_loop.md` |
| 2026-06-21/24 | typology against program; three decisions still open for the user | `20260621_program_contradiction_diagnosis.md` |
| 2026-07-06 | 145 covers re-picked → c27 | `20260705_cover_repick_rereview.md` |
| 2026-10-26, 2026-12-29 | `building_images`, then its picture classes | `20261023_vnext_s6_lite_building_images.md`, `20261227_vnext_s6_labels.md` |
