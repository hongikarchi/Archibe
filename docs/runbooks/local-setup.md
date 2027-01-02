# Runbook — Local development setup (Windows + macOS)

**Audience**: a new collaborator or agent setting up this repo. Both operating systems are supported; every command below goes through `make`, which picks the right Python for your OS (the Windows `python3` is a Microsoft Store stub that prints "Python" and runs nothing — the Makefile detects and avoids it).

Prerequisites: git, GitHub CLI (`gh auth login`), Node 20, Python 3.12 (3.11 works locally; CI and prod use 3.12 per `backend/.python-version`), `make` (macOS: Xcode CLT; Windows: Git Bash + `winget install ezwinports.make`), Docker Desktop (running; on Windows with its default WSL 2 engine).

---

## 1. Clone and install hooks (once per clone)

```bash
git clone https://github.com/hongikarchi/Archibe.git make_web
cd make_web
./tools/onboarding.sh      # installs the pre-push migration-numbering hook (= tools/install-hooks.sh) + CODEOWNERS prompt
```

`tools/install-hooks.sh` alone is enough if you only want the hook. Without it you can push a duplicate-numbered Django migration that breaks the team.

## 2. Environment files

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env
```

The database values in `backend/.env` already fit the database on your own computer (§4); leave them. Rules for the rest:
- `DB_*` and `BUILDINGS_DB_*` never point at the live database.
- Admin dashboard: with `DJANGO_DEBUG=True` and a non-production `DB_HOST`, any logged-in user gets admin access locally, without `ADMIN_EMAILS` / `grant_admin`. Production keeps the full gate (`backend/apps/admin_dashboard/permissions.py`).
- `REDIS_URL` empty locally (LocMemCache fallback). LLM keys, from the admin, are optional until you touch search/report code.
- `frontend/.env`: `VITE_API_BASE_URL=http://localhost:8001`, `VITE_GOOGLE_CLIENT_ID`, and `VITE_DEV_LOGIN_SECRET` matching the backend `DEV_LOGIN_SECRET` (any string you make up; the dev-login button only renders in `import.meta.env.DEV`).

## 3. Install dependencies and run

Create the venv as `backend/.venv`, where the Makefile looks for it:

```bash
(cd backend && py -3.12 -m venv .venv)         # Windows
(cd backend && python3.12 -m venv .venv)       # macOS
```

Then, on both:

```bash
make db           # start the database; the first time it downloads the image and makes both databases
make setup        # backend deps + migrations + superuser + npm install
make db-load FILE=~/Downloads/archi_data.dump    # real buildings; without the file: make db-sample
make dev          # backend :8001 + frontend :5174 together (on macOS it stops when a port is taken)
```

`make backend` and `make frontend` start one of the two.

## 4. The development database

PostgreSQL 17 with pgvector in Docker, for you alone: `backend/compose.dev.yml`. It listens on `127.0.0.1:15432` only. The data is in the Docker volume `archi-dev_data` and survives stopping, restarts and updates. All checkouts and worktrees on your computer share it.

| Command | Does |
|---|---|
| `make db` | starts it; also after a restart of the computer |
| `make db-stop` | stops it, the data stays |
| `make migrate-local` | applies new migrations; needed after every `tools/git-sync-develop.sh` that brought some. Nothing migrates by itself |
| `make db-load FILE=…` | replaces all building tables with those of the file. Accounts and swipes stay. A damaged file changes nothing |
| `make db-sample` | replaces them with 2,400 made-up buildings (their pictures do not exist) |
| `docker compose -f backend/compose.dev.yml down -v` | **deletes everything in it**, to begin again with `make db` |

Restart the backend after `db-load` and `db-sample`: it keeps building data in memory.

The logins are the ones of production, made by `backend/trial-init.sql`: the app signs in as `make_web_app` (rows only, no DDL) and reads buildings as `make_web` (SELECT only). So a plain `manage.py migrate` is refused; `make migrate-local` signs in as `trial_admin` for that one command. The tools in `building-data/` write buildings as `make_db_loader`; their settings are in `building-data/.env.example`. The password is `local` for all of them.

