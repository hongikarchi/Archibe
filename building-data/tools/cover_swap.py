#!/usr/bin/env python
"""Swap the main picture of buildings without an outside photograph for the one chosen in S4 (issue #599), with a way back.

Four steps; the files they write stay outside the repository.
  plan    database read only: which building gets which picture, or why it keeps today's
  check   no database: opens every new picture once; one that does not open is taken out of the list
  swap    writes the list in one transaction, only where the stored picture is still the one in the list
  revert  writes the values of the backup file back, only where the stored ones are still those of the swap

swap and revert are a rehearsal (ROLLBACK) unless --apply --confirm-db-write are both there; a rehearsal writes and locks
the same rows until it ends. --dsn-env names the environment variable with the address of the database; there is no default.

  python tools/cover_swap.py plan   --dsn-env <VAR> --bundle <vnext-s6-labels folder> --out <list.jsonl>
  python tools/cover_swap.py check  --list <list.jsonl> --out <checked.jsonl>
  python tools/cover_swap.py swap   --dsn-env <VAR> --list <checked.jsonl> --backup <backup.jsonl> [--apply --confirm-db-write]
  python tools/cover_swap.py revert --dsn-env <VAR> --backup <backup.jsonl> [--apply --confirm-db-write]

Loading building_images from a bundle again puts the old order back: run swap again with the same list and a new
backup file. To go back after that, revert the newer backup first.
covers_by_type, all_images and updated_at are not touched.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Iterable
from urllib.parse import unquote, urlsplit

BUILDINGS_IN_BUNDLE = 2393
PHOTOGRAPHS_TODAY = range(90, 116)
PICTURES_AT_ONCE = 4
ASIDE = 1_000_000  # added to sort_order while pictures change places: (canonical_bld_id, sort_order) is unique
DIVISARE = re.compile(r"/(images|image/upload)/[^/]*_[^/]*/(v\d+/.+)")


def picture_key(url: str) -> str:
    """The same for every address of one picture: without host, query, and Divisare's size and title parts."""
    path = re.sub("/+", "/", unquote(urlsplit(url).path))
    match = DIVISARE.fullmatch(path)
    if not match:
        return path
    # /images/<size>/v1/<picture>/<title>.jpg and /image/upload/<size>/v1/<picture>.jpg
    form, rest = match.groups()
    return rest.rpartition("/")[0] if form == "images" else re.sub(r"\.\w+$", "", rest)


def build_list(present: dict[str, tuple], lines: Iterable[str]) -> list[dict]:
    """present: {building: (display_cover_url, is_publishable)}. One row per building with a tier 4-6 pick in the bundle."""
    today = {b: picture_key(url) for b, (url, _) in present.items() if url}
    picks: dict[str, dict] = {}
    media: dict[str, set] = {}
    for line in lines:
        row = json.loads(line)
        building = row["canonical_bld_id"]
        if row["provenance"].get("default_tier") in (4, 5, 6):
            if building in picks:
                raise SystemExit(f"{building}: two new pictures in the bundle")
            picks[building] = row
        if building in today and picture_key(row["url"]) == today[building]:
            media.setdefault(building, set()).add(row["medium"])
    out = []
    for building, new in sorted(picks.items()):
        url, publishable = present.get(building, (None, None))
        found = media.get(building, set())
        if building not in present:
            reason = "not_in_database"
        elif not url:
            reason = "no_picture_today"
        elif today[building] == picture_key(new["url"]):
            reason = "same_picture"
        elif "photograph" in found:
            reason = "photograph_today"
        elif not found:
            reason = "today_not_in_bundle"
        elif found & {None, "unknown"}:
            reason = "today_without_class"
        else:
            reason = "swap"
        out.append({"canonical_bld_id": building, "is_publishable": publishable, "current_url": url,
                    "current_medium": "photograph" if "photograph" in found else next(iter(found), None),
                    "new_url": new["url"], "new_image_asset_id": new["image_asset_id"], "new_medium": new["medium"],
                    "tier": new["provenance"]["default_tier"], "swap": reason == "swap", "reason": reason})
    return out


def counts(rows: list[dict]) -> dict:
    swaps = [r for r in rows if r["swap"]]
    return {"buildings": len(rows), "by_tier": dict(Counter(r["tier"] for r in rows)),
            "by_reason": dict(Counter(r["reason"] for r in rows).most_common()),
            "photograph_today": sum(r["current_medium"] == "photograph" for r in rows),
            "swap": len(swaps), "swap_visible_in_app": sum(bool(r["is_publishable"]) for r in swaps)}


def stop_when_unexpected(count: dict) -> None:
    if count["buildings"] != BUILDINGS_IN_BUNDLE or count["photograph_today"] not in PHOTOGRAPHS_TODAY:
        raise SystemExit(f"stopped, nothing written: expected {BUILDINGS_IN_BUNDLE} buildings and {PHOTOGRAPHS_TODAY.start} to "
                         f"{PHOTOGRAPHS_TODAY.stop - 1} with a photograph today, found {json.dumps(count)}")


