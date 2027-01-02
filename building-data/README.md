# Make DB (`building-data/`)

Builds and maintains the vector database behind **Archibe** (formerly ArchiTinder) — a
swipe-based architecture recommendation app. This folder is the data pipeline; the app in
`backend/` and `frontend/` ("make_web" in older documents) reads from it.

## What it does

Crawls architecture-publication sites, enriches each building with LLM-derived
descriptive and visual metadata, consolidates four sources into one canonical
record per building, embeds it as a vector, and loads it into PostgreSQL (pgvector).
The live database is on AWS; development uses one on your own computer (`docs/runbooks/local-setup.md` at the
repository root). Pictures are shown from the source sites.

The database's worth is judged by a single question:

> **Will an architect get meaningful, visually accurate recommendations from it?**

Metrics serve that judgment — not the reverse.

## Current state

- **Live table:** `canonical_v2_buildings` — 39,478 buildings, 36,673 of them publishable
  (release `completeness_c27_cover2026q3`). All tables: `docs/HANDOFF_ARCHIBE_DB.md` §5.
- **Quality:** independently audited 2026-05 → **PASS with WARNINGS**. Core
  fields (name, architect, location, year, program) measure 98.8–100% accurate;
  the AI image-analysis field `image_derived` is the known weak spot. Full
  report: `data/reports/db_quality_audit.md` (git-ignored). Later audits: the job cards named in `AGENTS.md`.
- **Sources crawled:** divisare, architizer, archello, metalocus.

## Navigate

- **See the pipeline + DB state** → open `docs/dashboard.html` in a browser. It shows the day it was made.
- **Operate the pipeline** → `AGENTS.md` is the operating manual.
- **Use the database** (ownership, environments, data dictionary) → `docs/HANDOFF_ARCHIBE_DB.md`.
- **Technical reference** (schema, vocabularies, tools, runbooks) → `docs/REFERENCE.md`.
- **Architects recommendation** (schema + SQL templates) → `docs/ARCHITECT_RECOMMENDATION.md`.
- **Run history** → `.claude/ops/jobs/`.

## Repository layout

```
core/             shared infrastructure (vocab, config, utils)
crawl/<source>/   stage 1 — per-source crawlers
enrich/           stages 2-3 — LLM text + image enrichment
canonical/        stage 4 — matching + canonical consolidation
tools/            stage 5 (the database loaders) + audit/dashboard scripts
data/             data artifacts (gitignored)
docs/             reference docs + the web dashboard
.claude/ops/      job cards = run history
```

## Quickstart

```bash
python tools/canonical_v2_neon_loader.py --inspect-table   # read-only look at the database named in .env
python tools/build_dashboard.py                            # refresh docs/dashboard.html
```

Pipeline operations are described in `AGENTS.md` and `docs/REFERENCE.md`.

## Principles

Batch-oriented, idempotent, smoke-tested before scaling, upload user-gated.
No metric-gaming, no unapproved uploads, no silent vocabulary changes.
