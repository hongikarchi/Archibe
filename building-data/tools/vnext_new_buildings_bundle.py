#!/usr/bin/env python3
"""Make the load files of the new buildings (#541) for the tables that the app reads today.

    python tools/vnext_new_buildings_bundle.py --data <raw data folder>

Reads <data>/new_buildings_v1 (pictures, covers, texts), the curated Architizer database and the legacy snapshot;
writes only <data>/new_buildings_v1/load:
    buildings.jsonl.gz        rows of canonical_v2_buildings, all publishable
    building_images.jsonl.gz  rows of building_images
    offices.jsonl             offices that canonical_v2_architects does not have yet
    ids.jsonl                 the new id of every new building and office; a rerun must give the same ids
    left_out.jsonl            every building that is not in buildings.jsonl.gz, with its reasons
    tag_vocabulary_labels.json, manifest.json
No database and no network, except that the first run downloads the embedding model. Load them with
tools/vnext_new_buildings_load.py. Rules and measurements: .claude/ops/jobs/20270102_new_buildings_load.md.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
import shutil
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from canonical.vnext_country_norm import classify_country  # noqa: E402
from tools.canonical_v2_architects_build import _aggregate_buildings, _clean_social_url  # noqa: E402
from tools.canonical_v2_c15_make_web_polish import (  # noqa: E402
    _is_generic_exact_name, _is_suspicious_city, _strip_str, _year_kind)
from tools.canonical_v2_upload_validator import map_row, validate_rows  # noqa: E402
from tools.embed_strict import make_embedding_text  # noqa: E402
from tools.vnext_new_buildings import latest_rows, read_only, sha256_file, with_retried  # noqa: E402
from tools.vnext_source_talk import usable_description  # noqa: E402

VERSION = "vnext-new-buildings-load-v1"
MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
# The old registry counts on from about 040000 and is not on every computer, so the new ids take a range of their
# own. Six digits: the app's URLs accept nothing else (backend/apps/recommendation/urls.py).
ID_BASE = 100_000
# Interior design, lists of sample houses and adverts for renderings instead of buildings: these offices wait for the
# user's decision (#541, job note).
WAITING_OFFICES = {
    "luxury-antonovich-design",
    "cong-ty-kien-truc-xay-dung-neohouse", "nehouse",  # NEOHouse, two accounts
    "yantram-interior-design-firms-1",
    "jmsd"}  # JS Engineering - Architectural Visualization Company
SLOTS = ("exterior", "interior", "drawing", "aerial", "detail")
OUTPUTS = ("buildings.jsonl.gz", "building_images.jsonl.gz", "offices.jsonl", "ids.jsonl", "left_out.jsonl",
           "tag_vocabulary_labels.json")


def read_jsonl(path: Path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as f:
        yield from map(json.loads, f)


def write_jsonl(path: Path, rows) -> int:
    """Same rows, same bytes (gzip without a time or a name)."""
    n = 0
    with open(path, "wb") as raw:
        packed = gzip.GzipFile("", "wb", 6, raw, 0) if path.suffix == ".gz" else raw
        with io.TextIOWrapper(packed, encoding="utf-8", newline="\n") as f:
            for n, row in enumerate(rows, 1):
                f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    return n


def building_id(vnx_id: str) -> str:
    n = int(vnx_id.removeprefix("vnx_bld_"))
    if not 0 < n < 1_000_000 - ID_BASE:
        raise ValueError(f"{vnx_id} does not fit in six digits")
    return f"bld_{ID_BASE + n}"


def is_region(part: str) -> bool:
    """A state or a province, not a city: "CA", "Q.R.", "Son.", "Kanagawa Prefecture"."""
    return (part.isupper() and sum(map(str.isalpha, part)) <= 4) or bool(
        re.search(r"\.$| (County|Province|Prefecture|District|Region|Governorate)$", part))


def country_city(address: str | None, known_cities: dict[str, dict[str, str]]) -> tuple[str | None, str | None]:
    """"City, Country" or a whole street address -> (country, city). None where the address does not say it."""
    parts = [p.strip() for p in (address or "").split(",") if p.strip()]
    country = None
    for n in (1, 2):  # two: "Korea, Republic of"
        name = ", ".join(parts[-n:]).removeprefix("The ")
        found = classify_country(name)
        # An American address ends in "United States", so a last part "Georgia" is the country.
        country = "Georgia" if name == "Georgia" else found.canonical if found.status == "known" else None
        if country:
            parts = parts[:-n]
            break
    if not country:
        return None, None
    if len(parts) > 1 and country == "United States":  # ..., city, (county,) state
        parts = parts[:-1]
    elif len(parts) > 1:
        known = known_cities.get(country, {})
        parts = [known[p.casefold()] for p in parts if p.casefold() in known]
    city = next((p for p in reversed(parts) if not is_region(p)), None)
    if city and (_is_suspicious_city(city) or not re.search(r"[^\W\d_]", city)):
        city = None
    return country, city


def office_name(raw: str | None) -> str | None:
    return _strip_str((raw or "").removesuffix("- Architizer"))[0] or None


def present_offices(snapshot: list[dict], firm_of: dict[str, str]) -> dict[str, tuple[str, str]]:
    """{Architizer firm slug: (office id, office name)}, from the buildings in the app that have one office."""
    seen: dict[str, Counter] = defaultdict(Counter)
    for b in snapshot:
        if len(b["architect_canonical_ids"]) == len(b["architect_names"]) == 1:
            for slug in {firm_of[p] for p in b["architizer"] if p in firm_of}:
                seen[slug][b["architect_canonical_ids"][0], b["architect_names"][0]] += 1
    return {slug: min(c, key=lambda k: (-c[k], k)) for slug, c in seen.items()}


def picture_key(url: str | None) -> str | None:
    """The picture without its host and size: the snapshot still has Architizer's closed host."""
    return re.sub(r"^https?://[^/]+/", "", url).split("?")[0] if url else None