def bundle_lines(folder: Path) -> Iterable[str]:
    """The lines of building_images.jsonl; stops at the end when the file is not the one of the manifest."""
    digest = hashlib.sha256()
    with (folder / "building_images.jsonl").open("rb") as f:
        for line in f:
            digest.update(line)
            yield line.decode("utf-8")
    if digest.hexdigest() != json.loads((folder / "manifest.json").read_text(encoding="utf-8"))["output"]["sha256"]:
        raise SystemExit("building_images.jsonl is not the file of manifest.json")


def opens(url: str) -> str | None:
    """None when a picture comes back, otherwise why not."""
    import requests

    try:
        with requests.get(url, headers={"User-Agent": "Mozilla/5.0 (compatible; picture-check)"}, stream=True, timeout=30) as answer:
            kind = answer.headers.get("Content-Type", "")
            if answer.status_code != 200 or not kind.startswith("image/"):
                return f"{answer.status_code} {kind}".strip()
            return None if next(answer.iter_content(1024), b"") else "empty"
    except requests.RequestException as exc:
        return type(exc).__name__


def check_pictures(rows: list[dict], opens=opens) -> list[dict]:
    """The same list; a new picture that fails twice is not swapped in."""
    todo = [r for r in rows if r["swap"]]
    why: dict[str, str] = {}
    for _ in range(2):
        with ThreadPoolExecutor(PICTURES_AT_ONCE) as pool:
            answers = list(pool.map(opens, [r["new_url"] for r in todo]))
        why = {r["canonical_bld_id"]: a for r, a in zip(todo, answers) if a}
        todo = [r for r in todo if r["canonical_bld_id"] in why]
    return [r | {"swap": False, "reason": "new_picture_does_not_open", "answer": why[r["canonical_bld_id"]]}
            if r["canonical_bld_id"] in why else r for r in rows]


def read_state(cur, ids: list[str]) -> dict[str, dict]:
    """What the two tables hold for these buildings now; the rows stay locked until the end of the transaction."""
    cur.execute("SELECT canonical_bld_id, display_cover_url, cover_image_url_default FROM canonical_v2_buildings "
                "WHERE canonical_bld_id = ANY(%s) ORDER BY 1 FOR UPDATE", (ids,))
    state = {b: {"display": display, "default": default, "order": {}} for b, display, default in cur.fetchall()}
    cur.execute("SELECT canonical_bld_id, image_asset_id, sort_order FROM building_images "
                "WHERE canonical_bld_id = ANY(%s) ORDER BY 1, 3 FOR UPDATE", (ids,))
    for building, asset, position in cur.fetchall():
        state[building]["order"][asset] = position
    return state


def swap_changes(rows: list[dict], state: dict[str, dict]) -> tuple[list[dict], Counter]:
    """[old, new] of every value to write. This is also the backup file."""
    changes, count = [], Counter()
    for row in rows:
        building, new, asset = row["canonical_bld_id"], row["new_url"], row["new_image_asset_id"]
        now = state.get(building)
        if now is None:
            count["not_in_database"] += 1
            continue
        display, default, order = now["display"], now["default"], now["order"]
        if display not in (row["current_url"], new):
            count["changed_since_the_list"] += 1
            continue
        if order and asset not in order:
            count["new_picture_not_in_building_images"] += 1
            continue
        new_default = default
        if display == new:
            count["already_swapped"] += 1
        elif default and picture_key(default) == picture_key(display):
            new_default = new
        else:
            count["default_is_another_picture_and_stays"] += 1
        if not order:
            count["without_rows_in_building_images"] += 1
        moved = {a: [n, 0 if a == asset else n + 1] for a, n in order.items() if n <= order[asset]} if order.get(asset) else {}
        if display != new or moved:
            changes.append({"canonical_bld_id": building, "display": [display, new], "default": [default, new_default], "order": moved})
    return changes, count


def revert_changes(backup: list[dict], state: dict[str, dict]) -> tuple[list[dict], Counter]:
    changes, count = [], Counter()
    for saved in backup:
        building = saved["canonical_bld_id"]
        now = state.get(building)
        (old, new), (old_default, new_default) = saved["display"], saved["default"]
        if now is None or now["display"] != new:
            count["already_back" if now and now["display"] == old else "changed_since_the_swap"] += 1
            continue
        if now["default"] != new_default:
            count["default_changed_since_the_swap"] += 1
            old_default = now["default"]
        moved = {a: [n, o] for a, (o, n) in saved["order"].items()}
        if any(now["order"].get(a) != n for a, (n, _) in moved.items()):
            count["order_changed_since_the_swap"] += 1
            moved = {}
        if new != old or moved:
            changes.append({"canonical_bld_id": building, "display": [new, old], "default": [now["default"], old_default], "order": moved})
    return changes, count


