#!/usr/bin/env python3
"""Pictures of the new buildings: classes and default cover on this computer's GPU, no AI service and no database (#541).

    python tools/vnext_new_buildings.py input    --data <raw data folder> --out <new folder>
    python tools/vnext_new_buildings.py pictures --data <raw data folder> --out <same folder> [--limit N] [--detach]
    python tools/vnext_new_buildings.py finish   --out <same folder>

`input` takes every registry building that the app does not have yet (crosswalk `unmatched`) and that is no open
merge candidate. It writes buildings.jsonl, input.jsonl (one row per picture), sample100.txt and order.txt: the
sample first, then a fixed random order, so the runs of 10, 100 and all buildings continue each other.

`pictures` is the engine of tools/vnext_s3_full_local.py, unchanged: same request rate (4 a second), same labels, same
kept copies, same checkpoint. The same command resumes it. It stops by itself when the site blocks, when errors rise
or when the disk fills up. A STOP file in <out>/pictures stops it cleanly; delete the file before resuming.
At the end it fetches the pictures with a passing failure once more, only those, into <out>/pictures_retry.

`finish` writes the results: pictures.jsonl, covers.jsonl and manifest.json in <out>/results. The default cover is the
first of the local COVERS v1.1 rank. A picture the last run would have sent to an AI service carries `low_confidence`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
from collections import Counter, deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (str(ROOT), str(ROOT / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

VERSION = "vnext-new-buildings-v1"
SAMPLE_SEED = "new-buildings-text-v1"
SAMPLE_SIZE = 100
OPEN_MERGES = ("carry_merge_candidate", "carry_defer")
MIN_FREE_GB = 60
WINDOW = 200  # the last N requests the guard looks at
MAX_BLOCKED = 5  # 401/403/429 among them
MAX_FAILED = 50  # any failure among them
BLOCK_CODES = (401, 403, 429)
STOPPED = 3  # exit code of a stop that a restart must not undo
MAX_RESTARTS = 20


def sha256_file(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def write_jsonl(path: Path, rows) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")


def read_only(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path.as_posix()}?mode=ro&immutable=1", uri=True)


# ---------------------------------------------------------------- input
def new_buildings(registry: sqlite3.Connection) -> dict[tuple[str, str], str]:
    """{(source, source_building_id): vnx_id} of the buildings that can be added without a merge decision."""
    new = {v: (s, b) for v, s, b in registry.execute(
        "SELECT r.vnx_id, r.source, r.source_building_id FROM registry r JOIN vnext_crosswalk c USING (vnx_id) "
        "WHERE c.status = 'unmatched' AND r.state = 'active'")}
    for left, right in registry.execute(
            "SELECT left_issued_id, right_issued_id FROM candidate_edges WHERE disposition IN (?, ?)", OPEN_MERGES):
        new.pop(left, None)
        new.pop(right, None)
    return {key: v for v, key in new.items()}


def possible_twins(registry: sqlite3.Connection, curated: sqlite3.Connection,
                   ids: dict[tuple[str, str], str]) -> dict[str, dict[str, str]]:
    """{new building: {building that may be the same one: where that one is}}, from the open pairs inside Architizer.

    Where: `new` (in this set), `in_app` (the app has it already) or `other` (waits for a merge decision)."""
    known = {b: (v, "other" if status == "unmatched" else "in_app") for b, v, status in registry.execute(
        "SELECT r.source_building_id, r.vnx_id, c.status FROM registry r JOIN vnext_crosswalk c USING (vnx_id) "
        "WHERE r.source = 'architizer'")}
    known |= {b: (v, "new") for (source, b), v in ids.items() if source == "architizer"}
    twins: dict[str, dict[str, str]] = {}
    for left, right in curated.execute(
            "SELECT l.building_id, r.building_id FROM duplicate_candidates d "
            "JOIN building_projects l ON l.source_project_id = d.left_project_id "
            "JOIN building_projects r ON r.source_project_id = d.right_project_id "
            "WHERE d.decision_status = 'review' AND l.building_id != r.building_id"):
        if left in known and right in known:
            for (a, where), (b, other) in ((known[left], known[right]), (known[right], known[left])):
                if where == "new":
                    twins.setdefault(a, {})[b] = other
    return twins


def cmd_input(a) -> int:
    from vnext_s3_full_local import order_key
    enrichment = a.data / "enrichment"
    sources = {"registry": enrichment / "vnext_identity_registry_v1.db", "gallery": enrichment / "vnext_gallery_full_v1.db",
               "architizer": a.data / "curated/architizer_curated_v2_0.db"}
    registry = read_only(sources["registry"])
    ids = new_buildings(registry)
    twins = possible_twins(registry, read_only(sources["architizer"]), ids)
    gallery = read_only(sources["gallery"])
    names = {(s, b): n for s, b, n in gallery.execute("SELECT source, source_building_id, name FROM buildings")}
    pictures: dict[str, list[dict]] = {v: [] for v in ids.values()}
    for s, b, order, asset, url, pixel in gallery.execute(
            "SELECT source, source_building_id, sort_order, representative_source_asset_id, serving_url, "
            "representative_pixel_sha256 FROM gallery_groups ORDER BY source, source_building_id, sort_order"):
        if v := ids.get((s, b)):
            pictures[v].append({"canonical_bld_id": v, "image_asset_id": asset, "sort_order": order, "url": url,
                                "provenance": {"representative_pixel_sha256": pixel}})
    a.out.mkdir(parents=True)
    everyone = sorted(pictures)
    sample = random.Random(SAMPLE_SEED).sample(everyone, min(SAMPLE_SIZE, len(everyone)))
    with_pictures = [v for v in everyone if pictures[v]]
    order = [v for v in sample if pictures[v]] + sorted(set(with_pictures) - set(sample), key=order_key)
    source_of = {v: key for key, v in ids.items()}
    write_jsonl(a.out / "buildings.jsonl", (
        {"vnx_id": v, "source": source_of[v][0], "source_building_id": source_of[v][1], "name": names.get(source_of[v]),
         "pictures": len(pictures[v]), "possible_same_as": twins.get(v, {})} for v in everyone))
    write_jsonl(a.out / "input.jsonl", (r for v in everyone for r in pictures[v]))
    for name, rows in (("sample100.txt", sample), ("order.txt", order)):
        (a.out / name).write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")
    counts = {"buildings": len(everyone), "pictures": sum(map(len, pictures.values())),
              "buildings_without_pictures": len(everyone) - len(with_pictures),
              "possible_same_pairs": dict(Counter(where for t in twins.values() for where in t.values()))}
    counts["possible_same_pairs"]["new"] = counts["possible_same_pairs"].get("new", 0) // 2  # seen from both sides
    manifest = {"version": VERSION, "sample_seed": SAMPLE_SEED, "counts": counts,
                "inputs": {p.name: p.stat().st_size for p in sources.values()},
                "outputs": {n: sha256_file(a.out / n) for n in ("buildings.jsonl", "input.jsonl", "sample100.txt",
                                                                "order.txt")}}
    (a.out / "input_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps(counts))
    return 0


# ---------------------------------------------------------------- pictures
class SiteGuard:
    """Watches the last WINDOW requests. When the site blocks or errors rise, `trip` is called once with the reason."""

    def __init__(self, getter, trip):
        self.getter, self.trip, self.reason = getter, trip, None
        self.last: deque[str] = deque(maxlen=WINDOW)
        self.lock = threading.Lock()

    def __call__(self, url: str):
        outcome = "failed"
        try:
            answer = self.getter(url)
            outcome = "ok"
            return answer
        except urllib.error.HTTPError as e:
            if e.code in BLOCK_CODES:
                outcome = "blocked"
            raise
        finally:
            self.note(outcome)

    def note(self, outcome: str) -> None:
        with self.lock:
            self.last.append(outcome)
            seen = Counter(self.last)
            if self.reason:
                return
            if seen["blocked"] >= MAX_BLOCKED:
                self.reason = "site_blocks"
            elif seen["blocked"] + seen["failed"] >= MAX_FAILED:
                self.reason = "errors_rise"
            else:
                return
        self.trip(self.reason)


def refuse(why: str):
    """End without a restart: the reason needs a person."""
    print(f"not started: {why}", file=sys.stderr, flush=True)
    raise SystemExit(STOPPED)


def frozen_inputs(engine, data: Path) -> tuple[dict, dict]:
    """The checks of the engine's own frozen_inputs, with the raw data in another folder than the code."""
    def at(name: str) -> Path:
        return data.parent / name if name.startswith("data/") else ROOT / name
    pre_path = data / "smoke_vnext/wp3_n100_v1/preregistration.json"
    recorded = pre_path.with_suffix(".sha256").read_text(encoding="utf-8").split()[0]
    if sha256_file(pre_path) != recorded:
        refuse("the engine settings (preregistration.json) have changed")
    pre = json.loads(pre_path.read_text(encoding="utf-8"))
    pinned = pre["engine"]["frozen_inputs_sha256"] | {pre["engine"]["pickle"]: pre["engine"]["pickle_sha256"]}
    for name, sha in pinned.items():
        if sha256_file(at(name)) != sha:
            refuse(f"frozen engine input has changed: {name}")
    if abs(pre["label_routing"]["T_primary"] - engine.T_ROUTE) > 1e-12:
        refuse("the confidence limit differs from the engine settings")
    code = ("vnext_s3_full_local", "vnext_s3_local_engine", "vnext_s3_codex_engine", "vnext_wp3_probe_v1",
            "vnext_wp3_cover_v11_local", "vnext_wp3_n100_cover_calib", "vnext_wp3_pool_sample")
    return pre, pinned | {f"tools/{n}.py": sha256_file(ROOT / f"tools/{n}.py") for n in code}


