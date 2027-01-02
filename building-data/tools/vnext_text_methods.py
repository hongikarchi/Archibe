#!/usr/bin/env python3
"""Compare three ways of text analysis on the same sample of new buildings (#541). No database is touched.

    python tools/vnext_text_methods.py entries --data <raw data folder> --new <folder of vnext_new_buildings.py>
    python tools/vnext_text_methods.py run --new <folder> --method A|B|C [--limit N]
    python tools/vnext_text_methods.py judge --new <folder> [--limit N]
    python tools/vnext_text_methods.py report --new <folder>

With --full, entries, run --method B and report work on all new buildings that have a description, in <folder>/text_full.

A: subscription AI (Claude Code), one building per call. B: the same, several buildings per call. C: a language model on
this computer behind llama-server (OpenAI-compatible, --server). All three get the prompt of tools/d1_enrich_codex.py,
whose vocabulary comes from core/vocab.py. The vocabulary is only asked for, never enforced, so that values outside it can
be counted. First answers are kept as they are; only a missing building is asked for again.

The judge (Codex, so another vendor than A, B and C) sees the source text, up to four pictures and the different values
without the methods' names. A, B and the judge write their tokens into one ledger; no call starts that could pass --cap.
Results go to <folder>/text100; everything resumes.

--full is the real run. Its order is fixed (order.txt of the pictures, then the buildings without pictures), so a run with
--limit 5000 and a later one without it continue each other. An answer with an empty field or a value outside the
vocabulary does not count: the next run asks for that building again, and the later answer wins. `report` also writes
texts.jsonl, one line per building. The ledger is its own; give --cap.

A and B do not use Codex as d1_enrich_codex.py does: `codex exec` always adds the personal AGENTS.md of the computer to
the prompt. It cost about 9,300 tokens per building (measured on two) and turned answers into another language.
"""
from __future__ import annotations

import argparse
import json
import random
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (str(ROOT), str(ROOT / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)

import d1_enrich_codex as d1  # noqa: E402
import vnext_s3_codex_engine as cx  # noqa: E402

METHODS = ("A", "B", "C")
VOCAB = {"program": d1.PROGRAM, "style": d1.STYLE, "color_tone": d1.COLOR_TONE, "atmosphere": d1.ATMOSPHERE}
FIELDS = (*VOCAB, "material_visual", "visual_description")
TOKEN_CAP = 700_000
SLOGAN = "Architizer - Inspiration and Tools for Architects."  # the site's own page text where a project has none
SHORT = 500  # characters; a description below this is "short"
CLAUDE_MODEL = "claude-sonnet-5-6"
JUDGE_MODEL = "gpt-6.1-sol"  # the model of the last picture run
SYSTEM = "You are a text classification function for an architecture database. Answer with the requested JSON only."
JUDGE_SYSTEM = "You are a strict, careful judge of architecture database entries. Answer with the requested JSON only.\n"

ANSWER = {"type": "object", "additionalProperties": False, "required": list(FIELDS), "properties": {
    **{f: {"type": "string"} for f in VOCAB}, "material_visual": {"type": "array", "items": {"type": "string"}},
    "visual_description": {"type": "string"}}}
_VERDICTS = {"type": "array", "items": {"type": "boolean"}}
VERDICT = {"type": "object", "additionalProperties": False, "required": ["results"], "properties": {"results": {
    "type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["n", *FIELDS],
                               "properties": {"n": {"type": "integer"}, **{f: _VERDICTS for f in FIELDS}}}}}}
JUDGE_TASK = """Below are {n} buildings. Each has its source text, a picture sheet (the attached image named there) and candidate values per field.
Judge every candidate on its own against the text and the pictures. true = a careful architect who knows this evidence would accept the value as right for this building; false = wrong, or clearly worse than another allowed value.
Several candidates of a field may be true, or none. Allowed values:
{vocab}
material_visual: true = this material is named in the text or visible in the pictures as a material of the building.
visual_description: true = nothing in it contradicts the evidence and nothing specific in it is made up.
Return {{"results":[...]}} with one object per building: n, and per field a list of booleans, one per candidate, in the candidates' order (an empty list where there is no candidate)."""


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in open(path, encoding="utf-8")] if path.exists() else []


