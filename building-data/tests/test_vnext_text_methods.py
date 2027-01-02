"""Synthetic tests for tools/vnext_text_methods.py (no network, no language model)."""
import json

import pytest

from tools import vnext_text_methods as T


def entry(cid, text="A brick house. " * 40):
    return T.make_entry(cid, {"name": f"House {cid}", "description": text, "short": "A brick", "architect": "Studio",
                              "city": None, "country": "Korea", "year": "2012", "categories": '["Residential"]',
                              "source": "architizer"})


def answer(**kw):
    return {"program": "Housing", "style": "Modernist", "color_tone": "Warm", "atmosphere": "Serene",
            "material_visual": ["Brick"], "visual_description": "A house."} | kw


@pytest.mark.parametrize(("text", "kind"), [("x" * T.SHORT, "long"), ("A house.", "short"), (None, "short"),
                                            (T.SLOGAN + " Celebrating ...", "none")])
def test_length_class_knows_the_sites_slogan(text, kind):
    e = entry("v1", text)
    assert e["length_class"] == kind
    assert ("No source description" in e["descriptions"][0]["text"]) == (kind == "none")


def test_batch_prompt_writes_the_fixed_part_once():
    p = T.batch_prompt([entry("v1"), entry("v2")])
    assert p.count("Required JSON schema") == 1
    assert p.index("cid: v1") < p.index("### Cluster 2") < p.index("cid: v2")


def test_parse_takes_only_known_and_whole_answers():
    group = [{"cid": "v1"}, {"cid": "v2"}]
    text = json.dumps({"results": [answer(cid="v1"), answer(cid="other"), {"cid": "v2", "program": "Housing"}]})
    assert T.parse(text, group) == {"v1": answer()}
    assert T.parse("```json\n" + json.dumps(answer()) + "\n```", group[:1]) == {"v1": answer()}
    assert T.parse(None, group) == {}


def test_ledger_never_passes_the_cap(tmp_path):
    ledger = T.Ledger(tmp_path / "t.jsonl", 100)
    assert ledger.reserve(60) and not ledger.reserve(60)
    ledger.book(60, "A", 30)
    assert ledger.reserve(60)
    assert T.Ledger(tmp_path / "t.jsonl", 100).used == 30


def test_run_goes_on_where_it_stopped(tmp_path, monkeypatch):
    out = tmp_path / "text100"
    out.mkdir()
    (out / "entries.jsonl").write_text("".join(json.dumps(entry(f"v{n}")) + "\n" for n in range(5)), encoding="utf-8")
    calls = []

    def ask(prompt):
        cids = [x.split()[1] for x in prompt.splitlines() if x.startswith("cid: ")]
        calls.append(cids)
        return {"text": json.dumps({"results": [answer(cid=c) for c in cids if len(calls) > 1 or c != "v1"]}),
                "seconds": 1.0, "input": 10, "output": 5, "error": ""}
    monkeypatch.setattr(T, "ask_claude", ask)
    args = ["run", "--new", str(tmp_path), "--method", "B", "--batch", "3", "--workers", "1"]
    assert T.main(args) == 1  # v1 is missing in the first answer
    assert T.main(args) == 0
    assert calls == [["v0", "v1", "v2"], ["v3", "v4"], ["v1"]]
    assert len(T.load_answers(out)["B"]) == 5


def test_full_run_asks_again_for_unusable_answers(tmp_path, monkeypatch):
    out = tmp_path / "text_full"
    out.mkdir()
    (out / "entries.jsonl").write_text("".join(json.dumps(entry(f"v{n}")) + "\n" for n in range(4)), encoding="utf-8")
    bad, calls = {"v0": {"style": "Cozy"}, "v1": {"material_visual": [" "]}}, []

    def ask(prompt):
        cids = [x.split()[1] for x in prompt.splitlines() if x.startswith("cid: ")]
        calls.append(cids)
        return {"text": json.dumps({"results": [answer(cid=c, **(bad.get(c, {}) if len(calls) == 1 else {})) for c in cids]}),
                "seconds": 1.0, "input": 10, "output": 5, "error": ""}
    monkeypatch.setattr(T, "ask_claude", ask)
    args, report = (["run", "--new", str(tmp_path), "--full", "--method", "B", "--workers", "1"],
                    ["report", "--new", str(tmp_path), "--full"])
    assert T.main([*args, "--limit", "3"]) == 1
    assert T.main(report) == 0
    assert [r["vnx_id"] for r in T.read_jsonl(out / "texts.jsonl")] == ["v2"]
    assert T.main([*args, "--limit", "3"]) == 0
    assert T.main(args) == 0  # the rest continues the first part
    assert calls == [["v0", "v1", "v2"], ["v0", "v1"], ["v3"]]
    assert T.main(report) == 0
    assert [(r["vnx_id"], r["style"]) for r in T.read_jsonl(out / "texts.jsonl")] == [(f"v{n}", "Modernist") for n in range(4)]


def test_candidates_hide_the_method_and_scores_follow_it():
    answers = {"A": answer(), "B": answer(style="Organic", material_visual=["brick", "Glass"]),
               "C": answer(program="Retail")}
    c = T.candidates("v1", answers)
    assert sorted(c["style"]) == ["Modernist", "Organic"] and sorted(c["material_visual"]) == ["brick", "glass"]
    verdicts = {"v1": {f: dict.fromkeys(c[f], True) for f in T.FIELDS}}
    verdicts["v1"]["material_visual"]["glass"] = verdicts["v1"]["style"]["Organic"] = False
    b = T.correct_share({"v1": answers["B"]}, verdicts)
    assert (b["program"], b["style"], b["material_visual"]) == (1.0, 0.0, 0.5)
    assert T.correct_share({"v1": answers["C"]}, verdicts)["program"] == 0  # not in the vocabulary
