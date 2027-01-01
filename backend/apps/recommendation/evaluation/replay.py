"""Replay mode: from the first k swipes of a real session, how high do the later likes rank?

Rankers, all built on `engine.compute_taste_centroids`:
  mmr           the result page (`engine.get_top_k_mmr`: max-over-centroids relevance + MMR penalty)
  centroid      plain cosine to the global centroid
  max_centroid  the swipe selector's relevance (max over centroids, no penalty)
  random        baseline
"""
import numpy as np
from django.conf import settings

from .. import engine
from ..taste_start import session_selector
from . import corpus, loaders, metrics, rankers

RANKERS = ('mmr', 'centroid', 'max_centroid', 'random')
METRICS = ('percentile_rank', 'hit_at_10', 'hit_at_50', 'auc')

CAVEATS = (
    'Only recorded SwipeEvents count; likes seeded by a Discovery promote are not replayed.',
    'Later likes come from cards the selector chose from these same sessions (exposure bias).',
    'mmr is the result page; its ranks past top_k_results (hit@50, percentile) are not shown to users.',
    'A few accounts may dominate: check sessions_per_user before reading the numbers.',
)


def _mmr_scores(matrix, centroids, global_centroid):
    """-position in the result-page order, so that higher is better like every other score."""
    rc = settings.RECOMMENDATION
    order = rankers.mmr_order(matrix, centroids, global_centroid, rc['top_k_results'], rc['mmr_penalty'])
    scores = np.empty(len(matrix))
    scores[order] = -np.arange(len(matrix))
    return scores


def _scores(matrix, n_targets, n_dislikes, like_vectors, k, floor, rng):
    """{ranker: (per target (score, negative scores), (target scores, dislike scores))}.

    Rows of `matrix`: targets, later dislikes, negatives. MMR order depends on the list, so
    each target is ranked in its own target + negatives list; AUC uses the whole list.
    """
    centroids, global_centroid = engine.compute_taste_centroids(like_vectors, k, multimodal_floor=floor)
    ctx = session_selector.SelectorCtx(like_vectors=like_vectors, current_round=k, multimodal_floor=floor)
    flat = {
        'centroid': matrix @ np.asarray(global_centroid, dtype=float),
        'max_centroid': session_selector._relevance(matrix, ctx),
        'random': rng.random(len(matrix)),
    }
    start = n_targets + n_dislikes
    out = {name: ([(s[i], s[start:]) for i in range(n_targets)], (s[:n_targets], s[n_targets:start]))
           for name, s in flat.items()}

    negatives = matrix[start:]
    per_target = []
    for i in range(n_targets):
        s = _mmr_scores(np.vstack([matrix[i:i + 1], negatives]), centroids, global_centroid)
        per_target.append((s[0], s[1:]))
    whole = _mmr_scores(matrix, centroids, global_centroid)
    out['mmr'] = (per_target, (whole[:n_targets], whole[n_targets:start]))
    return out


def _session_values(per_target, auc_sides):
    """One session's metrics for one ranker."""
    return {
        'percentile_rank': float(np.mean([metrics.percentile_rank(t, neg) for t, neg in per_target])),
        'hit_at_10': float(np.mean([metrics.hit_at(t, neg, 10) for t, neg in per_target])),
        'hit_at_50': float(np.mean([metrics.hit_at(t, neg, 50) for t, neg in per_target])),
        'auc': metrics.auc(*auc_sides),
    }


def _shown(session):
    """Everything the session was shown: swiped cards and served-but-unswiped ones."""
    return {bid for bid, _ in session['swipes']} | set(session.get('exposed_ids') or [])


def evaluate_replay(sessions, embeddings, negative_ids, prefixes, n_negatives, seed=0):
    """Pure computation. `sessions` as returned by loaders.load_sessions; `embeddings`
    {id: unit vector}; `negative_ids` a seeded sample, long enough to still hold
    `n_negatives` after removing what one session was shown.

    Every metric is first averaged within a session, then summarised across sessions.
    """
    negative_ids = [i for i in negative_ids if i in embeddings]
    out = {}
    for k in prefixes:
        values = {r: {m: [] for m in METRICS} for r in RANKERS}
        n_sessions = n_targets = 0
        for index, session in enumerate(sessions):
            swipes = session['swipes']
            like_vectors = [
                {'embedding': embeddings[bid], 'round': i}
                for i, (bid, action) in enumerate(swipes[:k])
                if action == 'like' and bid in embeddings
            ]
            seen_before = {bid for bid, _ in swipes[:k]}
            later = [(bid, action) for bid, action in swipes[k:]
                     if bid not in seen_before and bid in embeddings]
            targets = list(dict.fromkeys(bid for bid, action in later if action == 'like'))
            if not like_vectors or not targets:
                continue
            dislikes = list(dict.fromkeys(
                bid for bid, action in later if action != 'like' and bid not in targets))
            shown = _shown(session)
            negatives = [i for i in negative_ids if i not in shown][:n_negatives]
            if not negatives:
                continue
            matrix = np.stack([embeddings[i] for i in targets + dislikes + negatives])
            rng = np.random.default_rng([seed, index, k])
            scores = _scores(matrix, len(targets), len(dislikes), like_vectors, k,
                             session.get('multimodal_floor'), rng)
            for ranker in RANKERS:
                result = _session_values(*scores[ranker])
                for name in METRICS:
                    values[ranker][name].append(result[name])
            n_sessions += 1
            n_targets += len(targets)
        out[str(k)] = {
            'n_sessions': n_sessions,
            'n_targets': n_targets,
            'rankers': {r: {m: metrics.summarize(values[r][m], seed) for m in METRICS} for r in RANKERS},
        }
    return out


def run_replay(prefixes, n_negatives, seed=0, min_likes=5, since=None, exclude_users=(),
               max_per_user=None, progress=lambda message: None):
    """Load sessions and embeddings (read-only), then evaluate."""
    sessions = loaders.load_sessions(min_likes, since, exclude_users, max_per_user)
    progress(f'replay: {len(sessions)} sessions')
    shown = {bid for s in sessions for bid, _ in s['swipes']}
    longest = max((len(_shown(s)) for s in sessions), default=0)
    negative_ids = corpus.sample_negatives(n_negatives + longest, seed) if sessions else []
    store = corpus.EmbeddingStore()
    ids = sorted(shown) + negative_ids
    progress(f'replay: loading {len(ids)} embeddings')
    embeddings = store.get(ids)

    per_user = {}
    for s in sessions:
        per_user[str(s['user_id'])] = per_user.get(str(s['user_id']), 0) + 1
    progress('replay: scoring')
    return {
        'mode': 'replay',
        'params': {
            'prefixes': list(prefixes), 'negatives': n_negatives, 'seed': seed, 'min_likes': min_likes,
            'since': since.isoformat() if since else None,
            'exclude_users': sorted(exclude_users), 'max_per_user': max_per_user,
        },
        'n_sessions': len(sessions),
        'sessions_per_user': per_user,
        'shown_without_embedding': sum(1 for i in shown if i not in embeddings),
        'prefixes': evaluate_replay(sessions, embeddings, negative_ids, prefixes, n_negatives, seed),
        'caveats': list(CAVEATS),
    }
