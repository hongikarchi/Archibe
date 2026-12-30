"""
engine_taste.py -- preference vector, taste centroids and taste-ranked results.
Re-exported by engine.py.
"""
import logging
import random
import numpy as np
from django.conf import settings
from sklearn.cluster import KMeans

from . import engine_db as _db
from .engine_vecmath import _cosine_sim_matrix, _silenced_kmeans_fit, _vec_to_pg, _normalize
from .engine_convergence import _apply_recency_weights, _weighted_centroid
from .engine_cards import _row_to_card, _CARD_SELECT_COLS

logger = logging.getLogger('apps.recommendation')

RC = settings.RECOMMENDATION  # shorthand for constants


def update_preference_vector(pref_vector, embedding, action):
    """
    Update preference vector based on a swipe action.
    like: pref += 0.5 * emb
    dislike: pref -= 1.0 * emb
    Returns normalized vector.
    """
    like_w    = RC['like_weight']
    dislike_w = RC['dislike_weight']
    weight    = like_w if action == 'like' else dislike_w

    if not pref_vector:
        pref_vector = [0.0] * len(embedding)

    updated = [p + weight * e for p, e in zip(pref_vector, embedding)]
    return _normalize(updated)


def farthest_point_from_pool(pool_ids, exposed_ids, pool_embeddings):
    """
    Select the pool building farthest from all exposed buildings (Gonzalez
    greedy farthest-point sampling). For each candidate, computes its cosine
    similarity to every exposed item, takes the MAXIMUM similarity (= nearest
    exposed), then returns the candidate that MINIMIZES that -- i.e., the
    candidate whose nearest exposed is farthest away. Embeddings are
    L2-normalized in get_pool_embeddings(), so np.dot is cosine similarity.

    Vectorized via NumPy batch matmul (one BLAS call) -- ~20-50x faster than
    the prior nested-loop implementation.

    Returns None if no valid (in-pool, in-embeddings, not-yet-exposed) candidates.
    Returns a random unexposed candidate if exposed_ids is empty (no anchor
    to compute distance from).
    """
    exposed_set = set(exposed_ids)
    candidate_ids = [
        bid for bid in pool_ids
        if bid not in exposed_set and bid in pool_embeddings
    ]
    if not candidate_ids:
        return None

    exposed_valid = [e for e in exposed_ids if e in pool_embeddings]
    if not exposed_valid:
        return random.choice(candidate_ids)

    C = np.stack([pool_embeddings[bid] for bid in candidate_ids])   # (N, 384)
    E = np.stack([pool_embeddings[bid] for bid in exposed_valid])   # (M, 384)

    sim = _cosine_sim_matrix(C, E)           # (N, M)
    max_sim_per_candidate = sim.max(axis=1)  # (N,) -- nearest-exposed similarity
    best_idx = int(np.argmin(max_sim_per_candidate))
    return candidate_ids[best_idx]


_centroid_cache = {}


def _centroid_cache_put(cache_key, result):
    """Clear-at-20 + insert as one critical section (thread-safe under gthread)."""
    with _db._cache_lock:
        if len(_centroid_cache) > 20:
            _centroid_cache.clear()
        _centroid_cache[cache_key] = result


def clear_centroid_cache():
    """Clear the centroid cache (for testing)."""
    with _db._cache_lock:
        _centroid_cache.clear()


