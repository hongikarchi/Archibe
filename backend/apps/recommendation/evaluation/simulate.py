"""Simulate mode: a virtual user with a hidden taste swipes through the real card
selector and convergence rules.

Persona taste = anchor building(s); it likes a card when the card's cosine to the
nearest anchor is >= tau. tau is set once per persona on the pool its tags would
produce, so `like_rate` of that pool is liked; both tag variants share it.

Every swipe, precision@10 of two rankings over one candidate set per persona (shared by
both tag variants): 'mmr' is the result page (`engine.get_top_k_mmr`), 'centroid' plain
cosine to the global centroid.

Not modelled: pool refresh (a run stops when the pool runs out), the client's
prefetch queue, action cards.
"""
import hashlib

import numpy as np
from django.conf import settings

from .. import engine
from ..taste_start import matching, session_pool, session_selector, swipe_rules
from ..taste_start.recognizer import make_tag
from ..taste_start.vocab import AXIS_VOCAB
from . import corpus, metrics, rankers

PERSONA_TYPES = ('single', 'dual', 'noisy')
TAG_VARIANTS = ('with', 'without')
RANKERS = ('mmr', 'centroid')
# Axes a taste can be stated in. Country / era / built describe facts, not the look of a building.
TAG_AXES = ('style', 'atmosphere', 'color', 'material', 'element')
NOISE_RATE = 0.10
TOP_N = 10

CAVEATS = (
    'Hidden taste lives in the same caption-embedding space the ranker uses, so this cannot detect '
    'a mismatch between photos and captions (#367 CRITICAL).',
    'precision@10 of a random ranking is about base_like_rate: compare every capture number with it.',
    'mmr is the result page ranking; centroid is plain cosine, shown for comparison.',
    'Production re-ranks the 3*k rows of the whole publishable corpus nearest the taste; here they come from the '
    'candidate set (sample + pools), so precision@10 and capture swipes depend on --negatives and are not '
    'production values.',
    'Pool refresh and the client prefetch queue are not simulated.',
)


def _unit(vec):
    vec = np.asarray(vec, dtype=float)
    norm = np.linalg.norm(vec)
    return vec / norm if norm > 0 else vec


def _similarity(vectors, anchors):
    """Cosine of each vector to its nearest anchor."""
    return (np.stack(vectors) @ np.stack(anchors).T).max(axis=1)


def _flipped(seed, persona_index, bld_id):
    digest = hashlib.md5(f'{seed}:{persona_index}:{bld_id}'.encode()).hexdigest()
    return int(digest[:8], 16) / 0x100000000 < NOISE_RATE


def _advance_phase(state, action, embedding, like_vectors, recent_actions):
    """One swipe's preference / convergence / phase update, in the order the server runs it.

    Mirrors services/swipe_service.py: the preference-vector update and round increment in
    handle_swipe_normal, then `_track_convergence`, `_enter_analyzing_if_ready` and
    `_converge_if_ready`. Keep in step with them.
    """
    rc = settings.RECOMMENDATION
    state['preference_vector'] = engine.update_preference_vector(
        state['preference_vector'], embedding.tolist(), action)
    state['current_round'] += 1

    # _track_convergence
    if state['phase'] == 'analyzing' and like_vectors:
        _, centroid = engine.compute_taste_centroids(like_vectors, state['current_round'], multimodal_floor=None)
        centroid_list = centroid.tolist()
        if state['previous_pref_vector']:
            delta_v = engine.compute_convergence(centroid_list, state['previous_pref_vector'])
            if delta_v is not None:
                state['convergence_history'].append(delta_v)
        state['previous_pref_vector'] = centroid_list
    elif state['phase'] == 'exploring':
        if state['preference_vector'] and state['previous_pref_vector']:
            delta_v = engine.compute_convergence(state['preference_vector'], state['previous_pref_vector'])
            if delta_v is not None:
                state['convergence_history'].append(delta_v)
        state['previous_pref_vector'] = list(state['preference_vector'])

    # _enter_analyzing_if_ready
    if state['phase'] == 'exploring' and swipe_rules.should_enter_analyzing(len(like_vectors)):
        state['phase'] = 'analyzing'
        state['convergence_history'] = []
        state['previous_pref_vector'] = []

    # _converge_if_ready
    window = rc.get('convergence_window', 3)
    if (state['phase'] == 'analyzing'
            and swipe_rules.convergence_floor_met(state['current_round'])
            and engine.check_convergence(
                state['convergence_history'], rc.get('convergence_threshold', 0.13), window,
                recent_actions[-window:], rc.get('convergence_min_recent_likes', 0))):
        state['phase'] = 'converged'


