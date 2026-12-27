#!/usr/bin/env python3
"""vNext S6: fill the classification and cover columns of building_images from the finished S3 and S4 results.

    python tools/vnext_s6_labels.py --gallery <vnext_s6_lite_building_images_v1.jsonl> --s3 <data/s3_full_v1>
                                    --covers <S4 folder> --out <new folder>

Same rows, ids, urls and order as the S6-lite artifact that is live since 2026-10-26; only the empty columns are
filled, so the release adds, moves and removes no picture and leaves canonical_v2_buildings alone. No network, model
or database call. Writes building_images.jsonl and manifest.json, the pair tools/vnext_building_images_apply.py loads
after tools/vnext_s6_labels_validate.py has passed it.

docs/vnext/BUILDING_IMAGES_DDL_v1_1.sql allows a classified row only with a semantic type, and a photo cover only on a
photograph. What does not fit stays as it is today, and the row's provenance says why:
- label_status `failed`, `out_of_scope` or `no_semantic_type`: the row stays unclassified.
- a building's default of tier 4-6 (rendering, model, drawing) is not flagged; the app keeps using display_cover_url.
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT, ROOT / "tools"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from canonical.vnext_s6_lite_projection import (canonical_json, ordered_rowset_sha256, serving_line,  # noqa: E402
                                                sha256_file, sha256_text)

PROJECTION_VERSION = "vnext-s6-labels-v1"
DDL = ROOT / "docs/vnext/BUILDING_IMAGES_DDL_v1_1.sql"
LOCAL_ENGINE_VERSION = "vnext-s3-full-local-v1"
AXES = ("spatial_context", "framing_scale", "camera_angle", "drawing_kind", "project_state")
SLOTS = ("exterior", "interior", "drawing", "aerial", "detail")


def classify(result: dict) -> tuple[str, dict]:
    """(label_status, columns to fill) of one S3 result."""
    from vnext_s3_codex_engine import derived_types
    if result["status"] != "ok":
        return "failed", {}
    lab = result["labels"]
    if not lab["in_scope"]:
        return "out_of_scope", {}
    if not (types := derived_types(lab)):
        return "no_semantic_type", {}
    return "ok", {"semantic_type": types, "medium": lab["medium"], "project_legibility": lab["project_legibility"],
                  **{a: None if lab[a] == "not_applicable" else lab[a] for a in AXES},
                  "engine": result["engine"], "engine_version": result["engine_version"]}


def fill(row: dict, result: dict, cover: dict) -> dict:
    """cover: {slot: S4 row} of the building."""
    status, columns = classify(result)
    row = row | columns | {"projection_version": PROJECTION_VERSION}
    asset, notes = row["image_asset_id"], {"label_status": status}
    if status == "out_of_scope":
        notes["reject_reason"] = result["labels"]["reject_reason"]
    row["cover_slot"] = [s for s in SLOTS if cover[s]["selected_image_asset_id"] == asset]
    if cover["default"]["selected_image_asset_id"] == asset:
        notes["default_tier"] = cover["default"]["default_tier"]
        row["is_cover_default"] = row["medium"] == "photograph" and notes["default_tier"] <= 3
    row["provenance"] = row["provenance"] | notes
    del row["record_sha256"]
    return row | {"record_sha256": sha256_text(canonical_json(row))}


def s3_results(s3: Path) -> dict[tuple[str, str], dict]:
    """{(building, image): status, labels, engine}: the codex label where there is one, else the local one."""
    import vnext_s3_full_codex as codex
    import vnext_s3_full_local as local
    codex_labels = {k: r for k, r in codex.load_codex_latest(s3 / "codex", s3 / "full")[0].items() if r["status"] == "ok"}
    latest = local.latest_parts(s3 / "full")
    out = {}
    for line in local.read_jsonl_tolerant(s3 / "full/checkpoint.jsonl"):
        name = f"parts/preds_{line['part']:06d}.jsonl"
        if sha256_file(s3 / "full" / name) != line["files"][name]:
            raise ValueError(f"{name} is not the file recorded in the S3 checkpoint")
        with open(s3 / "full" / name, encoding="utf-8") as f:
            for r in map(json.loads, f):
                b = r["canonical_bld_id"]
                if latest.get(b) != line["part"]:
                    continue
                c = codex_labels.get((b, r["img_idx"]))
                out[b, r["image_asset_id"]] = (
                    {k: c[k] for k in ("status", "labels", "engine", "engine_version")} if c else
                    {"status": r["status"], "labels": r.get("labels"), "engine": r.get("engine"),
                     "engine_version": LOCAL_ENGINE_VERSION})
    return out


def jsonl(path: Path):
    with open(path, encoding="utf-8") as f:
        yield from map(json.loads, f)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--gallery", type=Path, required=True)
    ap.add_argument("--s3", type=Path, required=True)
    ap.add_argument("--covers", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    inputs = {"ddl_v1_1": DDL, "gallery": a.gallery, "s4_covers": a.covers / "covers.jsonl",
              "s3_checkpoint": a.s3 / "full/checkpoint.jsonl",
              **{f"s3_{p.parent.name}_{p.stem}": p for k in ("labels", "covers") for p in sorted((a.s3 / "codex" / k).glob("part-*.jsonl"))}}
    pins = {k: {"path": p.name, "sha256": sha256_file(p)} for k, p in inputs.items()}
    s4 = json.loads((a.covers / "manifest.json").read_text(encoding="utf-8"))
    if s4["limit_parts"] is not None or s4["outputs"]["covers.jsonl"] != pins["s4_covers"]["sha256"]:
        raise ValueError("the S4 folder is a smoke run or was changed after it was built")
    covers: dict[str, dict] = {}
    for r in jsonl(a.covers / "covers.jsonl"):
        covers.setdefault(r["canonical_bld_id"], {})[r["slot"]] = r
    results = s3_results(a.s3)
    a.out.mkdir(parents=True)
    count, lines, buildings, path = Counter(), [], set(), a.out / "building_images.jsonl"
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for old in jsonl(a.gallery):
            row = fill(old, results.pop((old["canonical_bld_id"], old["image_asset_id"])), covers[old["canonical_bld_id"]])
            f.write(canonical_json(row) + "\n")
            lines.append(serving_line(row))
            buildings.add(row["canonical_bld_id"])
            notes = row["provenance"]
            count.update([f"label {notes['label_status']}", f"medium {row['medium']}", *(f"cover {s}" for s in row["cover_slot"])])
            if "default_tier" in notes:
                count[f"default tier {notes['default_tier']} {'flagged' if row['is_cover_default'] else 'not flagged'}"] += 1
    if results:
        raise ValueError(f"{len(results)} S3 results have no gallery row")
    manifest = {
        "manifest_kind": "vnext_building_images", "projection_version": PROJECTION_VERSION,
        "run_id": "vnx_s6labels_" + sha256_text(canonical_json(pins))[:24], "tool_sha256": sha256_file(Path(__file__)),
        "s4_version": s4["version"], "input_pins": pins,
        "output": {"path": path.name, "sha256": sha256_file(path), "size_bytes": path.stat().st_size},
        "row_counts": {"building_images": len(lines), "buildings_with_images": len(buildings)},
        "ordered_rowset_sha256": ordered_rowset_sha256(lines), "counts": dict(sorted(count.items()))}
    (a.out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps({k: manifest[k] for k in ("output", "row_counts", "counts")}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
