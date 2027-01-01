"""Synthetic tests for tools/vnext_new_buildings.py (no network, no GPU, no model files)."""
import json
import sqlite3
import sys
import urllib.error

import pytest
from test_vnext_s3_full_local import fake_getter, make_input, runner

from tools import vnext_new_buildings as N
from tools import vnext_s3_full_local as F


def registry():
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE registry (vnx_id, source, source_building_id, state);
        CREATE TABLE vnext_crosswalk (vnx_id, status);
        CREATE TABLE candidate_edges (left_issued_id, right_issued_id, disposition);
        INSERT INTO registry VALUES ('v1','architizer','b1','active'), ('v2','architizer','b2','active'),
            ('v3','architizer','b3','active'), ('v4','architizer','b4','active'), ('v5','divisare','d1','active');
        INSERT INTO vnext_crosswalk VALUES ('v1','unmatched'), ('v2','unmatched'), ('v3','unmatched'),
            ('v4','one_to_one'), ('v5','unmatched');
        INSERT INTO candidate_edges VALUES ('v3','v4','carry_defer'), ('v1','v5','preserved_reject');""")
    return db


def test_new_buildings_leaves_out_matched_and_waiting_ones():
    assert N.new_buildings(registry()) == {
        ("architizer", "b1"): "v1", ("architizer", "b2"): "v2", ("divisare", "d1"): "v5"}


def test_possible_twins_says_where_the_other_one_is():
    curated = sqlite3.connect(":memory:")
    curated.executescript("""
        CREATE TABLE building_projects (building_id, source_project_id);
        CREATE TABLE duplicate_candidates (left_project_id, right_project_id, decision_status);
        INSERT INTO building_projects VALUES ('b1',1), ('b2',2), ('b3',3), ('b4',4);
        INSERT INTO duplicate_candidates VALUES (1,2,'review'), (1,3,'review'), (4,1,'review'), (3,4,'review'),
            (2,4,'auto_clustered');""")
    db = registry()
    assert N.possible_twins(db, curated, N.new_buildings(db)) == {
        "v1": {"v2": "new", "v3": "other", "v4": "in_app"}, "v2": {"v1": "new"}}


def failing(code):
    def get(url):
        raise urllib.error.HTTPError(url, code, "x", {}, None)
    return get


@pytest.mark.parametrize(("code", "after", "reason"), [(403, N.MAX_BLOCKED, "site_blocks"),
                                                       (404, N.MAX_FAILED, "errors_rise")])
def test_guard_stops_once(code, after, reason):
    stops = []
    guard = N.SiteGuard(failing(code), stops.append)
    for n in range(1, after + 3):
        with pytest.raises(urllib.error.HTTPError):
            guard("u")
        assert stops == ([reason] if n >= after else [])


def test_guard_forgets_old_errors():
    stops = []
    guard = N.SiteGuard(None, stops.append)
    for _ in range(5):
        for outcome in ["blocked"] * (N.MAX_BLOCKED - 1) + ["ok"] * N.WINDOW:
            guard.note(outcome)
    assert stops == []


def test_retry_and_finish(tmp_path):
    inp, payload = make_input(tmp_path, {"vnx_1": ["blue", "red", "http_404", "decode"], "vnx_2": ["net", "green"],
                                         "vnx_3": ["blue"]})
    out = tmp_path / "pictures"
    runner(out, inp, getter=fake_getter(payload), breaker_threshold=None).run()
    again = N.passing_failures(F, out, F.load_buildings(inp))
    assert {b: [p[0] for p in pictures] for b, pictures in again.items()} == {"vnx_2": [4]}  # no 404, no unreadable file
    blue = next(v for v in payload.values() if isinstance(v, bytes))
    second = {u: blue for u, v in payload.items() if v == "net"}  # any other address would be a KeyError
    retry = runner(tmp_path / "pictures_retry", inp, list(again), getter=fake_getter(second))
    retry.buildings = again
    retry.run()
    N.write_jsonl(tmp_path / "buildings.jsonl", (
        {"vnx_id": v, "source": "architizer", "source_building_id": v, "name": v, "pictures": n, "possible_same_as": {}}
        for v, n in (("vnx_1", 4), ("vnx_2", 2), ("vnx_3", 1), ("vnx_4", 0))))
    assert N.main(["finish", "--out", str(tmp_path)]) == 0
    s = json.loads((tmp_path / "results/manifest.json").read_text(encoding="utf-8"))["summary"]
    assert (s["complete"], s["pictures_ok"], s["failed_by_reason"]) == (True, 5, {"http_404": 1, "decode_error": 1})
    assert (s["buildings"], s["without_pictures"], s["with_cover"], s["without_outside_photo"]) == (4, 1, 3, 3)
    covers = [json.loads(x) for x in open(tmp_path / "results/covers.jsonl", encoding="utf-8")]
    assert [c["cover_tier"] for c in covers] == [1, 3, 3, None]
    assert covers[0]["cover_url"].endswith("/1.jpg?w=10") and covers[0]["cover_low_confidence"] is False
    pictures = [json.loads(x) for x in open(tmp_path / "results/pictures.jsonl", encoding="utf-8")]
    assert sum(p["is_cover_default"] for p in pictures) == 3
    assert [p["low_confidence"] for p in pictures if p["vnx_id"] == "vnx_1"] == [True, False, None, None]


def test_supervise_restarts_a_crash_only(monkeypatch, tmp_path):
    monkeypatch.setattr(N.time, "sleep", lambda s: None)
    log = tmp_path / "n"
    code = "import sys; p = sys.argv[1]; open(p, 'a').write('x'); n = len(open(p).read()); sys.exit(1 if n < 3 else 3)"
    assert N.supervise([sys.executable, "-c", code, str(log)]) == N.STOPPED
    assert log.read_text() == "xxx"


def test_one_run_per_folder(tmp_path):
    lock = N.lock_folder(tmp_path)
    with pytest.raises(SystemExit) as stop:
        N.lock_folder(tmp_path)
    assert stop.value.code == N.STOPPED
    lock.close()
    N.lock_folder(tmp_path).close()