class Ledger:
    """Append-only token count of A, B and the judge together."""

    def __init__(self, path: Path, cap: int):
        self.path, self.cap, self.lock, self.planned = path, cap, threading.Lock(), 0
        self.used = sum(r["tokens"] for r in read_jsonl(path))

    def reserve(self, tokens: int) -> bool:
        with self.lock:
            if self.used + self.planned + tokens > self.cap:
                return False
            self.planned += tokens
            return True

    def book(self, reserved: int, what: str, tokens: int) -> None:
        with self.lock:
            self.planned -= reserved
            self.used += tokens
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps({"what": what, "tokens": tokens}) + "\n")


# ---------------------------------------------------------------- the sample's texts
def length_class(text: str) -> str:
    return "none" if not text else "short" if len(text) < SHORT else "long"


def make_entry(cid: str, row: dict) -> dict:
    """The entry format of d1_enrich_codex.build_entries."""
    text = d1._clean_text(row["description"] or row["short"])  # the short one repeats the start of the long one
    text = "" if text.startswith(SLOGAN) else text
    return {"cid": cid, "primary_name": row["name"], "arch_names": [row["architect"]] if row["architect"] else [],
            "city": row["city"], "country": row["country"], "year": d1._coerce_year(row["year"]),
            "typology": ", ".join(json.loads(row["categories"] or "[]")) or None, "length_class": length_class(text),
            "descriptions": [{"source": row["source"], "text": text or (
                f"No source description was available. Classify from canonical metadata: name={row['name']}.")}]}


def cmd_entries(a) -> int:
    def connect(name: str) -> sqlite3.Connection:
        c = sqlite3.connect(f"file:{(a.data / 'curated' / name).as_posix()}?mode=ro&immutable=1", uri=True)
        c.row_factory = sqlite3.Row
        return c
    rows = {("architizer", r["id"]): dict(r) for r in connect("architizer_curated_v2_0.db").execute(
        "SELECT b.building_id id, 'architizer' source, b.preferred_name name, p.source_firm_name architect, "
        "p.location_city_raw city, p.location_country_raw country, p.completion_year_raw year, p.description, "
        "p.description_short short, p.categories_raw_json categories "
        "FROM buildings b JOIN source_projects p ON p.source_project_id = b.primary_project_id")}
    rows |= {("divisare", r["id"]): dict(r) for r in connect("divisare_metadata_v2_4.db").execute(
        "SELECT b.building_id id, 'divisare' source, b.name, NULL architect, b.location_city city, "
        "b.location_country country, b.project_year year, t.text description, NULL short, NULL categories "
        "FROM building_core_reconciled_v2_3 b LEFT JOIN article_text_versions t ON t.article_id = b.primary_article_id "
        "AND t.text_kind = 'clean_description' AND t.is_current = 1 WHERE b.is_active = 0")}
    entries = {b["vnx_id"]: make_entry(b["vnx_id"], rows[b["source"], b["source_building_id"]])
               for b in read_jsonl(a.new / "buildings.jsonl")}
    if a.full:
        order = (a.new / "order.txt").read_text(encoding="utf-8").split()
        sample = [v for v in dict.fromkeys([*order, *entries]) if entries[v]["length_class"] != "none"]
    else:
        sample = (a.new / "sample100.txt").read_text(encoding="utf-8").split()
    a.out.mkdir(exist_ok=True)
    with open(a.out / "entries.jsonl", "w", encoding="utf-8", newline="\n") as f:
        f.writelines(json.dumps(entries[v], ensure_ascii=False) + "\n" for v in sample)
    shares = {name: dict(Counter(e["length_class"] for e in group).most_common())
              for name, group in (("all", entries.values()), ("sample", [entries[v] for v in sample]))}
    (a.out / "lengths.json").write_text(json.dumps(shares, indent=1), encoding="utf-8")
    print(json.dumps(shares))
    return 0


# ---------------------------------------------------------------- the three methods
def batch_prompt(entries: list[dict]) -> str:
    """The prompt of A with its fixed part written once and the buildings one after the other."""
    rules = d1.build_prompt(entries[0]).split("\nCluster:\n")[0]
    blocks = "\n\n".join(f"### Cluster {k}\n" + d1.build_prompt(e).split("\nCluster:\n")[1].strip()
                         for k, e in enumerate(entries, 1))
    return (f"{rules}\n\nThere are {len(entries)} clusters below. Do the task for each of them on its own; never mix them. "
            'Return one JSON object {"results": [...]} with one object of the schema above per cluster, in order, '
            f"here with its cid as an extra key.\n\n{blocks}\n")