def load_snapshot(path: Path) -> list[dict]:
    """What is needed of the rows that are in the app."""
    return [{"id": b["canonical_bld_id"], "architizer": [str(p) for p in b["source_refs"].get("architizer", [])],
             "cover": picture_key(b["display_cover_url"]), "city": b["location_city"], "country": b["location_country"],
             **{k: b[k] for k in ("name", "architect_canonical_ids", "architect_names")}} for b in read_jsonl(path)]


def name_key(name: str) -> str:
    return " ".join(name.casefold().split())


def one_per_pair(candidates: dict[str, tuple], pairs: dict[str, set[str]]) -> dict[str, str]:
    """{building that stays out: the one that goes in}. candidates: {id: sort key, best first}."""
    kept, out = set(), {}
    for b in sorted(candidates, key=lambda b: (candidates[b], b)):
        twin = next((t for t in sorted(pairs.get(b, ())) if t in kept), None)
        if twin:
            out[b] = twin
        else:
            kept.add(b)
    return out


def typology(categories: list[str], name: str, program: str, crosswalk: dict) -> dict:
    """typology_* and architectural_elements, by the rules of build_completeness_c11_taxonomy."""
    from core import vocab
    from tools.build_completeness_c11_taxonomy import _DEMOTE_TAGS, _name_fallback, _pick_primary, _program_fallback
    terms = [t for c in categories if c not in _DEMOTE_TAGS["architizer"] for t in crosswalk.get(c) or []]
    count = Counter(t for t in terms if t in vocab.TYPOLOGY)
    if count:
        tags, primary, source = sorted(count), _pick_primary(count), "source_tags"
    else:
        by_name, by_program = _name_fallback(name), _program_fallback(program)
        primary, source = (by_name, "name") if by_name else (by_program, "program") if by_program else (None, None)
        tags = [primary] if primary else []
    return {"typology_tags": tags, "typology_primary": primary, "typology_primary_source": source,
            "architectural_elements": sorted({t for t in terms if t in vocab.ARCHITECTURAL_ELEMENT})}


