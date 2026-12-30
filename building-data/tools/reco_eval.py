#!/usr/bin/env python3
"""Offline yardstick for the result page: a made-up person likes 6 buildings of one Divisare theme collection
(or 3 + 3 of two; also 12, where the app works with two centres). How many of the 20 buildings shown next belong to that
theme, and how often do 15 or more come from one country? "one place" uses collections named after a place instead, "one
city" those of a city: someone who does like a place must still get it. No user data.

Compares today's ranking with the ranking by taste vectors (tools/reco_taste_vectors.py build). Rules, limits and results:
docs/research/2026-12-27-recommendation-baseline.md. Collections are split in two halves by a hash of their name: make
choices on half A. Half B was opened three times on 2026-12-27; a later choice needs another judge.

  python tools/reco_eval.py --data <data dir> --vectors <folder with taste_vectors.npz> [--half A] [--seed 1] [--draws 20]
"""
import argparse
import hashlib
import re
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch
from sklearn.cluster import KMeans

sys.path.insert(0, str(Path(__file__).resolve().parent))
from reco_taste_vectors import centred, live_buildings  # noqa: E402

COLLECTIONS = "curated/divisare_metadata_v2_4.db"
ALBUMS = {"topics", "materiality", "ideas", "elements", "types", "houses", "private-interiors", "public-interiors"}
# Collections named after a place are about where, not about taste.
PLACE = re.compile(
    r"spanish|italian|portug|french|german|swiss|austria|belgi|dutch|danish|nordic|scandinav|swed|norw|finn|"
    r"british|english|irish|scot|greek|turk|polish|czech|slov|croat|serb|hungar|roman|russia|ukrain|baltic|eston|"
    r"latvi|lithuan|balkan|europ|latin|mexic|brazil|chile|argentin|peru|ecuador|colombia|uruguay|paragua|bolivia|"
    r"venezuel|canad|americ|austral|zealand|japan|korea|chin(a|ese)|taiwan|india(n)?\b|thai|vietnam|indones|asia|"
    r"afric|morocc|egypt|iran|israel|arab|middle-east|mediterr|alpin|alps|tyrol|catal|basque|galic|sicil|sardin|"
    r"venet|tuscan|roma\b|milan|paris|london|berlin|tokyo|new-york|barcelona|madrid|lisbon|porto\b|by-country|"
    r"by-city|ticino|grison|flander|flemish|iceland|luxemb|bulgar|cypr|malt|leban|georgia|amsterdam|espanol|"
    r"ital(y|ia)|turin|torino|napoli|naples|genoa|florence|vienna|zurich|basel|munich|hamburg|copenhagen|oslo|"
    r"stockholm|helsinki|moscow|istanbul|prague|budapest|warsaw|dublin|rotterdam|antwerp|brussels|bruxelles|"
    r"gent\b|lyon|marseille|bordeaux|valencia|sevill|bilbao|mallorca|menorca|ibiza|puglia|apulia|lombard|bologna|"
    r"rome\b|california|los-angeles|chicago|texas|sao-paulo|buenos|shanghai|beijing|hong-kong|seoul|singapore|"
    r"dubai|south-tyrol|trentin", re.I)
SHOWN, DECAY, TWO_CENTRES_FROM = 20, 0.05, 11      # RECOMMENDATION: top_k_results, decay_rate, min_likes_for_multimodal
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"


def collections(data: Path, rows: list[dict]) -> tuple[dict, dict, dict, np.ndarray]:
    """Theme, place and city collections of 30 to 800 live buildings, and which buildings are in any collection at all."""
    article = {int(a): i for i, r in enumerate(rows) for a in (r["source_refs"] or {}).get("divisare", [])}
    db = sqlite3.connect(f"file:{(data / COLLECTIONS).as_posix()}?mode=ro&immutable=1", uri=True)
    members, album = defaultdict(set), {}
    for ref, tag, album_slug in db.execute(
            "SELECT a.article_id, a.tag_slug, t.album_slug FROM article_tags a JOIN source_tags t USING (tag_slug)"):
        number = re.search(r"\d+", str(ref))
        building = article.get(int(number.group())) if number else None
        if building is not None:
            members[tag].add(building)
            album[tag] = album_slug
    judged = np.zeros(len(rows), bool)
    judged[list(set().union(*members.values()))] = True
    sized = {t: np.array(sorted(m)) for t, m in members.items() if 30 <= len(m) <= 800}
    return ({t: m for t, m in sized.items() if album[t] in ALBUMS and not PLACE.search(t)},
            {t: m for t, m in sized.items() if PLACE.search(t)}, {t: m for t, m in sized.items() if album[t] == "cities"}, judged)


def half(tag: str) -> str:
    return "A" if int(hashlib.sha256(tag.encode()).hexdigest(), 16) % 2 == 0 else "B"