def ask_claude(prompt: str) -> dict:
    """One answer of the Claude subscription without tools, project files, personal instructions or a saved session."""
    t = time.monotonic()
    with tempfile.TemporaryDirectory() as tmp:
        out = subprocess.run(
            ["claude", "-p", "--safe-mode", "--tools", "", "--strict-mcp-config", "--disable-slash-commands",
             "--no-session-persistence", "--system-prompt", SYSTEM, "--model", CLAUDE_MODEL, "--effort", "low",
             "--output-format", "json"], input=prompt, capture_output=True, text=True, encoding="utf-8", cwd=tmp, timeout=600)
    d, _ = cx.parse_json_text(out.stdout)
    d = d or {}
    u = d.get("usage") or {}
    return {"text": d.get("result"), "seconds": round(time.monotonic() - t, 2), "output": u.get("output_tokens") or 0,
            "input": sum(u.get(k) or 0 for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")),
            "error": "" if d.get("subtype") == "success" else (out.stderr[-300:] or str(d)[:300])}


def ask_local(prompt: str, server: str) -> dict:
    body = {"messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}], "temperature": 0,
            "max_tokens": 1024, "chat_template_kwargs": {"enable_thinking": False},
            "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": ANSWER}}}
    t = time.monotonic()
    with urllib.request.urlopen(urllib.request.Request(
            f"{server}/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"}),
            timeout=300) as r:
        d = json.load(r)
    return {"text": d["choices"][0]["message"]["content"], "seconds": round(time.monotonic() - t, 2),
            "input": d["usage"]["prompt_tokens"], "output": d["usage"]["completion_tokens"], "error": ""}


def parse(text: str | None, group: list[dict]) -> dict[str, dict]:
    """{cid: answer} of one call; unknown buildings and unreadable answers are left out."""
    d, _ = cx.parse_json_text(text)
    rows = [] if d is None else d["results"] if "results" in d else [d | {"cid": group[0]["cid"]}]
    known = {e["cid"] for e in group}
    return {r["cid"]: {f: r[f] for f in FIELDS} for r in rows if r.get("cid") in known and all(f in r for f in FIELDS)}


def usable(answer: dict) -> bool:
    """Every field is filled, and the four words are in the vocabulary."""
    return (all(str(answer[f]) in v for f, v in VOCAB.items()) and isinstance(answer["material_visual"], list)
            and bool(materials(answer)) and bool(str(answer["visual_description"] or "").strip()))


def cmd_run(a) -> int:
    entries = read_jsonl(a.out / "entries.jsonl")[:a.limit]
    path = a.out / f"answers_{a.method}.jsonl"
    done = {cid for call in read_jsonl(path) for cid, x in call["answers"].items() if not a.full or usable(x)}
    todo = [e for e in entries if e["cid"] not in done]
    size = a.batch if a.method == "B" else 1
    ledger, lock, start = Ledger(a.out / "tokens.jsonl", a.cap), threading.Lock(), time.monotonic()

    def one(group: list[dict]) -> str | None:
        prompt = batch_prompt(group) if a.method == "B" else d1.build_prompt(group[0])
        guess = 1_000 + len(prompt) // 3 + 600 * len(group)
        if a.method == "C":
            r = ask_local(prompt, a.server)
        elif not ledger.reserve(guess):
            return "token cap"
        else:
            r = {"input": 0, "output": 0}
            try:
                r = ask_claude(prompt)
            finally:
                ledger.book(guess, a.method, r["input"] + r["output"])
        answers = parse(r.pop("text"), group)
        with lock, open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"asked": [e["cid"] for e in group], **r, "answers": answers}, ensure_ascii=False) + "\n")
        good = sum(not a.full or usable(x) for x in answers.values())
        return None if good == len(group) else r["error"] or "answer incomplete"

    with ThreadPoolExecutor(a.workers) as pool:
        problems = [p for p in pool.map(one, [todo[i:i + size] for i in range(0, len(todo), size)]) if p]
    print(json.dumps({"method": a.method, "asked": len(todo), "problems": problems[:5], "n_problems": len(problems),
                      "wall_seconds": round(time.monotonic() - start, 1), "tokens_used_in_total": ledger.used}))
    return 1 if problems else 0