def compute_taste_centroids(like_vectors, round_num, multimodal_floor=None):
    """
    Compute taste cluster centroids with recency weighting.
    Returns (list_of_centroids, global_centroid) as numpy arrays.
    Called by views.py (convergence tracking).

    Side effect: sets thread-local _telemetry.clustering_stats on every call (including
    cache hits) per IMP-10 / Spec v1.8 §6 Topic 06 telemetry requirements.
    """
    n_likes = len(like_vectors)

    cache_key = (
        tuple(
            (lv['round'], round(lv['embedding'][0], 6), round(lv['embedding'][191], 6), round(lv['embedding'][-1], 6))
            for lv in like_vectors
        ),
        round_num,
        multimodal_floor,
    )
    result = _centroid_cache.get(cache_key)   # single atomic read; `in` then `[]` races clear()
    if result is not None:
        # Re-set stats from cached extended entry (3-tuple) or recompute minimally.
        # Extended cache entries are (centroids, global_centroid, stats_dict).
        # Legacy entries (from before this change) are 2-tuples; fall through to minimal stats.
        if isinstance(result, tuple) and len(result) == 3:
            centroids, global_centroid, cached_stats = result
            _db._telemetry.clustering_stats = dict(cached_stats)
            return centroids, global_centroid
        # 2-tuple legacy cache hit: recompute stats minimally (len(centroids) is available)
        centroids, global_centroid = result
        _db._telemetry.clustering_stats = {
            'cluster_count_used': len(centroids),
            'silhouette_score': None,
            'n_likes_at_decision': n_likes,
        }
        return centroids, global_centroid

    weighted_likes = _apply_recency_weights(like_vectors, round_num, RC['decay_rate'])

    # Path 1: N=1 early return
    if len(weighted_likes) == 1:
        centroid = weighted_likes[0][0]
        centroids = [centroid]
        stats = {
            'cluster_count_used': 1,
            'silhouette_score': None,
            'n_likes_at_decision': n_likes,
        }
        _db._telemetry.clustering_stats = stats
        result = (centroids, centroid, stats)
        _centroid_cache_put(cache_key, result)
        return centroids, centroid

    like_embeddings = np.array([w[0] for w in weighted_likes])
    like_weights = np.array([w[1] for w in weighted_likes])
    global_centroid = _weighted_centroid(weighted_likes)

    if multimodal_floor is not None:
        min_likes_for_multimodal = max(2, int(multimodal_floor))
    else:
        min_likes_for_multimodal = max(
            2,
            int(RC.get('min_likes_for_multimodal', RC.get('target_swipes', 10))),
        )
    if len(weighted_likes) < min_likes_for_multimodal:
        centroids = [global_centroid]
        stats = {
            'cluster_count_used': 1,
            'silhouette_score': None,
            'n_likes_at_decision': n_likes,
        }
        _db._telemetry.clustering_stats = stats
        result = (centroids, global_centroid, stats)
        _centroid_cache_put(cache_key, result)
        return centroids, global_centroid

    # Path 2: k=min(k_clusters, N) KMeans
    k_clusters = min(RC['k_clusters'], len(weighted_likes))
    kmeans = KMeans(n_clusters=k_clusters, random_state=42, n_init=3)
    _silenced_kmeans_fit(kmeans, like_embeddings, sample_weight=like_weights)
    centroids = list(kmeans.cluster_centers_)
    stats = {
        'cluster_count_used': len(centroids),
        'silhouette_score': None,
        'n_likes_at_decision': n_likes,
    }
    _db._telemetry.clustering_stats = stats
    result = (centroids, global_centroid, stats)
    _centroid_cache_put(cache_key, result)
    return centroids, global_centroid


def get_last_clustering_stats():
    """
    Return stats dict for the most recent compute_taste_centroids call on THIS thread.
    Returns None if not called yet in this thread (threading.local default).

    Keys (always present when not None):
        cluster_count_used: int     -- actual k used (1 or 2)
        silhouette_score: None      -- kept for event payload consumers
        n_likes_at_decision: int    -- number of like vectors at clustering time

    IMP-10 sub-task A / Spec v1.8 §6 confidence_update telemetry.
    """
    stats = getattr(_db._telemetry, 'clustering_stats', None)
    return dict(stats) if stats else None


