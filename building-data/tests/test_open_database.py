"""The tools in building-data/ refuse a Neon address before connecting (no network, no DB)."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from tools import canonical_v2_neon_loader as loader

TOOLS = Path(loader.__file__).parent
NEON = "ep-made-up-123.ap-southeast-1.aws.neon.tech"
DB_KEYS = ("DATABASE_URL", "DB_URL", "DB_HOST", "DB_PORT", "DB_USER", "DB_NAME", "DB_PASSWORD", "DB_SSLMODE", "PGHOST")


@pytest.fixture
def connected(monkeypatch):
    """Calls that reached psycopg2.connect; .env and the real environment are not read."""
    calls = []
    monkeypatch.setattr(loader.psycopg2, "connect", lambda *args, **kwargs: calls.append((args, kwargs)))
    monkeypatch.setattr(loader, "_load_env", lambda: None)
    for key in DB_KEYS:
        monkeypatch.delenv(key, raising=False)
    return calls


def discrete(host):
    return {"DB_HOST": host, "DB_PORT": "5432", "DB_USER": "u", "DB_NAME": "archi_data"}


@pytest.mark.parametrize("env", [
    discrete(NEON),
    discrete(NEON.upper() + "."),
    {"DATABASE_URL": f"postgresql://u:p@{NEON}/archi_data?sslmode=require"},
    {"DB_URL": f"host={NEON} dbname=archi_data user=u"},
    {"DATABASE_URL": f"postgresql://u:p@127.0.0.1,{NEON}/archi_data"},
    {"DATABASE_URL": "postgresql:///archi_data", "PGHOST": NEON},
])
def test_neon_is_refused_before_connecting(env, connected, monkeypatch):
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    with pytest.raises(SystemExit, match="docs/runbooks/local-setup.md"):
        loader._connect()
    assert connected == []


@pytest.mark.parametrize("env", [
    discrete("127.0.0.1"),
    discrete("neon.tech.example.com"),
    {"DATABASE_URL": "postgresql://u:p@db.example.rds.amazonaws.com/archi_data"},
])
def test_other_addresses_connect(env, connected, monkeypatch):
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    loader._connect()
    assert len(connected) == 1


def test_every_tool_connects_through_the_check():
    direct = [p.name for p in TOOLS.glob("*.py") if re.search(r"psycopg2?\.connect\(", p.read_text(encoding="utf-8"))]
    assert direct == ["canonical_v2_neon_loader.py"]