# ---------------------------------------------------------------- blind judging
def candidates(cid: str, answers: dict[str, dict]) -> dict[str, list[str]]:
    """The different values of all methods per field, in an order that says nothing about the method."""
    out = {}
    for f in FIELDS:
        values = [v for m in METHODS for v in (materials(answers[m]) if f == "material_visual" else [answers[m][f]])]
        out[f] = sorted(set(values))
        random.Random(f"judge-{cid}-{f}").shuffle(out[f])
    return out


def materials(answer: dict) -> list[str]:
    """As d1_enrich_codex.validate_result keeps them."""
    return [str(x).strip().lower() for x in answer["material_visual"] if str(x).strip()][:6]


def picture_sheet(paths: list[Path], to: Path) -> Path:
    from PIL import Image, ImageOps
    sheet = Image.new("RGB", (768, 576), "white")
    for k, p in enumerate(paths[:4]):
        with Image.open(p) as im:
            sheet.paste(ImageOps.contain(im.convert("RGB"), (380, 284)), (k % 2 * 384 + 2, k // 2 * 288 + 2))
    sheet.save(to, quality=82)
    return to


def cover_copies(new: Path) -> dict[str, list[Path]]:
    """{building: kept copies of its best pictures, best first}"""
    import vnext_s3_full_local as engine
    from vnext_new_buildings import latest_rows
    src, out = new / "pictures", {}
    for b, rows, cover, _ in latest_rows(engine, src):
        kept = {r["img_idx"]: src / r["codex_ready"]["cover"]["path"] for r in rows
                if r["status"] == "ok" and r["codex_ready"]["cover"]}
        out[b] = [kept[x["idx"]] for x in cover["ranked"] if x["idx"] in kept]
    return out


def cmd_judge(a) -> int:
    entries = read_jsonl(a.out / "entries.jsonl")
    answers = load_answers(a.out)
    path = a.out / "verdicts.jsonl"
    done = {r["cid"] for r in read_jsonl(path)}
    ready = [e for e in entries if all(e["cid"] in answers[m] for m in METHODS)][:a.limit]
    todo = [e for e in ready if e["cid"] not in done]
    pictures = cover_copies(a.new)
    ledger, lock = Ledger(a.out / "tokens.jsonl", a.cap), threading.Lock()
    cx.INSTRUCTIONS = JUDGE_SYSTEM
    vocab = "\n".join(f"{f}: {', '.join(sorted(v))}" for f, v in VOCAB.items())

    def one(group: list[dict]) -> str | None:
        cands = [candidates(e["cid"], {m: answers[m][e["cid"]] for m in METHODS}) for e in group]
        parts = [JUDGE_TASK.format(n=len(group), vocab=vocab)]
        shown = [e["cid"] for e in group if pictures.get(e["cid"])]
        for k, (e, c) in enumerate(zip(group, cands), 1):
            facts = {x: e[x] for x in ("primary_name", "arch_names", "city", "country", "year", "typology")}
            sheet = f"Image #{shown.index(e['cid']) + 1}" if e["cid"] in shown else "none"
            parts.append(f"## Building {k}\nFacts: {json.dumps(facts, ensure_ascii=False)}\nPicture sheet: {sheet}\n"
                         f"Text: {e['descriptions'][0]['text']}\nCandidates: {json.dumps(c, ensure_ascii=False)}")
        guess = 10_000 + 3_000 * len(group)
        if not ledger.reserve(guess):
            return "token cap"
        tokens = 0
        try:
            with tempfile.TemporaryDirectory() as tmp:
                sheets = [picture_sheet(pictures[v], Path(tmp) / f"{n:02d}.jpg") for n, v in enumerate(shown, 1)]
                r = cx.run_codex("\n\n".join(parts), VERDICT, sheets, Path(tmp), JUDGE_MODEL, "low")
            tokens = r["tokens"]["total"] or 0
        finally:
            ledger.book(guess, "judge", tokens)
        d, _ = cx.parse_json_text(r["text"])
        rows = {x["n"]: x for x in (d or {}).get("results", [])}
        good = 0
        with lock, open(path, "a", encoding="utf-8") as f:
            for k, (e, c) in enumerate(zip(group, cands), 1):
                if k in rows and all(len(rows[k][x]) == len(c[x]) for x in FIELDS):
                    good += 1
                    f.write(json.dumps({"cid": e["cid"], "verdicts": {
                        x: dict(zip(c[x], rows[k][x])) for x in FIELDS}}, ensure_ascii=False) + "\n")
        return None if good == len(group) else "; ".join(r["errors"]) or "verdict incomplete"

    with ThreadPoolExecutor(a.workers) as pool:
        problems = [p for p in pool.map(one, [todo[i:i + a.judge_batch] for i in range(0, len(todo), a.judge_batch)]) if p]
    print(json.dumps({"asked": len(todo), "problems": problems[:5], "tokens_used_in_total": ledger.used}))
    return 1 if problems else 0


# ---------------------------------------------------------------- report
def load_answers(out: Path) -> dict[str, dict[str, dict]]:
    return {m: {cid: x for call in read_jsonl(out / f"answers_{m}.jsonl") for cid, x in call["answers"].items()}
            for m in METHODS}


def correct_share(answers: dict[str, dict], verdicts: dict[str, dict]) -> dict[str, float]:
    """Per field the share of judged buildings with a right value; for materials the share of right materials.
    A value outside the vocabulary is wrong whatever the judge said: the database cannot take it."""
    out = {}
    for f in FIELDS:
        marks = [verdicts[cid][f][v] and v in VOCAB.get(f, [v]) for cid in verdicts
                 for v in (materials(answers[cid]) if f == "material_visual" else [answers[cid][f]])]
        out[f] = round(sum(marks) / len(marks), 3) if marks else None
    return out


def cmd_report(a) -> int:
    answers = load_answers(a.out)
    verdicts = {r["cid"]: r["verdicts"] for r in read_jsonl(a.out / "verdicts.jsonl")}
    report = {"judged_buildings": len(verdicts), "tokens": {}}
    for r in read_jsonl(a.out / "tokens.jsonl"):
        report["tokens"][r["what"]] = report["tokens"].get(r["what"], 0) + r["tokens"]
    for m in METHODS:
        calls, got = read_jsonl(a.out / f"answers_{m}.jsonl"), answers[m]
        if not got:
            continue
        n = len(got)
        report[m] = {
            "buildings": n, "calls": len(calls), "tokens_per_building": round(sum(c["input"] + c["output"] for c in calls) / n),
            "input_per_building": round(sum(c["input"] for c in calls) / n),
            "output_per_building": round(sum(c["output"] for c in calls) / n),
            "call_seconds_per_building": round(sum(c["seconds"] for c in calls) / n, 2),
            "outside_vocabulary": {f: sum(x[f] not in v for x in got.values()) for f, v in VOCAB.items()},
            "outside_vocabulary_share": round(sum(x[f] not in v for x in got.values() for f, v in VOCAB.items()) / n / 4, 4),
            "description_not_40_to_80_words": sum(not 40 <= len(x["visual_description"].split()) <= 80 for x in got.values()),
            "correct": correct_share(got, verdicts)}
    if a.full:
        got = {cid: x for cid, x in answers["B"].items() if usable(x)}
        with open(a.out / "texts.jsonl", "w", encoding="utf-8", newline="\n") as f:
            f.writelines(json.dumps({"vnx_id": e["cid"], **got[e["cid"]]}, ensure_ascii=False) + "\n"
                         for e in read_jsonl(a.out / "entries.jsonl") if e["cid"] in got)
    (a.out / "report.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=1, ensure_ascii=False))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("entries", "run", "judge", "report"))
    ap.add_argument("--data", type=Path, help="entries: the raw data folder; it is only read")
    ap.add_argument("--new", type=Path, required=True, help="the --out folder of vnext_new_buildings.py")
    ap.add_argument("--full", action="store_true", help="all new buildings with a description instead of the sample")
    ap.add_argument("--method", choices=METHODS)
    ap.add_argument("--batch", type=int, default=10, help="run B: buildings per call")
    ap.add_argument("--limit", type=int, help="only the first N buildings")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--server", default="http://127.0.0.1:8091", help="run C: llama-server")
    ap.add_argument("--judge-batch", type=int, default=10)
    ap.add_argument("--cap", type=int, default=TOKEN_CAP, help="most tokens of A, B and the judge together")
    a = ap.parse_args(argv)
    a.out = a.new / ("text_full" if a.full else "text100")
    if (a.command == "entries" and not a.data) or (a.command == "run" and not a.method):
        ap.error("entries needs --data, run needs --method")
    if a.full and (a.command == "judge" or a.method in ("A", "C")):
        ap.error("--full is for entries, run --method B and report")
    return {"entries": cmd_entries, "run": cmd_run, "judge": cmd_judge, "report": cmd_report}[a.command](a)


if __name__ == "__main__":
    raise SystemExit(main())
