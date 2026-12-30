#!/usr/bin/env python3
"""Taste vectors for the result page: one vector of 448 numbers per live building, from its text, its photographs
and its city.

  build  text vector (same recipe as canonical_v2_buildings.embedding) + average SigLIP2 photo vector, each centred, with
         more than half of what the buildings of one country have in common taken away, scaled to length 1, joined in equal parts,
         reduced to 384 numbers; then a small code of 64 numbers for the city. Likes from one city share that code, so a
         person who likes a city gets it; with likes from several cities it thins out. Local files only, no paid calls.

Used to measure a possible result-page ranking (tools/reco_eval.py). Not used by the app: the ranking was not
adopted (2026-12-30, #545 / #559), so nothing loads these vectors into a database.
Measurement: docs/research/2026-12-27-recommendation-baseline.md, tools/reco_eval.py.

  python tools/reco_taste_vectors.py build --data <data dir> --gallery <building_images.jsonl> --out <folder>
"""
import argparse
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from embed_strict import make_embedding_text  # noqa: E402

SNAPSHOT = "canonical/legacy_neon_snapshot_2026q3.jsonl"
PHOTO_VECTORS = "s3_full_v1/full/emb"
TEXT_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
DIM = 384
PLACE_SHARE = 0.6     # share of the country average taken away: 0 gave three times as many one-country lists
PLACE_PRIOR = 20      # a country with few buildings loses less: n / (n + 20)
CITY_DIM = 64
CITY_SHARE = 0.17     # length of the city code in a vector of length 1: 0.25 and more gave more one-country lists
SAME_CITY = {"milan": "milano", "venice": "venezia", "lisbon": "lisboa", "turin": "torino", "florence": "firenze",
             "rome": "roma", "naples": "napoli", "munchen": "munich", "wien": "vienna", "koln": "cologne",
             "seville": "sevilla", "geneve": "geneva", "praha": "prague", "antwerpen": "antwerp",
             "bruxelles": "brussels", "gent": "ghent", "den haag": "the hague", "padua": "padova"}
JSON_COLUMNS = ("image_derived", "typology_tags", "material_visual", "architect_canonical_ids", "source_refs")


def live_buildings(data: Path) -> list[dict]:
    rows = []
    with open(data / SNAPSHOT, encoding="utf-8") as f:
        for row in map(json.loads, f):
            if row["is_publishable"] and row.get("display_cover_url"):
                for column in JSON_COLUMNS:   # the snapshot keeps these as text
                    if isinstance(row.get(column), str):
                        row[column] = json.loads(row[column])
                rows.append(row)
    return rows


def text_vectors(rows: list[dict], model: str) -> np.ndarray:
    """What SentenceTransformer.encode gives for this model: mean of the token vectors, text cut at 128 tokens."""
    import torch
    from transformers import AutoModel, AutoTokenizer

    device = "cuda" if torch.cuda.is_available() else "cpu"
    tokenizer = AutoTokenizer.from_pretrained(model)
    net = AutoModel.from_pretrained(model).to(device).eval()
    texts = [make_embedding_text(r) for r in rows]
    order = np.argsort([len(t) for t in texts])
    out = np.zeros((len(rows), DIM), np.float32)
    with torch.inference_mode():
        for start in range(0, len(rows), 256):
            pick = order[start:start + 256]
            batch = tokenizer([texts[i] for i in pick], padding=True, truncation=True, max_length=128,
                              return_tensors="pt").to(device)
            hidden, mask = net(**batch).last_hidden_state, batch.attention_mask[..., None]
            out[pick] = ((hidden * mask).sum(1) / mask.sum(1)).cpu().numpy()
    return out


def photo_vectors(ids: list[str], gallery: Path, folder: Path) -> tuple[np.ndarray, np.ndarray]:
    """Average SigLIP2 vector of each building's photographs. Picture number = line number in the gallery file."""
    at = {b: i for i, b in enumerate(ids)}
    with open(gallery, encoding="utf-8") as f:
        owner = np.array([at.get(r["canonical_bld_id"], -1) if r["medium"] == "photograph" else -1
                          for r in map(json.loads, f)])
    total, count = np.zeros((len(ids), 1152), np.float32), np.zeros(len(ids), np.int32)
    for path in sorted(folder.glob("*.npy")):
        numbers = json.loads(path.with_suffix(".index.json").read_text(encoding="utf-8"))["img_idx"]
        building = owner[numbers]
        use = building >= 0
        np.add.at(total, building[use], np.load(path)[use].astype(np.float32))
        np.add.at(count, building[use], 1)
    return total / np.maximum(count, 1)[:, None].astype(np.float32), count