def lock_folder(out: Path):
    """One run per folder. Windows and Linux free the lock when the process ends, however it ends."""
    f = open(out / "run.lock", "a+b")
    try:
        if sys.platform == "win32":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        refuse("another run is already working in this folder")
    return f


def latest_rows(engine, out: Path):
    """The latest record of every finished building, part by part (all rows at once need too much memory):
    (building, picture rows, cover row, part)."""
    latest = engine.latest_parts(out)
    for line in engine.read_jsonl_tolerant(out / "checkpoint.jsonl"):
        part = line["part"]
        rows = {b: [] for b in line["buildings"] if latest[b] == part}
        for r in engine.read_jsonl_tolerant(out / f"parts/preds_{part:06d}.jsonl"):
            if r["canonical_bld_id"] in rows:
                rows[r["canonical_bld_id"]].append(r)
        ranks = {c["canonical_bld_id"]: c for c in engine.read_jsonl_tolerant(out / f"parts/covers_{part:06d}.jsonl")}
        for b in rows:
            yield b, rows[b], ranks[b], part


def passing_failures(engine, out: Path, buildings: dict) -> dict[str, list]:
    """{building: its pictures with a passing failure (network, server error, block)}, as in `buildings`"""
    found = {}
    for building, rows, _, _ in latest_rows(engine, out):
        # a file that arrived and cannot be read has no http_status in its row
        again = {r["img_idx"] for r in rows
                 if r["status"] != "ok" and (r["retryable"] or r.get("http_status") in BLOCK_CODES)}
        if again:
            found[building] = [p for p in buildings[building] if p[0] in again]
    return found