def picture_rows(bld: str, preds: list[dict], cover_asset: str, project: str) -> tuple[list[dict], dict, list[dict]]:
    """(all_images, covers_by_type, building_images rows) from the picture classes; the cover comes first."""
    from vnext_s4_covers import ladder_tier, slot_row
    from vnext_s6_labels import AXES, LOCAL_ENGINE_VERSION, classify
    ok = {}
    for r in sorted((r for r in preds if r["status"] == "ok"),
                    key=lambda r: (r["image_asset_id"] != cover_asset, r["sort_order"])):
        ok.setdefault(r["image_asset_id"], r | {"label_engine": "local"})
    ok = list(ok.values())
    url = {r["image_asset_id"]: r["url"] for r in ok}
    slots = {s: slot_row(s, ok, {})["selected_image_asset_id"] for s in SLOTS}
    images, rows, clusters = [], [], {}
    for n, r in enumerate(ok):
        asset, (_, columns) = r["image_asset_id"], classify(r | {"engine_version": LOCAL_ENGINE_VERSION})
        medium = columns.get("medium")
        images.append({"url": r["url"], "source": "architizer", "source_id": project, "rank": 0, "image_order": n,
                       "kind": "cover" if asset == cover_asset else "drawing" if medium == "drawing" else "gallery",
                       "type": None, "w": None, "h": None, "bytes": None, "phash": None,
                       "phash_cluster_id": clusters.setdefault(r["phash"] or asset, len(clusters))})
        rows.append({
            "canonical_bld_id": bld, "image_asset_id": asset, "url": r["url"], "sort_order": n, "semantic_type": [],
            **dict.fromkeys(("medium", *AXES, "project_legibility", "engine", "engine_version")), **columns,
            "is_cover_default": asset == cover_asset and medium == "photograph"
            and (ladder_tier(r["labels"]) or 9) <= 3,
            "cover_slot": [s for s in SLOTS if slots[s] == asset], "projection_version": VERSION})
    return images, {s: url.get(a) for s, a in slots.items()}, rows


def office_row(arch_id: str, firm: dict, buildings: list[dict], known_cities: dict) -> dict:
    """A new office in the shape of canonical_v2_architects_build; the loader works its totals out again."""
    agg = _aggregate_buildings(buildings)
    places = [dict(zip(("country", "city"), country_city(a, known_cities))) | {"address": a, "is_hq": None}
              for a in json.loads(firm["office_locations_raw_json"] or "[]") if isinstance(a, str) and a.strip()]
    country = Counter(b["location_country"] for b in buildings).most_common(1)[0][0]
    cities = Counter(b["location_city"] for b in buildings if b["location_country"] == country and b["location_city"])
    social = {k: u for k, v in json.loads(firm["social_links_raw_json"] or "{}").items() if (u := _clean_social_url(v))}
    slug, about = firm["source_firm_slug"], firm["description"]
    return {"canonical_arch_id": arch_id, "canonical_name": buildings[0]["architect_names"][0],
            "name_alts": sorted({b["architect_names"][0] for b in buildings} | {b["architects_text"] for b in buildings}),
            "description": about, "primary_country": country,
            "primary_city": cities.most_common(1)[0][0] if cities else None, "office_locations": places,
            "website": None, "email": None, "phone": None, "social_links": social, **agg,
            "source_refs": {"architizer": [slug]}, "source_urls": {"architizer": f"https://architizer.com/firms/{slug}/"},
            "source_descriptions": {"architizer": about} if about else {}, "n_sources": 1, "confidence_tier": "T3",
            "logo_url": None, "is_recommendable": agg["n_buildings_publishable"] >= 3}


def embed(texts: list[str], cache: Path) -> list[list[float]]:
    """Vectors as tools/embed_strict.py makes them (not normalised); the cache lets a rerun do only the new texts."""
    import numpy as np
    known = {}
    if cache.exists():
        with np.load(cache) as z:
            known = dict(zip(z["key"].tolist(), z["vector"]))
    keys = [hashlib.sha256(t.encode("utf-8")).hexdigest() for t in texts]
    todo = {k: t for k, t in zip(keys, texts) if k not in known}
    if todo:
        from sentence_transformers import SentenceTransformer
        known.update(zip(todo, SentenceTransformer(MODEL).encode(list(todo.values()), batch_size=64,
                                                                 show_progress_bar=False)))
        np.savez(cache, key=np.array(list(known)), vector=np.stack(list(known.values())).astype("float32"))
    return [[round(float(x), 8) for x in known[k]] for k in keys]