def get_top_k_mmr(
    like_vectors, exposed_ids, k=None, round_num=None,
    multimodal_floor=None,
):
    """
    Get top-k results using MMR for final recommendations.
    Uses recency-weighted K-Means centroids when round_num is provided.
    Returns list of ImageCard dicts.
    """
    if k is None:
        k = RC['top_k_results']

    if not like_vectors:
        return []

    # Use K-Means centroids with recency weighting when round_num available
    if round_num is not None:
        centroids, centroid = compute_taste_centroids(like_vectors, round_num, multimodal_floor=multimodal_floor)
        norm = np.linalg.norm(centroid)
        if norm > 0:
            centroid = centroid / norm
    else:
        like_embeddings = [np.array(lv['embedding']) for lv in like_vectors]
        centroid = np.mean(like_embeddings, axis=0)
        centroid = centroid / np.linalg.norm(centroid)
        centroids = [centroid]

    # Prepare exclusion clause
    params = []
    if exposed_ids:
        placeholders = ','.join(['%s'] * len(exposed_ids))
        exclude_sql = f'WHERE is_publishable = true AND canonical_bld_id NOT IN ({placeholders})'
        params = list(exposed_ids)
    else:
        exclude_sql = 'WHERE is_publishable = true'

    # Fetch 3*k candidates for re-ranking
    vec_str = _vec_to_pg(centroid.tolist())
    _required_cols = _CARD_SELECT_COLS
    _optional_cols = ()
    _cols = _db._build_select_columns(_required_cols, _optional_cols)
    with _db.connection.cursor() as cur:
        cur.execute(
            f'SELECT {_cols}, embedding::text FROM canonical_v2_buildings {exclude_sql} '
            f'ORDER BY embedding <=> %s::vector LIMIT %s',
            params + [vec_str, k * 3],
        )
        rows = _db._dictfetchall(cur)

    if not rows:
        return []

    # Parse embeddings (vectorised text -> float64; NOT unit-normalised on purpose:
    # the MMR math below must stay numerically equivalent (within float ulp) to the per-pair np.dot loop).
    vecs = np.stack([
        np.fromstring(row['embedding'].strip('[]'), sep=',', dtype=np.float64)
        for row in rows
    ])                                                    # (n, 384)
    n_rows = vecs.shape[0]

    # Collapse bit-identical embeddings (duplicate buildings) to one row before any
    # matrix product. BLAS mat-vec/mat-mat kernels can differ by 1 ulp between rows at
    # different positions even for identical data, which would break the exact score
    # tie (and so the first-index-wins tie-break) the per-pair np.dot loop had.
    # Computing on unique rows and expanding through `inv` keeps duplicates exactly tied.
    uniq_of = {}
    first_idx = []
    inv = np.empty(n_rows, dtype=np.intp)
    for i in range(n_rows):
        u = uniq_of.setdefault(vecs[i].tobytes(), len(uniq_of))
        if u == len(first_idx):
            first_idx.append(i)
        inv[i] = u
    uvecs = vecs[first_idx]                                   # (u, 384), row u == unique id u

    # Relevance (multi-modal: max cosine over all centroids) is constant per
    # candidate -- compute once for the whole candidate matrix.
    relevance = (uvecs @ np.stack(centroids).T).max(axis=1)[inv]    # (n,)
    penalty = RC['mmr_penalty']

    # First pick: best relevance. Original scan started at best_relevance=-1 with
    # strict '>' (first index wins ties; index 0 if nothing beats -1).
    best_idx = int(np.argmax(relevance)) if relevance.max() > -1 else 0
    selected_idx = [best_idx]

    # Greedy MMR for the remaining items. redundancy = max(0, max sim to selected),
    # kept as a running vector updated with one mat-vec per pick.
    available = np.ones(n_rows, dtype=bool)
    available[best_idx] = False
    redundancy = np.maximum(0.0, (uvecs @ uvecs[inv[best_idx]])[inv])
    while len(selected_idx) < k and available.any():
        scores = np.where(available, relevance - penalty * redundancy, -np.inf)
        best_idx = int(np.argmax(scores))     # first max wins == strict '>' scan
        selected_idx.append(best_idx)
        available[best_idx] = False
        redundancy = np.maximum(redundancy, (uvecs @ uvecs[inv[best_idx]])[inv])

    selected = [rows[i] for i in selected_idx]

    # Convert to ImageCard format
    return [_row_to_card(row) for row in selected]


def taste_ranked_page(v_taste, exclude_ids, limit, offset):
    """
    Cosine-rank all buildings against v_taste, skipping exclude_ids,
    and return one page.
    """
    _required_cols = _CARD_SELECT_COLS
    _optional_cols = ()
    _cols = _db._build_select_columns(_required_cols, _optional_cols)

    exclude = [bid for bid in (exclude_ids or []) if isinstance(bid, str)]
    try:
        with _db.connection.cursor() as cur:
            # 2026-05-27 perf: drop CTE barrier — direct ORDER BY ... LIMIT lets planner
            # use a top-K heap scan (O(N) vs O(N log N) for k=12 vs N≈37k publishable).
            cur.execute(
                f'SELECT {_cols}, embedding <=> %s::vector AS score'
                f' FROM canonical_v2_buildings'
                f' WHERE is_publishable = true AND canonical_bld_id <> ALL(%s::text[])'
                f' ORDER BY embedding <=> %s::vector ASC'
                f' OFFSET %s LIMIT %s',
                [_vec_to_pg(v_taste), exclude, _vec_to_pg(v_taste), int(offset), int(limit)],
            )
            rows = _db._dictfetchall(cur)
    except Exception as exc:
        logger.warning('taste_ranked_page: pgvector query failed (%s)', exc)
        return []

    return [_row_to_card(r) for r in rows]
