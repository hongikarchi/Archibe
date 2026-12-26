#!/usr/bin/env python3
"""Check an S6 labels folder against the raw S3, S4 and gallery files, without importing the builder.

    python tools/vnext_s6_labels_validate.py --gallery <...building_images_v1.jsonl> --s3 <data/s3_full_v1>
                                             --covers <S4 folder> --out <S6 folder>

Writes validation.json next to the manifest; tools/vnext_building_images_apply.py loads nothing without its PASS.
Exit 1 on any failure.
"""
import argparse
import hashlib
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import zip_longest
from pathlib import Path

COLUMNS = ("canonical_bld_id", "image_asset_id", "url", "sort_order", "semantic_type", "medium", "spatial_context",
           "framing_scale", "camera_angle", "drawing_kind", "project_state", "project_legibility", "is_cover_default",
           "cover_slot", "engine", "engine_version", "projection_version")
KEPT = ("canonical_bld_id", "image_asset_id", "url", "sort_order")
LABELS = ("medium", "spatial_context", "framing_scale", "camera_angle", "drawing_kind", "project_state", "project_legibility")
FILLED = {  # medium: label columns that must hold a value; the others must be empty
    "photograph": {"spatial_context", "framing_scale", "camera_angle", "project_state"},
    "drawing": {"drawing_kind"},
    "rendering": {"spatial_context", "framing_scale", "camera_angle", "drawing_kind"},
    "physical_model": set(),
}
SLOTS = {"exterior": "photograph", "interior": "photograph", "drawing": "drawing", "aerial": "photograph", "detail": "photograph"}


def meaning(lab: dict) -> set[str]:
    """docs/vnext/CONTRACT_GALLERY_SEMANTICS.md, section 6."""
    space, framing, camera = lab["spatial_context"], lab["framing_scale"], lab["camera_angle"]
    return {name for name, holds in {
        "exterior_overall": space == "exterior" and framing == "overall",
        "exterior_context": space == "exterior" and framing == "site_context",
        "interior": space == "interior", "threshold": space == "threshold",
        **{m: lab["medium"] == m for m in ("drawing", "rendering", "physical_model")},
        "aerial": camera in ("aerial_oblique", "aerial_top_down"),
        "detail": framing in ("element_detail", "material_detail"),
        "construction_archive": lab["project_state"] in ("construction_visible", "demolition_visible"),
    }.items() if holds and lab["in_scope"]}


def check_row(row: dict, old: dict, s3: tuple) -> list[str]:
    """s3: (status, labels, from codex)."""
    bad, (status, lab, codex) = [], s3
    if any(row[c] != old[c] for c in KEPT):
        bad.append("picture_changed")
    if any(row["provenance"].get(k) != v for k, v in old["provenance"].items()):
        bad.append("provenance_changed")
    want = meaning(lab) if status == "ok" else set()
    if set(row["semantic_type"]) != want or len(row["semantic_type"]) != len(want):
        bad.append("semantic_type")
    if not want:
        if any(row[c] is not None for c in (*LABELS, "engine", "engine_version")) or row["cover_slot"] or row["is_cover_default"]:
            bad.append("unclassified_row_has_values")
        reason = "failed" if status != "ok" else "no_semantic_type" if lab["in_scope"] else "out_of_scope"
        return bad + ["label_status"] * (row["provenance"]["label_status"] != reason)
    if any(row[c] != (None if lab[c] == "not_applicable" else lab[c]) for c in LABELS):
        bad.append("labels")
    if {c for c in LABELS[1:-1] if row[c] is not None} != FILLED.get(row["medium"]) or row["project_legibility"] not in ("high", "low", "unknown"):
        bad.append("table_rule")
    if not row["engine"] or not row["engine_version"] or ("codex" in row["engine"]) != codex or row["provenance"]["label_status"] != "ok":
        bad.append("engine")
    return bad


def check_covers(rows: list[dict], cover: dict) -> list[str]:
    """Flags and S4 choices must agree in both directions."""
    bad, medium = [], {r["image_asset_id"]: r["medium"] for r in rows}
    for slot, needs in SLOTS.items():
        want = cover[slot]["selected_image_asset_id"]
        if [r["image_asset_id"] for r in rows if slot in r["cover_slot"]] != ([want] if want else []) or (want and medium[want] != needs):
            bad.append(f"cover_{slot}")
    pick, tier = cover["default"]["selected_image_asset_id"], cover["default"]["default_tier"]
    want = [pick] if pick and tier <= 3 and medium[pick] == "photograph" else []
    if [r["image_asset_id"] for r in rows if r["is_cover_default"]] != want:
        bad.append("cover_default")
    return bad


