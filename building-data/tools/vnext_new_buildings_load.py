#!/usr/bin/env python3
"""Put the files of tools/vnext_new_buildings_bundle.py next to the buildings in archi_data, or take them out again.

    python tools/vnext_new_buildings_load.py load  --dir <load folder> --dsn-env <NAME>                     # dry run
    python tools/vnext_new_buildings_load.py load  --dir <load folder> --dsn-env <NAME> --apply --confirm-db-write
    python tools/vnext_new_buildings_load.py check --dir <load folder> --dsn-env <NAME>
    python tools/vnext_new_buildings_load.py undo  --run <run file of the load> --dir ... [--apply --confirm-db-write]

One transaction; a dry run does everything and rolls back, so it takes the same locks and as long as the load.
Buildings that are there already are skipped, so a longer file or a second run adds only what is missing.
It inserts buildings, their pictures and new offices. Of what was there it changes only: the derived columns
(DERIVED) of offices that get a new building, and the three tag tables, which are made again.
The run file, written before the commit, holds the inserted ids and the offices as they were; undo needs it.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import psycopg2.extras

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from tools import canonical_v2_architects_neon_loader as offices_loader  # noqa: E402
from tools import canonical_v2_neon_loader as buildings_loader  # noqa: E402
from tools import canonical_v2_tag_stats_build as tags  # noqa: E402
from tools import vnext_building_images_apply as images_loader  # noqa: E402
from tools.canonical_v2_architects_build import _aggregate_buildings  # noqa: E402
from tools.vnext_new_buildings import sha256_file  # noqa: E402
from tools.vnext_new_buildings_bundle import read_jsonl, write_jsonl  # noqa: E402

CORPUS = "c27_cover2026q3+new_buildings_v1"
# What _aggregate_buildings works out from an office's buildings; an office's own facts are never touched.
DERIVED = ("building_ids", "n_buildings", "n_buildings_publishable", "countries", "cities", "top_programs", "top_styles",
           "top_color_tones", "top_atmospheres", "top_materials", "top_typologies", "top_arch_elements",
           "feature_distribution", "earliest_project_year", "latest_project_year", "hero_building_id",
           "portfolio_embedding", "is_recommendable")
OFFICE_INPUT = ("canonical_bld_id", "is_publishable", "program", "style", "color_tone", "atmosphere", "material_visual",
                "architectural_elements", "typology_primary", "typology_tags", "location_country", "location_city",
                "project_year", "confidence_tier", "n_sources", "display_cover_url")
CHECKED = ("name", "architects_text", "location_country", "location_city", "project_year", "program", "style",
           "material_visual", "visual_description", "typology_primary", "display_cover_url", "covers_by_type",
           "source_refs", "is_publishable")
KEPT = ("canonical_bld_id", "architect_canonical_ids", *CHECKED)  # whole rows of all buildings would take 2 GB more
TABLES = ("canonical_v2_buildings", "building_images", "canonical_v2_architects")


class Refused(RuntimeError):
    pass


def read_bundle(folder: Path) -> dict:
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    for name, want in manifest["outputs"].items():
        if sha256_file(folder / name) != want["sha256"]:
            raise Refused(f"{name} is not the file of the manifest")
    return {"manifest": manifest, "folder": folder,
            "buildings": [{k: b[k] for k in KEPT} for b in read_jsonl(folder / "buildings.jsonl.gz")],
            "offices": list(read_jsonl(folder / "offices.jsonl"))}


def scalar(cur, sql: str, params=None):
    cur.execute(sql, params)
    return cur.fetchone()[0]


def counts(cur) -> dict[str, int]:
    return {t: scalar(cur, f"SELECT count(*) FROM {t}") for t in TABLES} | {
        "publishable": scalar(cur, "SELECT count(*) FROM canonical_v2_buildings WHERE is_publishable"),
        "recommendable_offices": scalar(cur, "SELECT count(*) FROM canonical_v2_architects WHERE is_recommendable")}


def start(cur) -> None:
    """Nobody else may write to the two tables meanwhile; reading goes on."""
    cur.execute("SET LOCAL lock_timeout = '10s'")
    cur.execute("LOCK TABLE canonical_v2_buildings, canonical_v2_architects, building_images IN SHARE ROW EXCLUSIVE MODE")


def insert(cur, table: str, columns, rows) -> None:
    """Plain inserts, no upsert: an id that exists is an error here."""
    psycopg2.extras.execute_values(
        cur, f"INSERT INTO {table} ({', '.join(columns)}, created_at, updated_at) VALUES %s", rows,
        template="(" + ",".join(["%s"] * len(columns)) + ", NOW(), NOW())", page_size=200)


def pick_new(cur, bundle: dict) -> tuple[list[dict], list[dict]]:
    """(buildings, offices) of the bundle that are not in the database. Uses the office that the database already
    has for an Architizer firm, in place of a new one of the bundle."""
    cur.execute("SELECT canonical_bld_id, source_refs FROM canonical_v2_buildings WHERE canonical_bld_id = ANY(%s)",
                ([b["canonical_bld_id"] for b in bundle["buildings"]],))
    there = dict(cur.fetchall())
    if wrong := [b["canonical_bld_id"] for b in bundle["buildings"]
                 if there.get(b["canonical_bld_id"], b["source_refs"]) != b["source_refs"]]:
        raise Refused(f"{len(wrong)} ids belong to other buildings in the database, such as {wrong[:3]}")
    cur.execute("SELECT canonical_arch_id, source_refs->'architizer' FROM canonical_v2_architects")
    office_ids, by_slug = set(), {}
    for arch, slugs in cur.fetchall():
        office_ids.add(arch)
        by_slug.update(dict.fromkeys(slugs or [], arch))
    same = {o["canonical_arch_id"]: by_slug[o["source_refs"]["architizer"][0]] for o in bundle["offices"]
            if by_slug.get(o["source_refs"]["architizer"][0], o["canonical_arch_id"]) != o["canonical_arch_id"]}
    buildings = [b | {"architect_canonical_ids": [same.get(a, a) for a in b["architect_canonical_ids"]]}
                 for b in bundle["buildings"] if b["canonical_bld_id"] not in there]
    needed = {a for b in buildings for a in b["architect_canonical_ids"]} - office_ids
    offices = [o for o in bundle["offices"] if o["canonical_arch_id"] in needed]
    if lost := needed - {o["canonical_arch_id"] for o in offices}:
        raise Refused(f"{len(lost)} offices are in neither the database nor the bundle, such as {sorted(lost)[:3]}")
    return buildings, offices


def derive(cur, arch_ids: list[str]) -> dict[str, dict]:
    """{office: its derived columns}, from the buildings as they are in this transaction."""
    of = defaultdict(list)
    wanted = set(arch_ids)
    cur.execute(f"SELECT architect_canonical_ids, embedding::text, {', '.join(OFFICE_INPUT)} FROM canonical_v2_buildings "
                "WHERE architect_canonical_ids && %s ORDER BY canonical_bld_id", (arch_ids,))
    for archs, vector, *values in cur:
        row = dict(zip(OFFICE_INPUT, values)) | {"embedding": json.loads(vector)}
        for a in wanted.intersection(archs):
            of[a].append(row)
    return {a: _aggregate_buildings(rows) for a, rows in of.items()}


def read_offices(cur, arch_ids: list[str]) -> list[dict]:
    columns = ("canonical_arch_id", "updated_at", *DERIVED)
    cur.execute(f"SELECT {', '.join(c + '::text' if c in ('updated_at', 'portfolio_embedding') else c for c in columns)} "
                "FROM canonical_v2_architects WHERE canonical_arch_id = ANY(%s) ORDER BY 1", (arch_ids,))
    return [dict(zip(columns, r)) for r in cur.fetchall()]


def write_offices(cur, rows: list[dict]) -> None:
    for r in rows:
        values = [psycopg2.extras.Json(r[c]) if c == "feature_distribution" else
                  buildings_loader._vec_literal(r[c]) if isinstance(r[c], list) and c == "portfolio_embedding" else r[c]
                  for c in DERIVED]
        cur.execute(f"UPDATE canonical_v2_architects SET {', '.join(c + ' = %s' for c in DERIVED)}, "
                    "updated_at = coalesce(%s::timestamptz, now()) WHERE canonical_arch_id = %s",
                    (*values, r.get("updated_at"), r["canonical_arch_id"]))
        if cur.rowcount != 1:
            raise Refused(f"office {r['canonical_arch_id']} is gone")


def rebuild_tags(cur, labels: Path, corpus: str) -> dict:
    """The three tag tables, with the functions of canonical_v2_tag_stats_build."""
    cur.execute(tags.SCHEMA_SQL)
    total = tags.fetch_total_n(cur)
    *rows, warnings, generic = tags.build_rows({a: tags.fetch_axis_stats(cur, a) for a in tags.ALL_AXES},
                                               tags.load_labels(labels), total, corpus)
    tags.write_tables(cur, *rows)
    checks = tags.qc(cur, *rows, total, warnings, generic)
    if failed := [c for c in checks if c["status"] == "FAIL"]:
        raise Refused(f"tag tables: {failed}")
    return {"rows_each": [len(r) for r in rows], "warnings": [c for c in checks if c["status"] == "WARN"]}


def own_rows(cur, table: str) -> int:
    """Rows that this transaction inserted or changed."""
    return scalar(cur, f"SELECT count(*) FROM {table} WHERE xmin::text = (txid_current() % (2^32)::bigint)::text")


def expect(name: str, got, want) -> None:
    if got != want:
        raise Refused(f"{name}: {got}, expected {want}")


def load(conn, bundle: dict, run_file: Path | None) -> dict:
    """Everything up to the commit, which the caller does. run_file None = dry run."""
    begun = time.time()
    with conn.cursor() as cur:
        start(cur)
        before = counts(cur)
        buildings, offices = pick_new(cur, bundle)
        ids = [b["canonical_bld_id"] for b in buildings]
        if not ids:
            return {"buildings_inserted": 0, "already_there": len(bundle["buildings"]), "before": before, "after": before}
        new_offices = {o["canonical_arch_id"] for o in offices}
        touched = sorted({a for b in buildings for a in b["architect_canonical_ids"]} - new_offices)
        old = read_offices(cur, touched)
        was = derive(cur, touched)
        # Offices whose stored totals were not those of their buildings even before; the load corrects them too.
        stale = [o["canonical_arch_id"] for o in old
                 if o["building_ids"] != was.get(o["canonical_arch_id"], {}).get("building_ids", [])
                 or o["n_buildings_publishable"] != was.get(o["canonical_arch_id"], {}).get("n_buildings_publishable", 0)]

        kept = {b["canonical_bld_id"]: b for b in buildings}
        insert(cur, TABLES[0], buildings_loader.COLUMNS,
               (buildings_loader._row_tuple(b | kept[b["canonical_bld_id"]])
                for b in read_jsonl(bundle["folder"] / "buildings.jsonl.gz") if b["canonical_bld_id"] in kept))
        inserted_in = round(time.time() - begun)
        pictures = [tuple(images_loader.as_text(r[c]) for c in images_loader.COLUMNS)
                    for r in read_jsonl(bundle["folder"] / "building_images.jsonl.gz") if r["canonical_bld_id"] in kept]
        cur.copy_expert(f"COPY building_images ({', '.join(images_loader.COLUMNS)}) FROM STDIN WITH (FORMAT csv, NULL '')",
                        images_loader.copy_payload(pictures))
        now = derive(cur, touched + sorted(new_offices))
        insert(cur, TABLES[2], offices_loader.COLUMNS,
               [offices_loader._row_tuple(o | now[o["canonical_arch_id"]]
                                          | {"is_recommendable": now[o["canonical_arch_id"]]["n_buildings_publishable"] >= 3})
                for o in offices])
        # The rule of canonical_v2_architects_build; a flag that is set stays set.
        cur.execute("SELECT canonical_arch_id, is_recommendable, "
                    "coalesce(nullif(website, ''), nullif(description, ''), primary_country) IS NOT NULL "
                    "FROM canonical_v2_architects WHERE canonical_arch_id = ANY(%s)", (touched,))
        write_offices(cur, [{"canonical_arch_id": a, **now[a],
                             "is_recommendable": flag or (known and now[a]["n_buildings_publishable"] >= 3)}
                            for a, flag, known in cur.fetchall()])
        cur.execute(tags.SCHEMA_SQL)
        cur.execute("SELECT max(corpus_version) FROM canonical_v2_tag_stats")
        corpus_before = cur.fetchone()[0]
        tag_report = rebuild_tags(cur, bundle["folder"] / "tag_vocabulary_labels.json", CORPUS)

        after = counts(cur)
        publishable = sum(b["is_publishable"] for b in buildings)
        for name, added in ((TABLES[0], len(ids)), (TABLES[1], len(pictures)), (TABLES[2], len(offices)),
                            ("publishable", publishable)):
            expect(f"rows of {name}", after[name], before[name] + added)
        for table, written in zip(TABLES, (len(ids), len(pictures), len(offices) + len(touched))):
            expect(f"rows written in {table}", own_rows(cur, table), written)
        if wrong := differences(cur, buildings, pictures):
            raise Refused(f"rows read back differ: {wrong}")
        report = {"buildings_inserted": len(ids), "already_there": len(bundle["buildings"]) - len(ids),
                  "pictures_inserted": len(pictures), "offices_inserted": len(offices), "offices_updated": len(touched),
                  "offices_with_old_totals_wrong_before": len(stale), "tag_tables": tag_report,
                  "before": before, "after": after, "seconds_buildings": inserted_in, "seconds": round(time.time() - begun)}
        if run_file:
            write_jsonl(run_file, [{"report": report, "buildings": ids, "offices": sorted(new_offices), "stale": stale,
                                    "corpus_before": corpus_before}, *old])
        return report


def differences(cur, buildings: list[dict], pictures: list[tuple]) -> dict:
    """What is not in the database as it is in the bundle."""
    want = {b["canonical_bld_id"]: [b[c] for c in CHECKED] for b in buildings}
    cur.execute(f"SELECT canonical_bld_id, {', '.join(CHECKED)} FROM canonical_v2_buildings WHERE canonical_bld_id = ANY(%s)",
                (list(want),))
    got = {k: v for k, *v in cur.fetchall()}
    cur.execute(images_loader.MD5_SQL.replace("GROUP BY", "WHERE canonical_bld_id = ANY(%s) GROUP BY"), (list(want),))
    same_pictures = cur.fetchone()[0] == images_loader.content_md5(pictures)
    found = {"buildings_missing": len(want.keys() - got.keys()),
             "buildings_different": sum(got[k] != want[k] for k in got), "pictures_different": not same_pictures}
    return {k: v for k, v in found.items() if v}


def check(conn, bundle: dict) -> dict:
    """Read only: is the whole bundle there, and do its offices list their buildings?"""
    with conn.cursor() as cur:
        pictures = [tuple(images_loader.as_text(r[c]) for c in images_loader.COLUMNS)
                    for r in read_jsonl(bundle["folder"] / "building_images.jsonl.gz")]
        wrong = differences(cur, bundle["buildings"], pictures)
        ids = [b["canonical_bld_id"] for b in bundle["buildings"]]
        unlisted = scalar(cur, "SELECT count(*) FROM canonical_v2_buildings b CROSS JOIN unnest(b.architect_canonical_ids) a "
                          "LEFT JOIN canonical_v2_architects o ON o.canonical_arch_id = a "
                          "WHERE b.canonical_bld_id = ANY(%s) AND (o.building_ids @> ARRAY[b.canonical_bld_id]) IS NOT TRUE", (ids,))
        cur.execute("SELECT max(total_n), max(corpus_version) FROM canonical_v2_tag_stats")
        total_n, corpus = cur.fetchone()
        now = counts(cur)
        if unlisted:
            wrong["buildings_not_listed_by_their_office"] = unlisted
        if total_n != now["publishable"]:
            wrong["tag_tables_total"] = total_n
        return {"status": "FAIL" if wrong else "PASS", "wrong": wrong, "counts": now, "corpus_version": corpus}


def undo(conn, run_file: Path, labels: Path) -> dict:
    """Takes out what that load put in and sets its offices back; the caller commits."""
    run, *old = read_jsonl(run_file)
    with conn.cursor() as cur:
        start(cur)
        before = counts(cur)
        cur.execute("SELECT canonical_arch_id FROM canonical_v2_architects WHERE canonical_arch_id = ANY(%s)", (run["offices"],))
        expect("offices of the load", len(cur.fetchall()), len(run["offices"]))
        pictures = scalar(cur, "SELECT count(*) FROM building_images WHERE canonical_bld_id = ANY(%s)", (run["buildings"],))
        cur.execute("DELETE FROM canonical_v2_buildings WHERE canonical_bld_id = ANY(%s)", (run["buildings"],))
        expect("buildings deleted", cur.rowcount, len(run["buildings"]))
        known = [o["canonical_arch_id"] for o in old]
        now = derive(cur, known + run["offices"])
        if later := [a for a in run["offices"] if a in now] + [
                o["canonical_arch_id"] for o in old
                if now.get(o["canonical_arch_id"], {}).get("building_ids", []) != o["building_ids"]
                and o["canonical_arch_id"] not in run["stale"]]:
            raise Refused(f"{len(later)} offices got or lost other buildings since that load, such as {later[:3]}")
        cur.execute("DELETE FROM canonical_v2_architects WHERE canonical_arch_id = ANY(%s)", (run["offices"],))
        write_offices(cur, old)
        tag_report = rebuild_tags(cur, labels, run["corpus_before"] or CORPUS)
        after = counts(cur)
        for name, gone in ((TABLES[0], len(run["buildings"])), (TABLES[1], pictures), (TABLES[2], len(run["offices"]))):
            expect(f"rows of {name}", after[name], before[name] - gone)
        return {"buildings_deleted": len(run["buildings"]), "pictures_deleted": pictures,
                "offices_deleted": len(run["offices"]), "offices_set_back": len(old), "tag_tables": tag_report,
                "before": before, "after": after}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("command", choices=("load", "check", "undo"))
    ap.add_argument("--dir", type=Path, required=True, help="the folder of the load files")
    ap.add_argument("--dsn-env", required=True, help="NAME of the environment variable with the address of the database")
    ap.add_argument("--run", type=Path, help="undo: the run file of that load")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--confirm-db-write", action="store_true")
    a = ap.parse_args(argv)
    if a.apply != a.confirm_db_write:
        ap.error("a write needs both --apply and --confirm-db-write")
    if (a.command == "undo") != bool(a.run):
        ap.error("--run belongs to undo")
    bundle = read_bundle(a.dir) if a.command != "undo" else None
    conn = images_loader.connect(a.dsn_env)
    run_file = None
    try:
        if a.command == "check":
            report = check(conn, bundle)
        elif a.command == "undo":
            report = undo(conn, a.run, a.dir / "tag_vocabulary_labels.json")
        else:
            if a.apply:
                run_file = a.dir / f"run_{datetime.now(timezone.utc):%Y%m%dT%H%M%SZ}.jsonl"
            report = load(conn, bundle, run_file)
        if a.apply and a.command != "check":
            conn.commit()
            with conn.cursor() as cur:
                cur.execute("ANALYZE " + ", ".join(TABLES))
            conn.commit()
        else:
            conn.rollback()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()
    report["writes"] = "committed" if a.apply and a.command != "check" else "none (rolled back)"
    if run_file and run_file.exists():
        report["run_file"] = str(run_file)
    print(json.dumps(report, indent=1, ensure_ascii=False))
    return 1 if report.get("status") == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