def read_sources(db: sqlite3.Connection) -> tuple[dict[str, dict], dict[str, dict], dict[str, str]]:
    """({building: its main project + all project ids and categories}, {firm slug: firm}, {project id: firm slug})"""
    db.row_factory = sqlite3.Row
    projects: dict[str, dict] = {}
    for r in db.execute(
            "SELECT b.building_id, b.completion_year, m.source_project_id, p.source_url, p.location_full, "
            "p.source_firm_slug, p.source_firm_name, p.categories_raw_json FROM buildings b "
            "JOIN building_projects m ON m.building_id = b.building_id "
            "JOIN source_projects p ON p.source_project_id = m.source_project_id "
            "ORDER BY b.building_id, m.source_project_id <> b.primary_project_id, m.source_project_id"):
        b = projects.setdefault(r["building_id"], dict(r) | {"refs": [], "urls": [], "categories": set()})
        b["refs"].append(str(r["source_project_id"]))
        b["urls"].append(r["source_url"])
        b["categories"].update(c.strip() for c in json.loads(r["categories_raw_json"] or "[]") if c.strip())
    return (projects, {r["source_firm_slug"]: dict(r) for r in db.execute("SELECT * FROM source_firms")},
            {str(p): s for p, s in db.execute("SELECT source_project_id, source_firm_slug FROM source_projects") if s})


def fixed_reasons(cover: dict, project: dict | None, country: str | None, described: bool, same_name: bool,
                  app_covers: set) -> list[str]:
    """Why a building stays out, apart from the text analysis and its twins among the new ones."""
    same = set(cover["possible_same_as"].values())
    checks = {
        "office_waits_for_a_decision": bool(project) and project["source_firm_slug"] in WAITING_OFFICES,
        "possible_double_of_a_building_in_the_app": "in_app" in same,
        "possible_double_waiting_for_a_decision": "other" in same,
        "same_name_and_office_as_a_building_in_the_app": same_name,
        "same_cover_as_a_building_in_the_app": picture_key(cover["cover_url"]) in app_covers,
        "missing_all_images": not cover["pictures_ok"],
        "missing_display_cover_url": bool(cover["pictures_ok"]) and not cover["cover_url"],
        "missing_description": not described,
        "missing_country": not country,
        "missing_office": not (project and project["source_firm_slug"]),
        "seo_or_generic_title": bool(_is_generic_exact_name(cover["name"]))}
    return [r for r, hit in checks.items() if hit]


def twins(covers: dict[str, dict], free: list[str]) -> dict[str, str]:
    """{building that stays out: the one that is loaded}: possible doubles among the new ones, or the same cover.
    Whether a text is ready plays no part, so a later run chooses the same building."""
    pairs: dict[str, set] = defaultdict(set)
    by_cover = defaultdict(set)
    for v in free:
        for t, where in covers[v]["possible_same_as"].items():
            if where == "new":
                pairs[v].add(t)
                pairs[t].add(v)
        by_cover[picture_key(covers[v]["cover_url"])].add(v)
    for group in by_cover.values():
        for v in group:
            pairs[v] |= group - {v}
    return one_per_pair({v: (-covers[v]["pictures_ok"],) for v in free}, pairs)


def give_ids(covers: dict, project_of: dict, in_app: dict, snapshot: list[dict]) -> tuple[list[dict], dict[str, str]]:
    """(rows of ids.jsonl, {firm slug: office id}) for every new building and office, loadable or not."""
    slugs = sorted({p["source_firm_slug"] for p in project_of.values() if p and p["source_firm_slug"]})
    arch_id = {s: in_app[s][0] if s in in_app else f"arch_{ID_BASE + n}" for n, s in enumerate(slugs, 1)}
    ids = [{"canonical_bld_id": building_id(v), "vnx_id": v, "source": covers[v]["source"],
            "source_building_id": covers[v]["source_building_id"]} for v in sorted(covers)]
    ids += [{"canonical_arch_id": arch_id[s], "source": "architizer", "firm_slug": s, "in_app": s in in_app} for s in slugs]
    taken = {b["id"] for b in snapshot} | {a for b in snapshot for a in b["architect_canonical_ids"]}
    if clash := taken & {i.get("canonical_bld_id") or i["canonical_arch_id"] for i in ids if not i.get("in_app")}:
        raise ValueError(f"{len(clash)} new ids are in use already")
    return ids, arch_id