def with_retried(engine, rows: list[dict], cover: dict, retried: dict[int, dict]) -> tuple[list[dict], dict]:
    """A building's rows with the pictures that came the second time, and its cover rank over all of them."""
    if not any(r["img_idx"] in retried for r in rows):
        return rows, cover
    rows = [retried.get(r["img_idx"], r) for r in rows]
    ok = [r for r in rows if r["status"] == "ok"]
    return rows, cover | {"ranked": engine.cv.rank_building(
        [{"idx": r["img_idx"], "labels": r["labels"], "P": r["P"]} for r in ok])}


def cmd_pictures(a) -> int:
    os.environ.setdefault("HF_HUB_OFFLINE", "1")  # the picture model lies on this computer; ask nobody for a newer one
    import vnext_s3_full_local as engine
    out = a.out / "pictures"
    out.mkdir(exist_ok=True)
    lock = lock_folder(out)  # noqa: F841  (held until the process ends)
    if (out / "STOP").exists():
        refuse("a STOP file is in the pictures folder; delete it to resume")
    engine.ROOT = a.data.parent  # the known pictures of the parity check
    engine.EXP2 = a.data / "smoke_vnext/wp3_n10_v1/exp_v2"
    pre, shas = frozen_inputs(engine, a.data)
    predictor = engine.ProbePredictor(a.data.parent / pre["engine"]["pickle"])
    config = {"version": VERSION, "input": sha256_file(a.out / "input.jsonl"), "shas": shas,
              "engine": pre["engine"]["embedding"], "cam_t": predictor.cam_t, "t_route": engine.T_ROUTE}
    config_sha = engine.sha256_bytes(engine.dumps(config).encode())
    buildings = engine.load_buildings(a.out / "input.jsonl")
    order = engine.read_buildings_file(a.out / "order.txt")
    selection = engine.select_buildings(list(buildings), order, False, a.limit)
    embedder = engine.SiglipEmbedder()
    parity = engine.parity_check(embedder)
    if parity.get("min_cosine", 0) <= 0.999:
        refuse(f"the picture model does not give the known answers: {parity}")
    engine.atomic_write_json(out / "run_manifest.json", {"config": config, "config_sha256": config_sha, "parity": parity})
    stopped = []

    def make_runner(chosen, folder=out, pictures=buildings):
        def trip(reason):
            print(f"[{engine.now_s()}] stopping: {reason}", flush=True)
            stopped.append(reason)
            runner.stop_reason = reason
            runner.breaker.dead = True  # unfinished buildings are dropped, not recorded as failed
            runner.breaker.healthy.set()
        runner = engine.Runner(
            folder, pictures, chosen, embedder=embedder, predictor=predictor, cam_t=predictor.cam_t,
            cover_A=pre["cover_rule"]["A_top1_min"], cover_M=pre["cover_rule"]["M_margin_min"],
            getter=SiteGuard(engine.http_get, trip), fetch_workers=a.fetch_workers,
            min_free_bytes=MIN_FREE_GB << 30, config_sha256=config_sha, sha_tags={"config": config_sha[:16]},
            log=lambda s: print(s, flush=True), fsync_copies=True)
        runner.breaker.getter = engine.http_get  # its few test requests in an outage are not counted as errors
        return runner

    run = make_runner(selection)
    result = {"totals": run.run()["totals"]}
    if run.stop_reason is None and a.limit is None:
        again = passing_failures(engine, out, buildings)
        if again:
            run = make_runner(list(again), a.out / "pictures_retry", again)
            result["retry"] = run.run()["totals"]
    print(json.dumps({"stopped": stopped or run.stop_reason} | result), flush=True)
    return STOPPED if stopped or run.stop_reason else 0


