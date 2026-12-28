"""Cover swap (#599): what is swapped and what stays, the transaction, and the way back.

The tests with a database need COVER_SWAP_TEST_DSN, a PostgreSQL on this computer; they work in a schema of their own.
"""
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import cover_swap as tool  # noqa: E402

SCHEMA = "cover_swap_test"
LIVE = ("--apply", "--confirm-db-write")
A = "https://images.architizer.com/media/"
D = "https://images.divisare.com//"


def picture(building, n, medium="rendering", tier=None):
    return {"canonical_bld_id": building, "image_asset_id": f"a{n}", "url": f"{A}{building}/{n}.jpg?width=1680", "sort_order": n,
            "medium": medium, "provenance": {"default_tier": tier} if tier else {}}


def url(building, n):
    return picture(building, n)["url"]


# Building: (picture today, today's fallback picture, its pictures). Picture 2 is the new one, except in "same".
BUNDLE = {
    "plain": (0, 0, [picture("plain", 0, "drawing"), picture("plain", 1), picture("plain", 2, tier=4), picture("plain", 3)]),
    "other_default": (0, 1, [picture("other_default", 0), picture("other_default", 1), picture("other_default", 2, tier=5)]),
    "photo": (0, 0, [picture("photo", 0, "photograph"), picture("photo", 2, tier=4)]),
    "same": (0, 0, [picture("same", 0, tier=6)]),
    "no_class": (0, 0, [picture("no_class", 0, None), picture("no_class", 2, tier=4)]),
    "unknown": (9, 9, [picture("unknown", 0), picture("unknown", 2, tier=4)]),
    "no_rows": (0, None, [picture("no_rows", 0), picture("no_rows", 2, tier=4)]),
    "not_listed": (0, 0, [picture("not_listed", 0), picture("not_listed", 1)]),
}
REASONS = {"plain": "swap", "other_default": "swap", "no_rows": "swap", "photo": "photograph_today", "same": "same_picture",
           "no_class": "today_without_class", "unknown": "today_not_in_bundle"}


def the_list():
    present = {b: (url(b, today), True) for b, (today, _, _) in BUNDLE.items()}
    return tool.build_list(present, [json.dumps(p) for _, _, pictures in BUNDLE.values() for p in pictures])


def test_the_list_says_what_is_swapped_and_why_not():
    rows = the_list()
    assert {r["canonical_bld_id"]: r["reason"] for r in rows} == REASONS
    assert {r["canonical_bld_id"] for r in rows if r["swap"]} == {"plain", "other_default", "no_rows"}
    assert tool.counts(rows)["photograph_today"] == 1


def test_a_building_without_a_picture_or_out_of_the_database_is_left():
    lines = [json.dumps(picture(b, 2, tier=4)) for b in ("empty", "gone")]
    assert [r["reason"] for r in tool.build_list({"empty": (None, True)}, lines)] == ["no_picture_today", "not_in_database"]


@pytest.mark.parametrize("one, other, same", [
    (A + "a%20b.jpg?width=1680", "https://old.example/media/a b.jpg?w=1", True),
    (D + "images/f_auto,q_auto,w_auto/v1/project_images/14/9/a-title.jpg", D + "image/upload/c_fit,f_jpg,w_1200/v1/project_images/14/9.jpg", True),
    (D + "images/f_auto,q_auto,w_auto/v1/project_images/14/9/a-title.jpg", D + "image/upload/c_fit,f_jpg,w_1200/v1/project_images/14/8.jpg", False),
    (A + "1/cover.jpg", A + "2/cover.jpg", False),
])
def test_one_picture_can_have_several_addresses(one, other, same):
    assert (tool.picture_key(one) == tool.picture_key(other)) is same


@pytest.mark.parametrize("buildings, photographs, stops", [
    (2393, 101, False), (2393, 90, False), (2393, 115, False), (2393, 89, True), (2393, 116, True), (2392, 101, True)])
def test_unexpected_counts_stop(buildings, photographs, stops):
    count = {"buildings": buildings, "photograph_today": photographs}
    if not stops:
        tool.stop_when_unexpected(count)
        return
    with pytest.raises(SystemExit):
        tool.stop_when_unexpected(count)


def test_a_picture_that_does_not_open_is_not_swapped():
    asked = []

    def opens(address):
        asked.append(address)
        return "404" if "plain" in address else "timeout" if "no_rows" in address and asked.count(address) == 1 else None

    rows = {r["canonical_bld_id"]: r for r in tool.check_pictures(the_list(), opens)}
    assert (rows["plain"]["swap"], rows["plain"]["reason"], rows["plain"]["answer"]) == (False, "new_picture_does_not_open", "404")
    assert rows["no_rows"]["swap"] and rows["other_default"]["swap"]
    assert len(asked) == 5  # three pictures, and the two that failed once more