def build(data: Path, new: Path, out: Path) -> dict:
    import vnext_s3_full_local as engine
    snapshot = load_snapshot(data / "canonical/legacy_neon_snapshot_2026q3.jsonl")
    projects, firms, firm_of = read_sources(read_only(data / "curated/architizer_curated_v2_0.db"))
    crosswalk = json.loads((ROOT / "canonical/typology_crosswalk.json").read_text(encoding="utf-8"))["architizer"]
    covers = {c["vnx_id"]: c for c in read_jsonl(new / "results/covers.jsonl")}
    described = {e["cid"] for e in read_jsonl(new / "text_full/entries.jsonl")}
    texts = {t["vnx_id"]: t for t in read_jsonl(new / "text_full/texts.jsonl")}
    known_cities: dict[str, dict] = defaultdict(dict)
    for b in snapshot:
        if b["country"] and b["city"]:
            known_cities[b["country"]].setdefault(b["city"].casefold(), b["city"])

    project_of = {v: projects.get(c["source_building_id"]) for v, c in covers.items()}
    in_app = present_offices(snapshot, firm_of)
    ids, arch_id = give_ids(covers, project_of, in_app, snapshot)
    if (out / "ids.jsonl").exists() and list(read_jsonl(out / "ids.jsonl")) != ids:
        raise ValueError("ids.jsonl holds other ids than this run gives; find out why before anything is loaded")

    place = {v: country_city(p and p["location_full"], known_cities) for v, p in project_of.items()}
    app_covers = {b["cover"] for b in snapshot if b["cover"]}
    app_names = {(name_key(b["name"]), a) for b in snapshot for a in b["architect_canonical_ids"]}
    reasons = {}
    for v, c in covers.items():
        office = arch_id.get((project_of[v] or {}).get("source_firm_slug"))
        reasons[v] = fixed_reasons(c, project_of[v], place[v][0], v in described,
                                   (name_key(c["name"]), office) in app_names, app_covers)
    twin = twins(covers, [v for v in covers if not reasons[v]])
    for v in twin:
        reasons[v].append("double_of_another_new_building")
    for v in described - set(texts):
        reasons[v].append("text_not_ready")
    description = {v: usable_description(t["visual_description"]) for v, t in texts.items()}
    for v in texts:
        if not description[v]:
            reasons[v].append("description_only_about_its_source")

    retry = new / "pictures_retry"
    retried = {r["img_idx"]: r for _, rows, _, _ in latest_rows(engine, retry) for r in rows} if retry.exists() else {}
    buildings, image_rows = [], []
    for v, preds, rank, _ in latest_rows(engine, new / "pictures"):
        if reasons[v]:
            continue
        bld, c, p, t = building_id(v), covers[v], project_of[v], texts[v]
        preds, _ = with_retried(engine, preds, rank, retried)
        images, by_type, rows = picture_rows(bld, preds, c["cover_image_asset_id"], p["refs"][0])
        clusters: dict[str, dict] = {}
        for i in images:
            clusters.setdefault(str(i["phash_cluster_id"]), i)
        slug, name, year = p["source_firm_slug"], _strip_str(c["name"])[0], p["completion_year"]
        firm_name = office_name(firms.get(slug, {}).get("source_name"))
        by_line = office_name(p["source_firm_name"]) or firm_name or slug
        row = map_row({
            "canonical_bld_id": bld, "name": name, "names_alts": [name],
            "location_country": place[v][0], "location_city": place[v][1],
            "project_year": year, "year_kind": _year_kind(year),
            "architect_canonical_ids": [arch_id[slug]],
            "architect_names": [in_app[slug][1] if slug in in_app else firm_name or by_line], "architects_text": by_line,
            **{k: t[k] for k in ("program", "style", "color_tone", "atmosphere", "material_visual")},
            "visual_description": description[v],
            **typology(sorted(p["categories"]), name, t["program"], crosswalk),
            "covers_by_type": by_type, "all_images": images, "best_image_per_cluster": clusters,
            "cover_image_url_default": c["cover_url"], "display_cover_url": c["cover_url"],
            "source_refs": {"architizer": p["refs"]}, "source_urls": {"architizer": p["urls"]},
            "source_categories": {"architizer": sorted(p["categories"])} if p["categories"] else {},
            "identity_source": "architizer", "confidence_tier": "T3", "n_sources": 1, "is_publishable": True,
            "needs_image_derived_backfill": True})  # the picture description (D-2) was never made for these
        if row["is_publishable"]:
            buildings.append(row)
            image_rows += rows
        else:
            reasons[v] += row["publishability_reasons"]
    buildings.sort(key=lambda b: b["canonical_bld_id"])
    image_rows.sort(key=lambda r: (r["canonical_bld_id"], r["sort_order"]))
    for b, vector in zip(buildings, embed([make_embedding_text(b) for b in buildings], out / "embeddings_cache.npz")):
        b["embedding"] = vector

    checked = validate_rows(buildings)
    if checked["status"] != "PASS":
        raise ValueError(f"the rows do not pass: {checked['failures']}")
    if len(buildings) + sum(map(bool, reasons.values())) != len(covers):
        raise ValueError("a new building is neither loaded nor left out")
    of_office = defaultdict(list)
    for b in buildings:
        of_office[b["architect_canonical_ids"][0]].append(b)
    no_firm = {"description": None, "office_locations_raw_json": None, "social_links_raw_json": None}
    offices = [office_row(arch_id[s], firms.get(s) or no_firm | {"source_firm_slug": s}, of_office[arch_id[s]], known_cities)
               for s in sorted(arch_id) if s not in in_app and arch_id[s] in of_office]
    loaded = {f"vnx_bld_{int(b['canonical_bld_id'][4:]) - ID_BASE:06d}": b for b in buildings}
    left = [{"vnx_id": v, "canonical_bld_id": building_id(v), "name": covers[v]["name"], "reasons": reasons[v],
             **({"chosen_instead": twin[v]} if v in twin else {}),
             **({"possible_same_as": s} if (s := covers[v]["possible_same_as"]) else {})}
            for v in sorted(covers) if reasons[v]]

    rows = dict(zip(("buildings", "building_images", "offices_new", "ids", "left_out"),
                    (write_jsonl(out / n, r) for n, r in zip(OUTPUTS, (buildings, image_rows, offices, ids, left)))))
    shutil.copyfile(data / "canonical/tag_vocabulary_labels.json", out / OUTPUTS[5])
    manifest = {
        "version": VERSION, "model": MODEL, "rows": rows,
        "summary": {
            "new_buildings": len(covers), "texts_ready": len(texts), "publishable": checked["publishable_rows"],
            "descriptions_without_source_talk": sum(
                b["visual_description"] != texts[v]["visual_description"] for v, b in loaded.items()),
            "offices_already_in_app": len(of_office) - len(offices),
            "left_out_by_reason": dict(Counter(r for v in reasons.values() for r in v).most_common()),
            "left_out_by_first_reason": dict(Counter(v[0] for v in reasons.values() if v).most_common()),
            "cover_tier": dict(sorted(Counter(str(covers[v]["cover_tier"]) for v in covers if not reasons[v]).items())),
            **{f"without_{k}": sum(b[k] is None for b in buildings)
               for k in ("location_city", "project_year", "typology_primary")}},
        "outputs": {n: {"bytes": (out / n).stat().st_size, "sha256": sha256_file(out / n)} for n in OUTPUTS}}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
    return manifest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, required=True, help="the raw data folder; only new_buildings_v1/load is written")
    ap.add_argument("--out", type=Path, help="default: <data>/new_buildings_v1/load")
    a = ap.parse_args(argv)
    new = a.data / "new_buildings_v1"
    out = a.out or new / "load"
    out.mkdir(exist_ok=True)
    print(json.dumps(build(a.data, new, out), indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