def first_capture(precision, threshold, window):
    """1-based first swipe of the first `window` consecutive swipes at or above `threshold`."""
    run = 0
    for swipe, value in enumerate(precision, 1):
        run = run + 1 if value is not None and value >= threshold else 0
        if run >= window:
            return swipe - window + 1
    return None


def run_persona(persona, tags, start_ids, pool_ids, pool_scores, embeddings, candidate_ids,
                max_swipes, capture_precision, capture_window, seed):
    """Swipe one persona through one pool. Pure: no DB access.

    persona = {'index', 'type', 'anchors': [unit vectors], 'tau'}. `candidate_ids` is what the
    rankings are judged on (the caller passes the same list to both tag variants).
    """
    anchors, tau = persona['anchors'], persona['tau']
    eval_ids = [i for i in dict.fromkeys(candidate_ids) if i in embeddings]
    row = {bid: n for n, bid in enumerate(eval_ids)}
    matrix = np.stack([embeddings[i] for i in eval_ids])
    truth = (matrix @ np.stack(anchors).T).max(axis=1) >= tau

    state = {'phase': 'exploring', 'current_round': 0, 'preference_vector': [],
             'previous_pref_vector': [], 'convergence_history': []}
    unseen = np.ones(len(eval_ids), dtype=bool)
    exposed, like_vectors, dislikes, actions = [], [], [], []
    precision, capture_cos = {r: [] for r in RANKERS}, []
    converged_at = None
    exhausted = False
    dislike_window = int(settings.RECOMMENDATION['taste_v2_dislike_window'])

    for swipe in range(1, max_swipes + 1):
        ctx = session_selector.build_ctx(
            pool_scores, tags, like_vectors,
            dislikes[-dislike_window:] if dislike_window > 0 else [],
            actions, None, state['current_round'])
        bid, _kind = session_selector.select_next(pool_ids, exposed, embeddings, start_ids, ctx)
        if bid is None or bid not in embeddings:
            exhausted = True
            break
        vec = embeddings[bid]
        exposed.append(bid)
        if bid in row:
            unseen[row[bid]] = False
        like = bool(_similarity([vec], anchors)[0] >= tau)
        if persona['type'] == 'noisy' and _flipped(seed, persona['index'], bid):
            like = not like
        actions.append('like' if like else 'dislike')
        if like:
            like_vectors.append({'embedding': vec, 'round': state['current_round']})
        else:
            dislikes.append(vec)
        _advance_phase(state, actions[-1], vec, like_vectors, actions)
        if converged_at is None and state['phase'] == 'converged':
            converged_at = swipe

        if like_vectors:
            centroids, centroid = engine.compute_taste_centroids(like_vectors, state['current_round'])
            candidates = np.flatnonzero(unseen)
            rows = matrix[candidates]
            rc = settings.RECOMMENDATION
            orders = {
                'mmr': rankers.mmr_order(rows, centroids, centroid, rc['top_k_results'], rc['mmr_penalty']),
                'centroid': np.argsort(-(rows @ centroid), kind='stable'),
            }
            for name in RANKERS:
                top = candidates[orders[name][:TOP_N]]
                precision[name].append(float(truth[top].mean()) if len(top) else None)
            capture_cos.append(float(_similarity([_unit(centroid)], anchors)[0]))
        else:
            for name in RANKERS:
                precision[name].append(None)
            capture_cos.append(None)

    by_ranker = {}
    for name in RANKERS:
        honest = None
        if converged_at is not None:
            at = precision[name][converged_at - 1]
            honest = bool(at is not None and at >= capture_precision)
        by_ranker[name] = {
            'swipes_to_capture': first_capture(precision[name], capture_precision, capture_window),
            'honest': honest,
            'precision': precision[name],
        }
    return {
        'rankers': by_ranker,
        'converged_at': converged_at,
        'pool_exhausted': exhausted,
        'n_swipes': len(actions),
        'like_rate': actions.count('like') / len(actions) if actions else None,
        'base_like_rate': float(truth.mean()),
        'capture_cos': capture_cos,
    }