def write(cur, changes: list[dict], state: dict[str, dict]) -> dict:
    """Write the new values, then read everything again and compare it with what it must be."""
    from psycopg2.extras import execute_values

    covers = [(c["canonical_bld_id"], c["display"][1], c["default"][1]) for c in changes if c["display"][0] != c["display"][1]]
    places = [(c["canonical_bld_id"], a, n + ASIDE) for c in changes for a, (_, n) in c["order"].items()]
    if covers:
        execute_values(cur, "UPDATE canonical_v2_buildings b SET display_cover_url = v.display, cover_image_url_default = v.fallback "
                            "FROM (VALUES %s) v (id, display, fallback) WHERE b.canonical_bld_id = v.id",
                       covers, template="(%s, %s::text, %s::text)", page_size=len(covers))
    if places:
        execute_values(cur, "UPDATE building_images i SET sort_order = v.place FROM (VALUES %s) v (id, asset, place) "
                            "WHERE i.canonical_bld_id = v.id AND i.image_asset_id = v.asset", places, page_size=len(places))
        cur.execute("UPDATE building_images SET sort_order = sort_order - %s WHERE canonical_bld_id = ANY(%s) AND sort_order >= %s",
                    (ASIDE, sorted({p[0] for p in places}), ASIDE))
    want = dict(state)
    for c in changes:
        old = state[c["canonical_bld_id"]]
        want[c["canonical_bld_id"]] = {"display": c["display"][1], "default": c["default"][1],
                                       "order": old["order"] | {a: n for a, (_, n) in c["order"].items()}}
    return {"covers_written": len(covers), "defaults_written": sum(c["default"][0] != c["default"][1] for c in changes),
            "orders_written": sum(bool(c["order"]) for c in changes), "rows_moved": len(places),
            "check": "PASS" if read_state(cur, list(state)) == want else "FAIL"}


def run(conn, rows: list[dict], make_changes, *, live: bool, backup: Path | None = None) -> dict:
    """One transaction. With `backup`, the old and new values are on the disk before the commit."""
    start = time.monotonic()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT current_database()")
            result = {"mode": "live" if live else "rehearsal", "database": cur.fetchone()[0], "buildings_in_file": len(rows)}
            state = read_state(cur, [r["canonical_bld_id"] for r in rows])
            changes, count = make_changes(rows, state)
            result |= {"left_or_noted": dict(count)} | write(cur, changes, state)
        result["committed"] = live and result["check"] == "PASS"
        if result["committed"]:
            if backup and changes:
                save(backup, changes)
            conn.commit()
        else:
            conn.rollback()
    except BaseException:
        conn.rollback()
        raise
    return result | {"seconds": round(time.monotonic() - start, 1)}


def load(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        rows = [json.loads(line) for line in f]
    if len({r["canonical_bld_id"] for r in rows}) != len(rows):
        raise SystemExit(f"{path.name}: a building is in it twice")
    return rows


def save(path: Path, rows: list[dict]) -> None:
    """Never over an existing file: it may be the only way back."""
    with path.open("x", encoding="utf-8", newline="\n") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
        f.flush()
        os.fsync(f.fileno())


def connect(dsn_env: str):
    from canonical_v2_neon_loader import open_database

    dsn = os.environ.get(dsn_env)
    if not dsn:
        raise SystemExit(f"environment variable {dsn_env} is empty")
    return open_database(dsn)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = ap.add_subparsers(dest="command", required=True)
    plan, check, swap, revert = (commands.add_parser(name) for name in ("plan", "check", "swap", "revert"))
    for command in (plan, swap, revert):
        command.add_argument("--dsn-env", required=True, help="environment variable with the address of the database")
    plan.add_argument("--bundle", type=Path, required=True)
    for command in (check, swap):
        command.add_argument("--list", type=Path, required=True)
    for command in (plan, check):
        command.add_argument("--out", type=Path, required=True)
    for command in (swap, revert):
        command.add_argument("--backup", type=Path, required=True)
        command.add_argument("--apply", action="store_true")
        command.add_argument("--confirm-db-write", action="store_true")
    a = ap.parse_args(argv)

    if a.command == "check":
        rows = check_pictures(load(a.list))
        save(a.out, rows)
        print(json.dumps(counts(rows), indent=1))
        return 0
    if a.command == "plan":
        conn = connect(a.dsn_env)
        try:
            conn.set_session(readonly=True)
            with conn.cursor() as cur:
                cur.execute("SELECT canonical_bld_id, display_cover_url, is_publishable FROM canonical_v2_buildings")
                present = {b: (url, publishable) for b, url, publishable in cur.fetchall()}
        finally:
            conn.close()
        rows = build_list(present, bundle_lines(a.bundle))
        stop_when_unexpected(counts(rows))
        save(a.out, rows)
        print(json.dumps(counts(rows), indent=1))
        return 0

    if a.apply != a.confirm_db_write:
        raise SystemExit("--apply and --confirm-db-write go together")
    if a.command == "swap" and a.apply and a.backup.exists():
        raise SystemExit(f"{a.backup.name} is there already; name a new backup file")
    rows = [r for r in load(a.list) if r["swap"]] if a.command == "swap" else load(a.backup)
    conn = connect(a.dsn_env)
    try:
        if a.command == "swap":
            result = run(conn, rows, swap_changes, live=a.apply, backup=a.backup)
        else:
            result = run(conn, rows, revert_changes, live=a.apply)
    finally:
        conn.close()
    print(json.dumps(result, indent=1))
    return 0 if result["check"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