def test_a_bundle_that_is_not_the_one_of_its_manifest_stops(tmp_path):
    (tmp_path / "building_images.jsonl").write_text("{}\n", encoding="utf-8")
    (tmp_path / "manifest.json").write_text('{"output": {"sha256": "x"}}', encoding="utf-8")
    with pytest.raises(SystemExit):
        list(tool.bundle_lines(tmp_path))


@pytest.mark.parametrize("command", [
    ["plan", "--bundle", "b", "--out", "o"], ["swap", "--list", "l", "--backup", "b"], ["revert", "--backup", "b"],
    ["swap", "--list", "l", "--backup", "b", *LIVE]])
def test_without_dsn_env_it_stops(command, monkeypatch, capsys):
    monkeypatch.setattr(tool, "connect", lambda *_: pytest.fail("connected"))
    with pytest.raises(SystemExit):
        tool.main(command)
    assert "--dsn-env" in capsys.readouterr().err


def test_an_empty_variable_stops(monkeypatch):
    monkeypatch.setenv("EMPTY", "")
    with pytest.raises(SystemExit, match="EMPTY is empty"):
        tool.connect("EMPTY")


@pytest.mark.parametrize("flag", LIVE)
def test_one_of_the_two_write_flags_is_not_enough(flag, monkeypatch):
    monkeypatch.setattr(tool, "connect", lambda *_: pytest.fail("connected"))
    with pytest.raises(SystemExit, match="go together"):
        tool.main(["revert", "--dsn-env", "X", "--backup", "b", flag])


@pytest.fixture
def db(monkeypatch):
    """The pictures of BUNDLE in the two tables; building_images with the constraints of its real DDL."""
    dsn = os.environ.get("COVER_SWAP_TEST_DSN")
    if not dsn:
        pytest.skip("COVER_SWAP_TEST_DSN is not set")
    import psycopg2

    conn = psycopg2.connect(dsn)
    assert conn.info.host in ("127.0.0.1", "localhost"), "only a database on this computer"
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE; CREATE SCHEMA {SCHEMA}; SET search_path = {SCHEMA}")
    cur.execute("CREATE TABLE canonical_v2_buildings (canonical_bld_id text PRIMARY KEY, display_cover_url text, "
                "cover_image_url_default text, covers_by_type jsonb, all_images jsonb)")
    ddl = (ROOT / "docs/vnext/BUILDING_IMAGES_DDL_v1_1.sql").read_text(encoding="utf-8")
    cur.execute(ddl[:ddl.index("CREATE INDEX")].replace("public.", ""))
    for building, (today, default, pictures) in BUNDLE.items():
        cur.execute("INSERT INTO canonical_v2_buildings VALUES (%s, %s, %s, '{\"interior\": \"x\"}', '[1]')",
                    (building, url(building, today), None if default is None else url(building, default)))
        for place, p in enumerate(pictures if building != "no_rows" else []):
            cur.execute("INSERT INTO building_images (canonical_bld_id, image_asset_id, url, sort_order, projection_version) "
                        "VALUES (%s, %s, %s, %s, 'test')", (building, p["image_asset_id"], p["url"], place))
    monkeypatch.setenv("COVER_SWAP_DSN_OF_TEST", f"{dsn} options='-csearch_path={SCHEMA}'")
    yield cur
    cur.execute(f"DROP SCHEMA {SCHEMA} CASCADE")
    conn.close()


@pytest.fixture
def swap(db, tmp_path, capsys):
    tool.save(tmp_path / "list.jsonl", the_list())

    def call(command, backup, *flags):
        given = ["--list", str(tmp_path / "list.jsonl")] if command == "swap" else []
        code = tool.main([command, "--dsn-env", "COVER_SWAP_DSN_OF_TEST", *given, "--backup", str(tmp_path / backup), *flags])
        assert code == 0
        return json.loads(capsys.readouterr().out)

    return call


def everything(cur):
    out = []
    for table in ("canonical_v2_buildings", "building_images"):
        cur.execute(f"SELECT * FROM {table} ORDER BY 1, 2")
        out.append(cur.fetchall())
    return out


def covers(cur, building):
    cur.execute("SELECT display_cover_url, cover_image_url_default FROM canonical_v2_buildings WHERE canonical_bld_id = %s", (building,))
    return cur.fetchone()


def order(cur, building):
    cur.execute("SELECT array_agg(image_asset_id ORDER BY sort_order), array_agg(sort_order ORDER BY sort_order) "
                "FROM building_images WHERE canonical_bld_id = %s", (building,))
    return cur.fetchone()