def _summarize_cell(runs, seed):
    """Aggregate the runs of one persona type x tag variant."""
    n = len(runs)

    def distribution(values):
        counts = {}
        for value in values:
            name = 'never' if value is None else str(value)
            counts[name] = counts.get(name, 0) + 1
        return counts

    def at_swipes(series):
        return {str(i): metrics.mean_or_none([s[i - 1] for s in series if len(s) >= i]) for i in (5, 10, 15, 30)}

    def ranker_cell(name):
        rows = [r['rankers'][name] for r in runs]
        captures = [r['swipes_to_capture'] for r in rows]

        def share_by(limit):
            return metrics.mean_or_none([float(c is not None and c <= limit) for c in captures])

        return {
            'swipes_to_capture': metrics.summarize(captures, seed),
            'swipes_to_capture_distribution': distribution(captures),
            'captured_by_10': share_by(10),
            'captured_by_15': share_by(15),
            'honest_share': metrics.mean_or_none([float(r['honest']) for r in rows if r['honest'] is not None]),
            'precision_at_swipe': at_swipes([r['precision'] for r in rows]),
        }

    converged = [r['converged_at'] for r in runs]
    return {
        'n': n,
        'base_like_rate': metrics.mean_or_none([r['base_like_rate'] for r in runs]),
        'observed_like_rate': metrics.mean_or_none([r['like_rate'] for r in runs]),
        'rankers': {name: ranker_cell(name) for name in RANKERS},
        'converged_share': metrics.mean_or_none([float(c is not None) for c in converged]),
        'converged_at': metrics.summarize(converged, seed),
        'converged_at_distribution': distribution(converged),
        'pool_exhausted': sum(1 for r in runs if r['pool_exhausted']),
        'capture_cos_at_swipe': at_swipes([r['capture_cos'] for r in runs]),
    }


def _vocab_tags():
    return [make_tag(axis, value) for axis in TAG_AXES for value in AXIS_VOCAB[axis]]


def _tags_for(anchor_id, vocab_tags, rng):
    """1-3 want tags (distinct axes) that the anchor building satisfies."""
    by_axis = {}
    for tag in vocab_tags:
        if matching.score_ids([tag], [anchor_id]).get(anchor_id, 0) > 0:
            by_axis.setdefault(tag.axis, []).append(tag)
    if not by_axis:
        return []
    axes = sorted(by_axis)
    count = min(len(axes), int(rng.integers(1, 4)))
    picked = sorted(int(i) for i in rng.choice(len(axes), size=count, replace=False))
    return [by_axis[axes[i]][int(rng.integers(len(by_axis[axes[i]])))] for i in picked]


def _diverse_start_ids(all_ids, key, store, n=3):
    """Untagged start cards: `engine.get_diverse_random`'s farthest-point pick over a seeded draw
    (the engine's own draw starts from an unordered query, so it is not repeatable)."""
    drawn = corpus.seeded_sample(all_ids, min(n * 5, 100), key)
    emb = store.get(drawn)
    drawn = [i for i in drawn if i in emb]
    if not drawn:
        return []
    matrix = np.stack([emb[i] for i in drawn])
    picked = [0]
    min_sim = np.round(matrix @ matrix[0], 12)
    while len(picked) < min(n, len(drawn)):
        rest = [i for i in range(len(drawn)) if i not in picked]
        best = min(rest, key=lambda i: min_sim[i])
        picked.append(best)
        min_sim = np.minimum(min_sim, np.round(matrix @ matrix[best], 12))
    return [drawn[i] for i in picked]


def _build_pool(tags, start_ids, all_ids, key):
    """(pool_ids, pool_scores) as `session_pool.build_pool` makes them, except that the diverse
    fallback draws from `all_ids` with a seed instead of the unordered random pool."""
    target = int(settings.RECOMMENDATION['bounded_pool_target'])
    ranked = matching.ranked_pool(tags, limit=target, exclude_ids=start_ids) if tags else []
    if ranked:
        rest = [r['canonical_bld_id'] for r in ranked]
        scores = {r['canonical_bld_id']: float(r['score']) for r in ranked}
    else:
        rest = sorted(corpus.seeded_sample(all_ids, target, key, exclude_ids=start_ids))
        scores = session_pool._scores_for(tags, rest)
    scores.update(session_pool._scores_for(tags, start_ids))
    pool_ids = list(dict.fromkeys(list(start_ids) + rest))
    return pool_ids, {i: scores.get(i, 0.0) for i in pool_ids}