def supervise(command: list[str]) -> int:
    """Run the command again after a crash (last time the system ended it several times), never after a clean stop."""
    code = 1
    for attempt in range(MAX_RESTARTS):
        code = subprocess.run(command).returncode
        print(f"[{time.strftime('%Y-%m-%dT%H:%M:%S')}] run {attempt + 1} ended with code {code}", flush=True)
        if code in (0, STOPPED):
            break
        time.sleep(60)
    return code


def detach(a) -> int:
    """Start `pictures` under `supervise` as a process of its own that outlives this one."""
    own = [sys.executable, "-X", "utf8", str(Path(__file__).resolve()), "pictures", "--data", str(a.data), "--out",
           str(a.out), "--fetch-workers", str(a.fetch_workers)] + (["--limit", str(a.limit)] if a.limit else [])
    flags = {}
    if sys.platform == "win32":
        flags["creationflags"] = (subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
                                  | subprocess.CREATE_BREAKAWAY_FROM_JOB | subprocess.BELOW_NORMAL_PRIORITY_CLASS)
    else:
        flags["start_new_session"] = True
    with open(a.out / "pictures.log", "ab") as log:
        p = subprocess.Popen([*own, "--supervise"], stdin=subprocess.DEVNULL, stdout=log, stderr=log, cwd=a.out, **flags)
    (a.out / "pictures.pid").write_text(str(p.pid), encoding="utf-8")
    print(json.dumps({"pid": p.pid, "log": "pictures.log", "progress": "pictures/progress.json"}))
    return 0


# ---------------------------------------------------------------- finish
def is_outside_photo(row: dict) -> bool:
    lab = row["labels"]
    return bool(lab["in_scope"]) and lab["medium"] == "photograph" and lab["spatial_context"] == "exterior"


