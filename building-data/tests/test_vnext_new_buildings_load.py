"""tools/vnext_new_buildings_load.py against a small database: what it adds, what it leaves, and the way back.

Needs COVER_SWAP_TEST_DSN, a PostgreSQL with pgvector on this computer; works in a schema of its own.
"""
import json
import os

import psycopg2
import pytest

from tools import vnext_new_buildings_load as L
from tools.canonical_v2_upload_validator import map_row
from tools.vnext_new_buildings import sha256_file
from tools.vnext_new_buildings_bundle import VERSION, write_jsonl

SCHEMA = "new_buildings_load_test"
DSN = os.environ.get("COVER_SWAP_TEST_DSN")
WRITE = ("--apply", "--confirm-db-write")
EVERYTHING = {t: f"SELECT md5(string_agg(t::text, '|' ORDER BY t::text)) FROM (SELECT * FROM {t}) t" for t in L.TABLES}
EVERYTHING["tags"] = "SELECT md5(string_agg(axis || tag || doc_freq || total_n || corpus_version, '|' ORDER BY axis, tag)) FROM canonical_v2_tag_stats"


def building(n, office, material="wood", publishable=True):
    url = f"https://images.architizer.com/media/{n}.jpg?w=1680"
    return map_row({
        "canonical_bld_id": f"bld_{n:06d}", "name": f"House {n}", "names_alts": [], "location_country": "Italy",
        "location_city": "Rome", "project_year": 2000 + n % 20, "year_kind": "completed", "architect_canonical_ids": [office],
        "architect_names": [f"Office {office}"], "architects_text": f"Office {office}", "program": "Housing",
        "style": "Contemporary", "color_tone": "Neutral", "atmosphere": "Serene", "material_visual": [material],
        "visual_description": f"A house number {n} with a courtyard.", "typology_tags": ["House"], "typology_primary": "House",
        "typology_primary_source": "source_tags", "architectural_elements": [], "covers_by_type": {"exterior": url},
        "all_images": [{"url": url, "source": "architizer", "phash_cluster_id": 0}], "best_image_per_cluster": {},
        "cover_image_url_default": url, "display_cover_url": url, "source_refs": {"architizer": [str(n)]}, "source_urls": {},
        "source_categories": {}, "identity_source": "architizer", "confidence_tier": "T3", "n_sources": 1,
        "is_publishable": publishable}) | {"embedding": [float(n % 7 + 1)] + [.1] * 383}


def pictures(b):
    return [{"canonical_bld_id": b["canonical_bld_id"], "image_asset_id": f"{b['canonical_bld_id']}-{n}", "sort_order": n,
             "url": f"{b['display_cover_url']}&n={n}", "semantic_type": [], "is_cover_default": False, "cover_slot": [],
             "projection_version": VERSION, **dict.fromkeys((
                 "medium", "spatial_context", "framing_scale", "camera_angle", "drawing_kind", "project_state",
                 "project_legibility", "engine", "engine_version"))} for n in range(2)]


def office(arch, slug, buildings):
    return {"canonical_arch_id": arch, "canonical_name": f"Office {arch}", "primary_country": "Italy",
            "source_refs": {"architizer": [slug]}, "n_sources": 1, "confidence_tier": "T3",
            **L._aggregate_buildings(buildings), "is_recommendable": False}


def bundle(folder, buildings, offices):
    folder.mkdir(exist_ok=True)
    write_jsonl(folder / "buildings.jsonl.gz", buildings)
    write_jsonl(folder / "building_images.jsonl.gz", [p for b in buildings for p in pictures(b)])
    write_jsonl(folder / "offices.jsonl", offices)
    (folder / "tag_vocabulary_labels.json").write_bytes((L.ROOT / "data/canonical/tag_vocabulary_labels.json").read_bytes())
    outputs = {p.name: {"sha256": sha256_file(p)} for p in folder.iterdir() if p.name != "manifest.json" and "run_" not in p.name}
    (folder / "manifest.json").write_text(json.dumps({"outputs": outputs}), encoding="utf-8")
    return folder


NEW = [building(100_001, "arch_000001"), building(100_002, "arch_100001", "stone"),
       building(100_003, "arch_100002"), building(100_004, "arch_000001")]
OFFICES = [office("arch_100001", "known-slug", [NEW[1]]), office("arch_100002", "new-slug", [NEW[2]])]


