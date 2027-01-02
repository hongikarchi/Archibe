# ArchiTinder — Local Development Makefile

DEV_SUPERUSER_EMAIL   ?= admin@local.dev
DEV_SUPERUSER_PASSWORD ?= admin1234

BACKEND_DIR  = backend
FRONTEND_DIR = frontend

SHELL := /bin/bash

# Interpreter, resolved relative to BACKEND_DIR (every call site runs after
# `cd $(BACKEND_DIR)`). Windows `python3` is a Store stub that prints "Python"
# and executes nothing, so prefer the backend venv, then a REAL python3
# (verified by executing code), then python.
PYTHON := $(shell \
	if [ -x "$(BACKEND_DIR)/.venv/Scripts/python.exe" ]; then echo .venv/Scripts/python; \
	elif [ -x "$(BACKEND_DIR)/.venv/bin/python" ]; then echo .venv/bin/python; \
	elif [ "$$(python3 -c 'print(42)' 2>/dev/null)" = "42" ]; then echo python3; \
	else echo python; fi)

.PHONY: setup dev backend frontend db db-stop db-load db-sample reset-db migrate-local migrate-prod hyperparams

# ── Setup ────────────────────────────────────────────────────────────────────
setup:
	@echo "==> Installing backend dependencies..."
	cd $(BACKEND_DIR) && $(PYTHON) -m pip install -r requirements.txt
	@echo "==> Running migrations..."
	@(cd $(BACKEND_DIR) && $(PYTHON) manage.py migrate --check >/dev/null 2>&1) || $(MAKE) migrate-local
	@echo "==> Creating superuser (if not exists)..."
	cd $(BACKEND_DIR) && $(PYTHON) manage.py shell -c \
		"from django.contrib.auth import get_user_model; U = get_user_model(); U.objects.filter(email='$(DEV_SUPERUSER_EMAIL)').exists() or U.objects.create_superuser('admin', '$(DEV_SUPERUSER_EMAIL)', '$(DEV_SUPERUSER_PASSWORD)')"
	@echo "==> Installing frontend dependencies..."
	cd $(FRONTEND_DIR) && npm install
	@echo "==> Setup complete."

# ── Dev (both servers) ───────────────────────────────────────────────────────
# Port guard: if 8001/5174 are already bound, a stale server keeps serving OLD
# code while `make dev` half-fails silently (runserver dies on "port in use",
# vite drifts to 5175 which bucket CORS rejects) — fail loudly instead.
dev:
	@for p in 8001 5174; do \
		if lsof -ti tcp:$$p >/dev/null 2>&1; then \
			echo "ERROR: port $$p already in use — a stale dev server would serve OLD code."; \
			echo "  free it:  lsof -ti tcp:$$p | xargs kill"; \
			exit 1; \
		fi; \
	done
	@trap 'kill 0' INT TERM; \
	(cd $(BACKEND_DIR) && $(PYTHON) manage.py runserver 8001) & \
	(cd $(FRONTEND_DIR) && npm run dev) & \
	wait

# ── Backend only ─────────────────────────────────────────────────────────────
backend:
	cd $(BACKEND_DIR) && $(PYTHON) manage.py runserver 8001

# ── Frontend only ────────────────────────────────────────────────────────────
frontend:
	cd $(FRONTEND_DIR) && npm run dev

# ── Development database on this computer (Docker) ───────────────────────────
# backend/compose.dev.yml; the data stays in a Docker volume. Guide: docs/runbooks/local-setup.md
COMPOSE_DB = docker compose -f $(BACKEND_DIR)/compose.dev.yml

db:
	$(COMPOSE_DB) up -d --wait db

db-stop:
	$(COMPOSE_DB) stop

# Real buildings from a file:  make db-load FILE=~/Downloads/archi_data.dump
db-load:
	@./tools/dev-db-load.sh "$(FILE)"

# Made-up buildings, for when you do not have the file
db-sample:
	@./tools/dev-db-load.sh --sample

# ── Reset DB (migrations only, no wipe) ─────────────────────────────────────
reset-db:
	cd $(BACKEND_DIR) && $(PYTHON) manage.py migrate

# ── Hyperparameter table (generated from settings.py RECOMMENDATION) ───────
# docs/algorithm-hyperparameters.md is generated; CI fails when it is stale.
hyperparams:
	$(PYTHON) tools/gen-hyperparams.py

# -- Local DB migrate -------------------------------------------------------------
# The runtime user make_web_app has no DDL, so this signs in as another user for this one command;
# backend/.env stays as it is. Database on this computer (make db): trial_admin, asks nothing.
# Any other host is a Neon child branch from before: neondb_owner, password prompted, never written down.
migrate-local:
	@cd $(BACKEND_DIR); \
	HOST=$$(grep -E '^DB_HOST=' .env | cut -d= -f2- | tr -d '\r'); \
	case "$$HOST" in 127.0.0.1|localhost) \
		DB_USER=trial_admin DB_PASSWORD=local $(PYTHON) manage.py migrate; exit $$?;; \
	esac; \
	NAME=$$(grep -E '^DB_NAME=' .env | cut -d= -f2-); \
	echo; echo "Pending migrations (as current runtime user):"; \
	$(PYTHON) manage.py showmigrations 2>/dev/null | grep '\[ \]' || echo "  (none -- DB already current)"; \
	echo; echo "LOCAL migrate target  ->  HOST=$$HOST  NAME=$$NAME  USER=neondb_owner"; \
	echo "WARNING: runs DDL as neondb_owner. Confirm HOST above is your LOCAL dev branch, NOT production."; \
	read -p "Proceed? type 'yes': " ANS; \
	if [ "$$ANS" != "yes" ]; then echo "aborted."; exit 1; fi; \
	read -s -p "neondb_owner password: " PW; echo; \
	DB_USER=neondb_owner DB_PASSWORD="$$PW" $(PYTHON) manage.py migrate && { echo; echo "Done. Runtime .env unchanged (still make_web_app)."; }

# -- Prod DB migrate ------------------------------------------------------------
migrate-prod:
	@echo "Production is on AWS: deploy/archi.sh server migrate, see docs/runbooks/deploy.md"; exit 1