def jsonl(path):
    with open(path, encoding="utf-8") as f:
        yield from map(json.loads, f)


def sha256(path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read_part(job) -> dict:
    path, buildings = job
    return {(r["canonical_bld_id"], r["image_asset_id"]): (r["img_idx"], r["status"], r.get("labels"))
            for r in jsonl(path) if r["canonical_bld_id"] in buildings}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("--gallery", "--s3", "--covers", "--out"):
        ap.add_argument(name, type=Path, required=True)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(argv)
    manifest = json.loads((a.out / "manifest.json").read_text(encoding="utf-8"))
    fails = Counter()
    part_of = {b: line["part"] for line in jsonl(a.s3 / "full/checkpoint.jsonl") for b in line["buildings"]}
    in_part: dict[int, set] = {}
    for b, p in part_of.items():
        in_part.setdefault(p, set()).add(b)
    codex = {}
    for p in sorted((a.s3 / "codex/labels").glob("part-*.jsonl")):
        for r in jsonl(p):
            if r["kind"] == "label" and r["status"] == "ok" and r["local_part"] == part_of[r["canonical_bld_id"]]:
                codex[r["canonical_bld_id"], r["img_idx"]] = r["labels"]
    covers: dict[str, dict] = {}
    for r in jsonl(a.covers / "covers.jsonl"):
        covers.setdefault(r["canonical_bld_id"], {})[r["slot"]] = r

    s3 = {}
    files = {"output": a.out / manifest["output"]["path"], "gallery": a.gallery, "s4_covers": a.covers / "covers.jsonl"}
    with ProcessPoolExecutor(a.workers) as pool:
        hashes = {k: pool.submit(sha256, p) for k, p in files.items()}
        for found in pool.map(read_part, ((a.s3 / f"full/parts/preds_{p:06d}.jsonl", bs) for p, bs in in_part.items())):
            s3.update(found)
        pinned = {"output": manifest["output"], **manifest["input_pins"]}
        for k, h in hashes.items():
            fails["file_hash"] += h.result() != pinned[k]["sha256"]

    rowset, group, n, seen = hashlib.sha256(), [], 0, set()

    def close():
        if group:
            b = group[0]["canonical_bld_id"]
            fails["building_twice"] += b in seen
            seen.add(b)
            fails.update(check_covers(group, covers[b]))
            fails["order"] += [r["sort_order"] for r in group] != list(range(len(group)))
            group.clear()

    for row, old in zip_longest(jsonl(files["output"]), jsonl(a.gallery)):
        if row is None or old is None:
            fails["row_count"] += 1
            break
        if group and group[0]["canonical_bld_id"] != row["canonical_bld_id"]:
            close()
        idx, status, lab = s3.pop((old["canonical_bld_id"], old["image_asset_id"]))
        better = codex.get((old["canonical_bld_id"], idx))
        fails.update(check_row(row, old, (status, better or lab, bool(better))))
        rowset.update(json.dumps({c: row[c] for c in COLUMNS}, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode() + b"\n")
        group.append(row)
        n += 1
    close()
    fails["s3_pictures_missing"] += len(s3)
    fails["row_count"] += n != manifest["row_counts"]["building_images"]
    fails["buildings"] += seen != set(part_of) or len(seen) != manifest["row_counts"]["buildings_with_images"]
    fails["rowset_hash"] += rowset.hexdigest() != manifest["ordered_rowset_sha256"]
    failed = {k: v for k, v in fails.items() if v}
    result = {"status": "FAIL" if failed else "PASS", "passed": not failed, "failed_check_names": sorted(failed), "failures": failed,
              "rows": n, "buildings": len(seen), "manifest_sha256": sha256(a.out / "manifest.json"),
              "ordered_rowset_sha256": rowset.hexdigest(), "validator_sha256": sha256(__file__)}
    (a.out / "validation.json").write_text(json.dumps(result, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps(result))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