def centred(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Subtract the average, scale to length 1; a building without data stays all zero."""
    has = np.linalg.norm(x, axis=1) > 0
    mean = x[has].mean(0)
    out = np.zeros_like(x)
    out[has] = x[has] - mean
    return unit(out), mean


def less_place(x: np.ndarray, country: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Take away part of the country averages of centred vectors, so that a list does not gather in one country."""
    has = np.linalg.norm(x, axis=1) > 0
    names, number = np.unique(country, return_inverse=True)
    taken = np.zeros((len(names), x.shape[1]), np.float32)
    for c in range(len(names)):
        own = x[has & (number == c)]
        if len(own):
            taken[c] = PLACE_SHARE * len(own) / (len(own) + PLACE_PRIOR) * own.mean(0)
    return unit(x - taken[number]) * has[:, None], taken


def city_names(city: str) -> list[str]:
    """"Shibuya-ku, Tokyo" -> both names, without accents and capitals, one spelling per city."""
    letters = "".join(c for c in unicodedata.normalize("NFKD", city.casefold()) if not unicodedata.combining(c))
    names = [n.strip().removesuffix(" city") for n in re.split(r"[,/()]", letters)]
    return [n for n in dict.fromkeys(SAME_CITY.get(n, n) for n in names) if n]


def city_codes(cities: list[str]) -> np.ndarray:
    """+1 and -1 from the hash of each name: one city, one code; two cities are close to unrelated. No city: all zero."""
    out = np.zeros((len(cities), CITY_DIM), np.float32)
    for i, city in enumerate(cities):
        for name in city_names(city):
            bits = np.unpackbits(np.frombuffer(hashlib.sha256(name.encode()).digest(), np.uint8)[:CITY_DIM // 8])
            out[i] += bits * np.float32(2) - 1
    return unit(out)


def unit(x: np.ndarray) -> np.ndarray:
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-9)


def join(text: np.ndarray, photo: np.ndarray, country: np.ndarray, cities: list[str]) -> dict[str, np.ndarray]:
    text_c, text_mean = centred(text)
    photo_c, photo_mean = centred(photo)
    text_c, text_place = less_place(text_c, country)
    photo_c, photo_place = less_place(photo_c, country)
    both = np.hstack([text_c, photo_c]) * np.float32(0.5 ** 0.5)
    _, directions = np.linalg.eigh((both.T @ both).astype(np.float64))
    projection = directions[:, -DIM:].astype(np.float32)
    # The averages and the projection are kept so that new buildings can be placed in the same space.
    taste = np.hstack([unit(both @ projection) * np.float32((1 - CITY_SHARE ** 2) ** 0.5), city_codes(cities) * np.float32(CITY_SHARE)])
    # 5 decimals: the app reads vectors as text, and shorter numbers are read faster.
    return dict(taste=unit(taste).round(5), text_mean=text_mean, photo_mean=photo_mean, projection=projection,
                countries=np.unique(country), text_place=text_place, photo_place=photo_place)


def sha256(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def build(args) -> dict:
    rows = live_buildings(args.data)
    ids = [r["canonical_bld_id"] for r in rows]
    text = text_vectors(rows, args.model)
    photo, count = photo_vectors(ids, args.gallery, args.data / PHOTO_VECTORS)
    country = np.array([r.get("location_country") or "" for r in rows])
    cities = [r.get("location_city") or "" for r in rows]
    args.out.mkdir(parents=True, exist_ok=True)
    np.savez(args.out / "taste_vectors.npz", ids=np.array(ids), text=text, **join(text, photo, country, cities))
    manifest = {"buildings": len(ids), "without_photograph": int((count == 0).sum()), "text_model": TEXT_MODEL,
                "inputs": {"snapshot": sha256(args.data / SNAPSHOT), "gallery": sha256(args.gallery)},
                "sha256": sha256(args.out / "taste_vectors.npz")}
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8", newline="\n")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(required=True)
    b = commands.add_parser("build")
    b.add_argument("--data", type=Path, required=True)
    b.add_argument("--gallery", type=Path, required=True)
    b.add_argument("--out", type=Path, required=True)
    b.add_argument("--model", default=TEXT_MODEL, help="model name or a local folder with the same model")
    b.set_defaults(run=build)
    args = parser.parse_args()
    result = args.run(args)
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