def finished_building(info: dict, rows: list[dict], cover: dict | None) -> tuple[list[dict], dict]:
    """(result rows of its pictures, its cover row)"""
    best = cover["ranked"][0] if cover and cover["ranked"] and cover["ranked"][0]["tier"] else None
    pictures = []
    for r in sorted(rows, key=lambda r: r["sort_order"]):
        ok = r["status"] == "ok"
        pictures.append({
            "vnx_id": info["vnx_id"], "image_asset_id": r["image_asset_id"], "sort_order": r["sort_order"], "url": r["url"],
            "status": r["status"], "error_code": None if ok else r["error_code"], "labels": r["labels"] if ok else None,
            "confidence": r["route_score"] if ok else None, "low_confidence": r["routed"] if ok else None,
            "is_cover_default": bool(best) and r["img_idx"] == best["idx"]})
    chosen = next((p for p in pictures if p["is_cover_default"]), None)
    return pictures, info | {
        "pictures_ok": sum(p["status"] == "ok" for p in pictures),
        "has_outside_photo": any(r["status"] == "ok" and is_outside_photo(r) for r in rows),
        "cover_image_asset_id": chosen and chosen["image_asset_id"], "cover_url": chosen and chosen["url"],
        "cover_tier": best and best["tier"], "cover_score": best and best["score"],
        "cover_low_confidence": chosen and chosen["low_confidence"]}


def cmd_finish(a) -> int:
    import vnext_s3_full_local as engine
    src, dst = a.out / "pictures", a.out / "results"
    info = {b["vnx_id"]: b for b in map(json.loads, open(a.out / "buildings.jsonl", encoding="utf-8"))}
    count, errors, covers = Counter(), Counter(), []
    dst.mkdir(exist_ok=True)
    again = a.out / "pictures_retry"
    retried = {r["img_idx"]: r for _, rows, _, _ in latest_rows(engine, again) for r in rows} if again.exists() else {}
    with open(dst / "pictures.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for b, rows, rank, _ in latest_rows(engine, src):
            pictures, cover = finished_building(info[b], *with_retried(engine, rows, rank, retried))
            covers.append(cover)
            for p in pictures:
                count[p["status"]] += 1
                count["low_confidence"] += bool(p["low_confidence"])
                if p["error_code"]:
                    errors[p["error_code"]] += 1
                f.write(json.dumps(p, ensure_ascii=False, sort_keys=True) + "\n")
    covers += [finished_building(b, [], None)[1] for b in info.values() if not b["pictures"]]
    covers.sort(key=lambda c: c["vnx_id"])
    write_jsonl(dst / "covers.jsonl", covers)
    tiers = Counter(str(c["cover_tier"]) for c in covers)
    target = sum(b["pictures"] for b in info.values())
    summary = {
        "buildings": len(covers), "buildings_target": len(info), "pictures_target": target, "pictures_ok": count["ok"],
        "pictures_failed": count["failed"], "failed_by_reason": dict(errors),
        "complete": len(covers) == len(info) and count["ok"] + count["failed"] == target,
        "low_confidence": count["low_confidence"],
        "low_confidence_share": round(count["low_confidence"] / count["ok"], 4) if count["ok"] else None,
        "with_cover": sum(c["cover_tier"] is not None for c in covers), "cover_by_tier": dict(sorted(tiers.items())),
        "without_pictures": sum(not c["pictures"] for c in covers),
        "without_outside_photo": sum(not c["has_outside_photo"] for c in covers)}
    manifest = {"version": VERSION, "summary": summary,
                "outputs": {n: {"bytes": (dst / n).stat().st_size, "sha256": sha256_file(dst / n)}
                            for n in ("pictures.jsonl", "covers.jsonl")}}
    (dst / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8", newline="\n")
    print(json.dumps(manifest, indent=1))
    return 0 if summary["complete"] else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("input", "pictures", "finish"))
    ap.add_argument("--data", type=Path, help="the raw data folder; it is only read")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--limit", type=int, help="pictures: only the first N buildings of order.txt")
    ap.add_argument("--fetch-workers", type=int, default=10)
    ap.add_argument("--detach", action="store_true", help="pictures: go on in the background after this command ends")
    ap.add_argument("--supervise", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    a.out = a.out.resolve()
    if a.command == "finish":
        return cmd_finish(a)
    if not a.data:
        ap.error("--data is needed")
    a.data = a.data.resolve()
    if a.command == "input":
        return cmd_input(a)
    if a.detach:
        return detach(a)
    if a.supervise:
        return supervise([sys.executable, *(["-X", "utf8"]), *(x for x in sys.argv if x != "--supervise")])
    free = shutil.disk_usage(a.out).free >> 30
    if free < MIN_FREE_GB:
        refuse(f"only {free} GB are free, {MIN_FREE_GB} are needed")
    return cmd_pictures(a)


if __name__ == "__main__":
    raise SystemExit(main())
