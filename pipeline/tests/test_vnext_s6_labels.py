"""S6 labels: what is filled, what stays empty, the independent checker, and the loader's reading of the folder."""
import copy
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import vnext_building_images_apply as loader  # noqa: E402
import vnext_s6_labels as s6  # noqa: E402
import vnext_s6_labels_validate as check  # noqa: E402

PHOTO = {"in_scope": True, "reject_reason": "none", "medium": "photograph", "spatial_context": "exterior", "framing_scale": "overall",
         "camera_angle": "eye_level", "project_state": "visibly_finished", "project_legibility": "high", "drawing_kind": "not_applicable"}
NOT_A_VIEW = dict.fromkeys(("spatial_context", "framing_scale", "camera_angle", "project_state"), "not_applicable")
DRAWING = PHOTO | NOT_A_VIEW | {"medium": "drawing", "drawing_kind": "plan"}
OUT = PHOTO | NOT_A_VIEW | {"in_scope": False, "project_legibility": "none", "reject_reason": "people_or_event"}


def old_row(n):
    return {"canonical_bld_id": "bld_1", "image_asset_id": f"a{n}", "url": f"https://x/{n}.jpg", "sort_order": n, "semantic_type": [],
            "is_cover_default": False, "cover_slot": [], "projection_version": "vnext-s6-lite-v1",
            **dict.fromkeys((*check.LABELS, "engine", "engine_version")), "provenance": {"group_ids": [f"g{n}"]}, "record_sha256": "x"}


def cover(tier=1, **picks):
    return {s: {"slot": s, "selected_image_asset_id": picks.get(s), "default_tier": tier if s == "default" and picks.get(s) else None}
            for s in ("default", *s6.SLOTS)}


def fill(labels, cov=None, n=0, status="ok"):
    return s6.fill(old_row(n), {"status": status, "labels": labels, "engine": "probe", "engine_version": "1"}, cov or cover())


def problems(labels, cov, row, status="ok"):
    return check.check_row(row, old_row(row["sort_order"]), (status, labels, False)) + check.check_covers([row], cov)


@pytest.mark.parametrize("labels, types, empty", [
    (PHOTO, ["exterior_overall"], {"drawing_kind"}),
    (PHOTO | {"camera_angle": "aerial_oblique", "project_state": "construction_visible"},
     ["exterior_overall", "aerial", "construction_archive"], {"drawing_kind"}),
    (DRAWING, ["drawing"], set(NOT_A_VIEW)),
    (PHOTO | {"medium": "rendering", "drawing_kind": "perspective", "project_state": "not_applicable"},
     ["exterior_overall", "rendering"], {"project_state"}),
])
def test_labels_fill_the_columns_of_their_medium(labels, types, empty):
    row = fill(labels)
    assert row["semantic_type"] == types and {c for c in check.LABELS if row[c] is None} == empty
    assert problems(labels, cover(), row) == []


@pytest.mark.parametrize("labels, status, why", [
    (None, "failed", "failed"), (OUT, "ok", "out_of_scope"),
    (PHOTO | NOT_A_VIEW | {"medium": "mixed"}, "ok", "no_semantic_type"),
])
def test_what_the_table_cannot_hold_stays_empty_with_a_reason(labels, status, why):
    row = fill(labels, status=status)
    assert row["provenance"]["label_status"] == why and row["medium"] is None and row["engine"] is None
    assert problems(labels, cover(), row, status) == []


def test_one_picture_can_serve_several_slots():
    aerial = PHOTO | {"camera_angle": "aerial_oblique"}
    cov = cover(2, default="a0", exterior="a0", aerial="a0")
    row = fill(aerial, cov)
    assert row["cover_slot"] == ["exterior", "aerial"] and row["is_cover_default"]
    assert problems(aerial, cov, row) == []


@pytest.mark.parametrize("tier, labels", [(4, PHOTO | {"medium": "rendering", "drawing_kind": "perspective", "project_state": "not_applicable"}),
                                          (6, DRAWING), (1, DRAWING)])
def test_a_default_that_is_no_photograph_is_not_flagged(tier, labels):
    cov = cover(tier, default="a0")
    row = fill(labels, cov)
    assert not row["is_cover_default"] and row["provenance"]["default_tier"] == tier
    assert problems(labels, cov, row) == []


@pytest.mark.parametrize("change, name", [
    ({"url": "https://x/other.jpg"}, "picture_changed"), ({"medium": "drawing"}, "labels"), ({"semantic_type": []}, "semantic_type"),
    ({"cover_slot": []}, "cover_exterior"), ({"is_cover_default": False}, "cover_default"), ({"engine": None}, "engine"),
    ({"provenance": {"label_status": "ok"}}, "provenance_changed"),
])
def test_the_checker_sees_damage(change, name):
    cov = cover(default="a0", exterior="a0")
    assert name in problems(PHOTO, cov, copy.deepcopy(fill(PHOTO, cov)) | change)


def folder(tmp_path, rows):
    data = "".join(json.dumps(r) + "\n" for r in rows).encode()
    (tmp_path / "building_images.jsonl").write_bytes(data)
    manifest = {"output": {"path": "building_images.jsonl", "sha256": hashlib.sha256(data).hexdigest()}, "ordered_rowset_sha256": "r",
                "input_pins": {"ddl_v1_1": {"sha256": loader._sha_file(loader.DEFAULT_DDL)}}, "row_counts": {"building_images": len(rows)}}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    validation = {"status": "PASS", "passed": True, "failed_check_names": [], "ordered_rowset_sha256": "r",
                  "manifest_sha256": loader._sha_file(tmp_path / "manifest.json")}
    (tmp_path / "validation.json").write_text(json.dumps(validation))
    return tmp_path / "manifest.json", tmp_path / "validation.json", loader.DEFAULT_DDL


def test_the_loader_reads_the_folder_from_anywhere_and_refuses_a_changed_file(tmp_path):
    paths = folder(tmp_path, [fill(PHOTO, cover(default="a0", exterior="a0")), fill(OUT, n=1)])
    pre = loader.preflight(*paths)
    first, second = (dict(zip(loader.COLUMNS, r)) for r in pre["rows"])
    assert (first["semantic_type"], first["cover_slot"], first["is_cover_default"]) == ("{exterior_overall}", "{exterior}", "true")
    assert (second["semantic_type"], second["medium"], second["is_cover_default"]) == ("{}", None, "false")
    assert loader.copy_payload(pre["rows"][1:]).getvalue().startswith("bld_1,a1,https://x/1.jpg,1,{},,,")
    with open(tmp_path / "building_images.jsonl", "ab") as f:
        f.write(b"\n")
    with pytest.raises(loader.ApplyRefused, match="artifact sha"):
        loader.preflight(*paths)
