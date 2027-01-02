"""Rules of tools/vnext_new_buildings_bundle.py with made-up buildings (no raw data, no model)."""
import numpy as np
import pytest
from test_vnext_s4_covers import image

from tools import vnext_new_buildings_bundle as B

CITIES = {"Italy": {"rome": "Rome", "lz": "LZ"}, "Korea, South": {"seoul": "Seoul"}}


@pytest.mark.parametrize(("address", "place"), [
    ("Rome, Italy", ("Italy", "Rome")),
    ("Via Appia 3, ROME, Italy", ("Italy", "Rome")),
    ("Via Appia 3, Somewhere, Italy", ("Italy", None)),           # not sure which part is the city
    ("12 Main St, Austin, TX 78701, United States", ("United States", "Austin")),
    ("Washington, D. C., DC, United States", ("United States", "Washington")),
    ("CA, United States", ("United States", None)), ("Kanagawa Prefecture, Japan", ("Japan", None)),
    ("Vila, Rome, LZ, Italy", ("Italy", "Rome")),
    ("Tbilisi, Georgia", ("Georgia", "Tbilisi")),
    ("Italy", ("Italy", None)),
    ("Atlantis", (None, None)), ("", (None, None)), (None, (None, None))])
def test_country_and_city_come_from_the_address_only(address, place):
    assert B.country_city(address, CITIES) == place


def test_new_ids_have_six_digits_and_their_own_range():
    assert B.building_id("vnx_bld_000001") == "bld_100001"
    with pytest.raises(ValueError):
        B.building_id("vnx_bld_900000")


def cover(pictures=5, url="https://images.architizer.com/media/a.jpg?w=1", same=None, name="House on a hill"):
    return {"possible_same_as": same or {}, "cover_url": url, "pictures_ok": pictures, "name": name,
            "source": "architizer", "source_building_id": "b"}


OK = dict(project={"source_firm_slug": "firm"}, country="Italy", described=True, same_name=False, app_covers=set())


@pytest.mark.parametrize(("given", "changed", "reasons"), [
    (cover(), {}, []),
    (cover(same={"v9": "in_app"}), {}, ["possible_double_of_a_building_in_the_app"]),
    (cover(same={"v9": "other"}), {}, ["possible_double_waiting_for_a_decision"]),
    (cover(same={"v9": "new"}), {}, []),
    (cover(), {"same_name": True}, ["same_name_and_office_as_a_building_in_the_app"]),
    (cover(), {"app_covers": {"media/a.jpg"}}, ["same_cover_as_a_building_in_the_app"]),
    (cover(0, None), {}, ["missing_all_images"]),
    (cover(), {"project": {"source_firm_slug": "luxury-antonovich-design"}}, ["office_waits_for_a_decision"]),
    (cover(3, None), {"described": False, "country": None, "project": None},
     ["missing_display_cover_url", "missing_description", "missing_country", "missing_office"])])
def test_reasons_to_stay_out(given, changed, reasons):
    assert B.fixed_reasons(given, **OK | changed) == reasons


def test_closed_picture_host_is_the_same_picture():
    assert B.picture_key("https://architizer-prod.imgix.net/media/a.jpg?w=1") == B.picture_key(cover()["cover_url"])


def test_one_of_every_possible_pair_is_kept():
    covers = {"v1": cover(3, "https://x/1", {"v2": "new"}), "v2": cover(9, "https://x/2", {"v1": "new", "v3": "new"}),
              "v3": cover(3, "https://x/3"), "v4": cover(3, "https://x/4"), "v5": cover(3, "https://x/4")}
    assert B.twins(covers, list(covers)) == {"v1": "v2", "v3": "v2", "v5": "v4"}
    assert B.twins(covers, ["v1", "v3"]) == {}  # the building between them is out for another reason


def test_ids_keep_the_office_of_the_app_and_refuse_an_id_in_use():
    covers = {"vnx_bld_000001": cover(), "vnx_bld_000002": cover()}
    projects = {"vnx_bld_000001": {"source_firm_slug": "old"}, "vnx_bld_000002": {"source_firm_slug": "zz"}}
    snapshot = [{"id": "bld_000001", "architect_canonical_ids": ["arch_000007"]}]
    ids, offices = B.give_ids(covers, projects, {"old": ("arch_000007", "Old")}, snapshot)
    assert offices == {"old": "arch_000007", "zz": "arch_100002"} and len(ids) == 4
    with pytest.raises(ValueError):
        B.give_ids(covers, projects, {}, snapshot + [{"id": "bld_100002", "architect_canonical_ids": []}])


def test_office_of_a_firm_is_the_most_common_one_of_its_buildings_with_one_office():
    def row(arch, *projects):
        return {"architect_canonical_ids": arch, "architect_names": arch, "architizer": list(projects)}
    rows = [row(["a1"], "1"), row(["a1"], "2"), row(["a2"], "3"), row(["a3", "a4"], "4")]
    assert B.present_offices(rows, {"1": "f", "2": "f", "3": "f", "4": "g"}) == {"f": ("a1", "a1")}


def test_pictures_start_with_the_cover_and_leave_out_failed_ones():
    preds = [image(n, **labels) | {"url": f"https://x/{n}", "phash": None, "engine": "e", "label_engine": "local"}
             for n, labels in ((1, {"spatial_context": "interior"}), (2, {}))]
    preds.append(image(3) | {"status": "failed", "url": "https://x/3", "phash": None})
    images, by_type, rows = B.picture_rows("bld_100001", preds, "a2", "77")
    assert [(i["url"], i["kind"]) for i in images] == [("https://x/2", "cover"), ("https://x/1", "gallery")]
    assert (by_type["exterior"], by_type["interior"], by_type["drawing"]) == ("https://x/2", "https://x/1", None)
    assert [(r["sort_order"], r["is_cover_default"], r["cover_slot"]) for r in rows] == [(0, True, ["exterior"]), (1, False, ["interior"])]


def test_a_rerun_embeds_only_new_texts(tmp_path, monkeypatch):
    import sentence_transformers
    asked = []

    class Model:
        def __init__(self, name):
            assert name == B.MODEL

        def encode(self, texts, **_):
            asked.extend(texts)
            return np.array([[len(t), .5] for t in texts], dtype="float32")
    monkeypatch.setattr(sentence_transformers, "SentenceTransformer", Model)
    assert B.embed(["a", "bb", "a"], tmp_path / "c.npz") == [[1, .5], [2, .5], [1, .5]]
    assert B.embed(["bb", "ccc"], tmp_path / "c.npz") == [[2, .5], [3, .5]]
    assert asked == ["a", "bb", "ccc"]


def test_the_same_rows_give_the_same_bytes(tmp_path):
    for name in ("a.jsonl.gz", "b.jsonl.gz"):
        assert B.write_jsonl(tmp_path / name, [{"z": "é", "a": 1}, {"b": None}]) == 2
    assert (tmp_path / "a.jsonl.gz").read_bytes() == (tmp_path / "b.jsonl.gz").read_bytes()
    assert list(B.read_jsonl(tmp_path / "a.jsonl.gz")) == [{"a": 1, "z": "é"}, {"b": None}]