def sessions(themes: dict, tags: list[str], draws: int, two: bool, seed: int, n: int = 6) -> tuple[np.ndarray, list[tuple]]:
    """n likes per session, oldest first, and the one or two themes they come from."""
    likes, themes_of = [], []
    for number, tag in enumerate(tags):
        for draw in range(draws):
            rng = np.random.default_rng([seed, number, draw, int(two)] + [n] * (n != 6))
            if two:
                other = tags[(number + 1 + int(rng.integers(len(tags) - 1))) % len(tags)]
                first = rng.choice(themes[tag], n // 2, replace=False)
                second = rng.choice(np.setdiff1d(themes[other], first), n // 2, replace=False)
                likes.append(np.stack([first, second], 1).ravel())
                themes_of.append((tag, other))
            else:
                likes.append(rng.choice(themes[tag], n, replace=False))
                themes_of.append((tag,))
    return np.array(likes), themes_of


def unit(x):
    return x / x.norm(dim=-1, keepdim=True).clamp_min(1e-9)


def recommend(vectors, likes, allowed, penalty, *, scaled: bool):
    """Same steps as the app's get_top_k_mmr: weighted centre of the likes, the 60 nearest by cosine, then 20 picked one
    by one with a penalty for likeness to those already picked. From 11 likes on, nearness counts to the closer of two
    KMeans centres."""
    u = unit(vectors)
    in_rerank = u if scaled else vectors      # today's code re-ranks with the unscaled vectors
    age = torch.arange(likes.shape[1] - 1, -1, -1, device=DEVICE)
    centre = unit((u[likes] * torch.exp(-DECAY * age)[None, :, None]).sum(1))
    score = (centre @ u.T).masked_fill(~allowed, -9).scatter(1, likes, -9)
    near = score.topk(SHOWN * 3, 1).indices
    x = in_rerank[near]
    if likes.shape[1] < TWO_CENTRES_FROM:
        relevance = torch.einsum("snd,sd->sn", x, centre)
    else:
        weight = np.exp(-DECAY * age.cpu().numpy())
        centres = np.stack([KMeans(n_clusters=2, random_state=42, n_init=3).fit(own, sample_weight=weight).cluster_centers_
                            for own in u[likes].double().cpu().numpy()])
        relevance = torch.einsum("snd,scd->snc", x, torch.tensor(centres, dtype=x.dtype, device=DEVICE)).amax(2)
    taken, redundancy = torch.zeros_like(relevance, dtype=torch.bool), torch.zeros_like(relevance)
    row, picks = torch.arange(len(likes), device=DEVICE), []
    for _ in range(SHOWN):
        best = (relevance - penalty * redundancy).masked_fill(taken, -1e9).argmax(1)
        taken[row, best] = True
        picks.append(near[row, best])
        redundancy = torch.maximum(redundancy, torch.einsum("snd,sd->sn", x, x[row, best]))
    return torch.stack(picks, 1)


def interval(difference: np.ndarray, theme: np.ndarray) -> tuple[float, float, float]:
    """Mean over collections and its 95 % interval, drawing whole collections again and again."""
    means = np.array([difference[theme == t].mean() for t in np.unique(theme)])
    again = means[np.random.default_rng(1).integers(len(means), size=(2000, len(means)))].mean(1)
    return means.mean(), *np.percentile(again, [2.5, 97.5])


def different(codes: np.ndarray, shown: np.ndarray) -> float:
    return float(np.mean([len(set(codes[r])) for r in shown]))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--vectors", type=Path, required=True)
    parser.add_argument("--half", choices="AB", default="A")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--draws", type=int, default=20)
    args = parser.parse_args()

    z = np.load(args.vectors / "taste_vectors.npz")
    rows = live_buildings(args.data)
    assert [r["canonical_bld_id"] for r in rows] == z["ids"].tolist(), "vectors were built from another snapshot"
    themes, places, cities, judged = collections(args.data, rows)
    text, text_c, taste = (torch.tensor(v, device=DEVICE) for v in (z["text"], centred(z["text"])[0], z["taste"].astype(np.float32)))
    methods = {"today": (text, 0.3, False), "text only, centred": (text_c, 0.1, True), "text + photographs": (taste, 0.1, True)}
    allowed = torch.tensor(judged, device=DEVICE)
    architect = np.array([str((r.get("architect_canonical_ids") or [r.get("architects_text")])[:1]) for r in rows])
    country = np.unique([str(r.get("location_country")) for r in rows], return_inverse=True)[1]

    print(f"{len(rows)} live buildings, {judged.sum()} judged; half {args.half}, seed {args.seed}")
    for title, groups, two, n in (("one taste", themes, False, 6), ("two tastes", themes, True, 6), ("one taste", themes, False, 12),
                                  ("two tastes", themes, True, 12), ("one place", places, False, 6),
                                  ("one city", cities, False, 6)):
        tags = sorted(t for t in groups if half(t) == args.half)
        likes, themes_of = sessions(groups, tags, args.draws if n == 6 else max(1, args.draws // 4), two, args.seed, n)
        theme = np.array([t[0] for t in themes_of])
        member = np.zeros((len(likes), len(rows)), bool)
        for i, names in enumerate(themes_of):
            member[i, np.concatenate([groups[t] for t in names])] = True
        print(f"\n{title}, {n} likes, {len(tags)} collections, {len(likes)} sessions, "
              f"by chance {member.sum(1).mean() / judged.sum() * SHOWN:.2f} of {SHOWN}")
        base = None
        for name, (vectors, penalty, scaled) in methods.items():
            shown = torch.cat([recommend(vectors, part, allowed, penalty, scaled=scaled)
                               for part in torch.tensor(likes, device=DEVICE).split(400)]).cpu().numpy()
            hits = np.take_along_axis(member, shown, 1).sum(1)
            base = hits if base is None else base
            mean, low, high = interval(hits - base, theme)
            most = np.array([np.bincount(country[r]).max() for r in shown])
            print(f"{name:20s} hits {hits.mean():5.2f}  vs today {mean:+.2f} [{low:+.2f}, {high:+.2f}]  no hit {100 * (hits == 0).mean():4.1f}%"
                  f"  architects {different(architect, shown):.1f}  countries {different(country, shown):.1f}"
                  f"  15+ from one country {100 * (most >= 15).mean():4.1f}%", flush=True)


if __name__ == "__main__":
    main()