@pytest.fixture()
def db(monkeypatch, tmp_path):
    """Two offices with three buildings, one of them not publishable."""
    if not DSN:
        pytest.skip("COVER_SWAP_TEST_DSN is not set")
    dsn = f"{DSN} options='-c search_path={SCHEMA},public'"
    conn = psycopg2.connect(dsn)
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM pg_available_extensions WHERE name = 'vector'")
    if not cur.fetchone():
        pytest.skip("this PostgreSQL has no pgvector")
    cur.execute("CREATE EXTENSION IF NOT EXISTS vector SCHEMA public")
    cur.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE; CREATE SCHEMA {SCHEMA}")
    cur.execute("DO $$ BEGIN IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'make_web') THEN CREATE ROLE make_web; END IF; END $$")
    cur.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA {SCHEMA} GRANT SELECT ON TABLES TO make_web")
    cur.execute(L.buildings_loader.SCHEMA_SQL + L.buildings_loader.SCHEMA_EVOLUTION_SQL + L.offices_loader.SCHEMA_SQL)
    cur.execute(L.images_loader.DEFAULT_DDL.read_text(encoding="utf-8").replace("public.", ""))
    old = [building(1, "arch_000001"), building(2, "arch_000001", publishable=False), building(3, "arch_000002", "brick")]
    L.insert(cur, L.TABLES[0], L.buildings_loader.COLUMNS, [L.buildings_loader._row_tuple(b) for b in old])
    L.insert(cur, L.TABLES[2], L.offices_loader.COLUMNS, [L.offices_loader._row_tuple(o) for o in (
        office("arch_000001", "one", old[:2]), office("arch_000002", "known-slug", old[2:]))])
    L.rebuild_tags(cur, L.ROOT / "data/canonical/tag_vocabulary_labels.json", "before")
    monkeypatch.setattr(L.images_loader, "MD5_SQL", L.images_loader.MD5_SQL.replace("public.", ""))
    monkeypatch.setenv("TEST_DSN", dsn)
    yield cur
    cur.execute(f"DROP SCHEMA {SCHEMA} CASCADE")
    conn.close()


def run(folder, command, *more):
    return L.main([command, "--dir", str(folder), "--dsn-env", "TEST_DSN", *more])


def state(cur):
    return {k: L.scalar(cur, sql) for k, sql in EVERYTHING.items()}


def test_dry_run_load_check_repeat_and_undo(db, tmp_path, capsys):
    folder = bundle(tmp_path / "load", NEW, OFFICES)
    before = state(db)
    assert run(folder, "load") == 0
    assert state(db) == before and not list(folder.glob("run_*"))
    assert run(folder, "check") == 1

    assert run(folder, "load", *WRITE) == 0
    capsys.readouterr()
    assert run(folder, "check") == 0
    assert json.loads(capsys.readouterr().out)["counts"] == {
        "canonical_v2_buildings": 7, "building_images": 8, "canonical_v2_architects": 3, "publishable": 6, "recommendable_offices": 1}
    db.execute("SELECT canonical_arch_id, building_ids, n_buildings_publishable, is_recommendable FROM canonical_v2_architects ORDER BY 1")
    assert db.fetchall() == [("arch_000001", ["bld_000001", "bld_000002", "bld_100001", "bld_100004"], 3, True),
                             ("arch_000002", ["bld_000003", "bld_100002"], 2, False),  # found by its Architizer slug
                             ("arch_100002", ["bld_100003"], 1, False)]
    db.execute("SELECT md5(string_agg(t::text, '|' ORDER BY t::text)) FROM canonical_v2_buildings t WHERE canonical_bld_id < 'bld_1'")
    assert db.fetchone()[0] == before["canonical_v2_buildings"]

    after = state(db)
    assert run(folder, "load", *WRITE) == 0
    assert state(db) == after
    [run_file] = folder.glob("run_*")  # the second load wrote nothing, so it made no run file
    assert run(folder, "undo", "--run", str(run_file), *WRITE) == 0
    assert state(db) == before


def test_a_longer_file_adds_only_the_rest_and_loads_are_undone_last_first(db, tmp_path):
    first = bundle(tmp_path / "first", NEW[:1], [])
    assert run(first, "load", *WRITE) == 0
    between = state(db)
    second = bundle(tmp_path / "second", NEW, OFFICES)
    assert run(second, "load", *WRITE) == 0
    [one], [two] = first.glob("run_*"), second.glob("run_*")
    assert next(L.read_jsonl(two))["buildings"] == ["bld_100002", "bld_100003", "bld_100004"]
    with pytest.raises(L.Refused, match="offices got or lost"):
        run(first, "undo", "--run", str(one), *WRITE)
    assert run(second, "undo", "--run", str(two), *WRITE) == 0
    assert state(db) == between


def test_an_id_of_another_building_stops_the_load(db, tmp_path):
    db.execute("UPDATE canonical_v2_buildings SET canonical_bld_id = 'bld_100001' WHERE canonical_bld_id = 'bld_000003'")
    before = state(db)
    with pytest.raises(L.Refused, match="ids belong to other buildings"):
        run(bundle(tmp_path / "load", NEW, OFFICES), "load", *WRITE)
    assert state(db) == before


def test_a_changed_file_stops_before_the_database(tmp_path, monkeypatch):
    folder = bundle(tmp_path / "load", NEW, OFFICES)
    (folder / "offices.jsonl").write_text("{}\n", encoding="utf-8")
    monkeypatch.setattr(L.images_loader, "connect", lambda *_: pytest.fail("connected"))
    with pytest.raises(L.Refused, match="offices.jsonl"):
        run(folder, "load")


@pytest.mark.parametrize("command", [["load", "--apply"], ["load", "--confirm-db-write"], ["undo"], ["load", "--run", "x"]])
def test_half_a_command_stops(command, tmp_path, monkeypatch):
    monkeypatch.setattr(L.images_loader, "connect", lambda *_: pytest.fail("connected"))
    with pytest.raises(SystemExit):
        run(tmp_path, *command)