def _far_anchor(first_id, sample_ids, embeddings, rng):
    """A random building among the tenth of the sample farthest from `first_id`."""
    others = [i for i in sample_ids if i != first_id]
    sims = np.stack([embeddings[i] for i in others]) @ embeddings[first_id]
    far = np.argsort(sims, kind='stable')[:max(1, len(others) // 10)]
    return others[int(far[int(rng.integers(len(far)))])]


def run_simulation(personas=50, max_swipes=30, like_rate=0.66, capture_precision=0.7, capture_window=3,
                   tags='both', n_negatives=3000, seed=0, progress=lambda message: None):
    """`personas` per persona type; each runs once per tag variant. Read-only.

    A persona whose anchor matches no tag has no 'with' run.
    """
    variants = TAG_VARIANTS if tags == 'both' else (tags,)
    store = corpus.EmbeddingStore()
    sample_ids = corpus.sample_negatives(n_negatives, seed)
    progress(f'simulate: loading {len(sample_ids)} embeddings')
    embeddings = store.get(sample_ids)
    sample_ids = [i for i in sample_ids if i in embeddings]
    if len(sample_ids) < 2:
        raise ValueError('not enough publishable buildings with embeddings')
    n_personas = min(personas, len(sample_ids))
    all_ids = corpus.publishable_ids()

    vocab_tags = _vocab_tags()
    matching.score_ids(vocab_tags, sample_ids[:1])   # fetch every tag set in one query

    runs = {(t, v): [] for t in PERSONA_TYPES for v in variants}
    tagged_without = {t: [] for t in PERSONA_TYPES}   # 'without' runs of personas that also have a 'with' run
    without_tags = 0
    for index in range(n_personas):
        progress(f'simulate: persona {index + 1}/{n_personas}')
        first = sample_ids[index]
        rng = np.random.default_rng([seed, index])
        anchor_tags = _tags_for(first, vocab_tags, rng)
        without_tags += not anchor_tags
        second = _far_anchor(first, sample_ids, embeddings, rng)

        # Both pools are built whatever --tags says, so a cell's numbers do not depend on it.
        pools = {}
        key = f'{seed}:{index}:without'
        start_ids = _diverse_start_ids(all_ids, key, store)
        pools['without'] = ([], start_ids, *_build_pool([], start_ids, all_ids, key))
        if anchor_tags:
            start_ids = [m['canonical_bld_id'] for m in matching.top_matches(anchor_tags, limit=3)]
            pools['with'] = (anchor_tags, start_ids,
                             *_build_pool(anchor_tags, start_ids, all_ids, f'{seed}:{index}:with'))

        for _, _, pool_ids, _ in pools.values():
            embeddings.update(store.get(pool_ids))
        candidate_ids = list(dict.fromkeys(
            sample_ids + [i for v in TAG_VARIANTS if v in pools for i in pools[v][2]]))
        calibration_pool = pools.get('with', pools['without'])[2]
        calibration = [embeddings[i] for i in calibration_pool if i in embeddings]

        for kind in PERSONA_TYPES:
            anchors = [embeddings[first]] + ([embeddings[second]] if kind == 'dual' else [])
            persona = {'index': index, 'type': kind, 'anchors': anchors,
                       'tau': float(np.quantile(_similarity(calibration, anchors), 1 - like_rate))}
            for variant in variants:
                if variant in pools:
                    runs[(kind, variant)].append(run_persona(
                        persona, *pools[variant], embeddings, candidate_ids,
                        max_swipes, capture_precision, capture_window, seed))
                    if variant == 'without' and 'with' in pools:
                        tagged_without[kind].append(runs[(kind, variant)][-1])

    results = {kind: {v: _summarize_cell(runs[(kind, v)], seed) for v in variants} for kind in PERSONA_TYPES}
    if without_tags and 'without' in variants:
        for kind in PERSONA_TYPES:
            results[kind]['without_tagged_only'] = _summarize_cell(tagged_without[kind], seed)

    return {
        'mode': 'simulate',
        'params': {
            'personas_per_type': n_personas, 'max_swipes': max_swipes, 'like_rate': like_rate,
            'capture_precision': capture_precision, 'capture_window': capture_window,
            'tags': tags, 'negatives': n_negatives, 'seed': seed,
        },
        'personas_without_matching_tags': without_tags,
        'results': results,
        'caveats': list(CAVEATS),
    }