def test_a_rehearsal_changes_nothing(db, swap, tmp_path):
    before = everything(db)
    result = swap("swap", "b.jsonl")
    assert (result["covers_written"], result["check"], result["committed"]) == (3, "PASS", False)
    assert everything(db) == before and not (tmp_path / "b.jsonl").exists()


def test_swap_writes_the_covers_and_the_order(db, swap):
    before = everything(db)
    assert swap("swap", "b.jsonl", *LIVE)["committed"]
    assert covers(db, "plain") == (url("plain", 2), url("plain", 2))
    assert order(db, "plain") == (["a2", "a0", "a1", "a3"], [0, 1, 2, 3])
    assert covers(db, "other_default") == (url("other_default", 2), url("other_default", 1))
    assert covers(db, "no_rows") == (url("no_rows", 2), None)
    untouched = {"photo", "same", "no_class", "unknown", "not_listed"}
    for old, new in zip(before, everything(db)):
        assert [r for r in old if r[0] in untouched] == [r for r in new if r[0] in untouched]
    db.execute("SELECT count(*) FROM canonical_v2_buildings WHERE covers_by_type = '{\"interior\": \"x\"}' AND all_images = '[1]'")
    assert db.fetchone()[0] == len(BUNDLE)


def test_a_second_swap_changes_nothing(db, swap, tmp_path):
    swap("swap", "b.jsonl", *LIVE)
    after = everything(db)
    again = swap("swap", "b2.jsonl", *LIVE)
    assert (again["covers_written"], again["rows_moved"], again["left_or_noted"]["already_swapped"]) == (0, 0, 3)
    assert everything(db) == after and not (tmp_path / "b2.jsonl").exists()


def test_revert_gives_the_first_state_back(db, swap):
    before = everything(db)
    swap("swap", "b.jsonl", *LIVE)
    swap("revert", "b.jsonl")
    assert everything(db) != before
    assert swap("revert", "b.jsonl", *LIVE)["committed"]
    assert everything(db) == before
    assert swap("revert", "b.jsonl", *LIVE)["left_or_noted"] == {"already_back": 3}
    assert everything(db) == before


def test_a_picture_changed_meanwhile_is_not_touched(db, swap):
    db.execute("UPDATE canonical_v2_buildings SET display_cover_url = 'https://x/new.jpg' WHERE canonical_bld_id = 'plain'")
    assert swap("swap", "b.jsonl", *LIVE)["left_or_noted"]["changed_since_the_list"] == 1
    assert covers(db, "plain") == ("https://x/new.jpg", url("plain", 0)) and order(db, "plain")[0] == ["a0", "a1", "a2", "a3"]

    db.execute("UPDATE canonical_v2_buildings SET display_cover_url = 'https://x/new.jpg' WHERE canonical_bld_id = 'other_default'")
    db.execute("UPDATE canonical_v2_buildings SET cover_image_url_default = 'https://x/d.jpg' WHERE canonical_bld_id = 'no_rows'")
    result = swap("revert", "b.jsonl", *LIVE)
    assert result["left_or_noted"] == {"changed_since_the_swap": 1, "default_changed_since_the_swap": 1}
    assert covers(db, "other_default")[0] == "https://x/new.jpg" and order(db, "other_default")[0] == ["a2", "a0", "a1"]
    assert covers(db, "no_rows") == (url("no_rows", 0), "https://x/d.jpg")


def test_the_new_picture_has_to_be_in_the_table(db, swap):
    db.execute("DELETE FROM building_images WHERE canonical_bld_id = 'plain' AND image_asset_id = 'a2'")
    assert swap("swap", "b.jsonl", *LIVE)["left_or_noted"]["new_picture_not_in_building_images"] == 1
    assert covers(db, "plain")[0] == url("plain", 0)


def test_after_loading_the_table_again_the_same_list_restores_the_order(db, swap):
    before = everything(db)
    swap("swap", "b.jsonl", *LIVE)
    swapped = everything(db)
    db.execute("DELETE FROM building_images")
    for row in before[1]:
        db.execute(f"INSERT INTO building_images VALUES ({', '.join(['%s'] * len(row))})", row)
    again = swap("swap", "b2.jsonl", *LIVE)
    assert (again["covers_written"], again["orders_written"]) == (0, 2) and everything(db) == swapped
    swap("revert", "b2.jsonl", *LIVE)
    swap("revert", "b.jsonl", *LIVE)
    assert everything(db) == before


def test_an_existing_backup_is_never_written_over(db, swap, tmp_path):
    (tmp_path / "b.jsonl").write_text("the way back", encoding="utf-8")
    before = everything(db)
    with pytest.raises(SystemExit, match="there already"):
        swap("swap", "b.jsonl", *LIVE)
    assert everything(db) == before and (tmp_path / "b.jsonl").read_text(encoding="utf-8") == "the way back"