Symptoms of an old schema: `column X does not exist` 500s, the `app-test` "unapplied migrations" gate.

**The file `archi_data.dump`** holds building data only, no accounts. Ask the admin for it. It never goes into git or to a public place. The admin makes it from any database with the building tables, with `pg_dump` 17 or older:

```bash
pg_dump -Fc -Z 9 --no-owner --no-acl -d archi_data -f archi_data.dump
```

## 5. Tests and checks

```bash
(cd backend && .venv/Scripts/python -m pytest -x -k liked_buildings)   # macOS: .venv/bin/python; needs no database or .env
./tools/back-validate.sh [app_label]           # flake8 → migrate-if-needed → pytest (what back-maker runs)
./tools/front-validate.sh                      # eslint + build
./tools/check-frontend.sh
```

To run them on the database of §4 (in one of their own, `test_user_data`, dropped afterwards):

```bash
cd backend && TEST_ON_POSTGRES=1 DB_HOST=127.0.0.1 DB_PORT=15432 DB_NAME=user_data DB_USER=trial_admin DB_PASSWORD=local DB_SSLMODE=disable .venv/Scripts/python -m pytest -n 4
```

More on both ways: `backend/AGENTS.md` § Tests and checks. CI (`.github/workflows/ci.yml`) is the canonical gate: Python 3.12, pgvector/pg16, `makemigrations --check`, pytest, eslint, build.

## 6. Branch workflow (summary — full rules in `AGENTS.md`/`CLAUDE.md` HARD RULES and `CONTRIBUTING.md`)

```bash
tools/git-sync-develop.sh                 # NOT `git pull`: survives the post-deploy develop force-reset
git checkout -b feature/<role>-<topic>    # algo- / sns- / admin- / claude- / codex-
# ... work, commit ...
git push -u origin feature/<role>-<topic>
gh pr create --base develop               # the PR template fills the checklist
```

Never commit on `main`/`develop`; never `--force`, `--no-verify`, `rebase -i`, `reset --hard` on shared branches. If another session or person is active in the same checkout, do not switch branches under them.

## 7. Switching from a Neon branch

A `backend/.env` that points at a Neon child branch goes on working until you switch, but `make migrate-local` and the tools in `building-data/` refuse it. To switch:

1. Install Docker Desktop and start it.
2. In `backend/.env`, replace the twelve `DB_*` and `BUILDINGS_DB_*` lines with those of `backend/.env.example`. Keep everything else. If you have a `building-data/.env` or `building-data/.env.make-web`, do the same there with its own `.example` file, and remove `DATABASE_URL` and `DB_URL`.
3. `make db`, `make migrate-local`, `make db-load FILE=…` (or `make db-sample`), then start the app as before.

Accounts, boards and swipes of the Neon branch do not come along: sign in again.

## 8. OS differences cheat sheet

| Topic | Windows (Git Bash) | macOS |
|---|---|---|
| Python | `python` or `.venv/Scripts/python` — never `python3` | `python3` / `.venv/bin/python` |
| Shell for `make` | Git Bash (Makefile sets `SHELL := /bin/bash`) or WSL | Terminal |
| Git path conversion | `git show origin/develop:path` may be mangled by MSYS; prefix `MSYS_NO_PATHCONV=1` | n/a |
| Symlinks | need Developer Mode + `git config core.symlinks true`; not relied on in this repo | native |
| Port check in `make dev` | skipped without `lsof` (Git Bash lacks it): make sure yourself that no old server runs | built in |
| Reduced-motion | Windows "show animations" OFF makes Chromium disable smooth scroll; interaction motion ignores it by design | — |

## 9. Where things are

| Need | Location |
|---|---|
| Deploy to production | `docs/runbooks/deploy.md` |
| Branch / PR / roles / file ownership | `CONTRIBUTING.md` |
| Shared rules for humans + AI tools | `AGENTS.md` (Claude Code adds `CLAUDE.md`) |
| Design system | `DESIGN.md` |
| Algorithm theory | `docs/algorithm.md` |
| Building DB schema and ownership | `docs/database-schema.md` |
| Backlog / done log | `Task.md` (moving to GitHub Issues) |
