"""
engine_pools.py -- swipe candidate pools: random, filter-bounded, taste-seeded.
Re-exported by engine.py.
"""
import hashlib
import json
import logging
import random
import threading
import time as _time
import numpy as np
from django.conf import settings
from django.core.cache import cache
from django.db import connections as _connections

from . import engine_db as _db
from . import engine_embeddings as _emb
from .perf_timing import stage
from .engine_vecmath import _finite_unit_vector, _parse_embedding_text, _cosine_sim_matrix, _vec_to_pg
from .engine_filters import _build_required_slate_where, _build_score_cases

logger = logging.getLogger('apps.recommendation')

RC = settings.RECOMMENDATION  # shorthand for constants


# ── Phase-Aware Algorithm (PRD v4.0) ──────────────────────────────────────────────

_random_pool_cache: dict = {'ids': None, 'fetched_at': 0.0}
_RANDOM_POOL_TTL = 1800  # 30 min — Make-DB rebuilds are infrequent


def _random_pool(target):
    """Fallback: random pool when no filters are provided.

    Two-query pattern (Finding #14a) preserved on cache miss: fetch all
    publishable IDs from the buildings DB once per TTL window, sample in
    Python, return.

    PERF-3 caching: the full ID list is cached for _RANDOM_POOL_TTL seconds.
    Cache miss = SQL fetch (~1 s on Singapore Neon); hit = ~5 ms in-process
    sample. Make-DB ownership rule still holds (read-only access only).

    Multi-worker: each worker has an independent in-process cache. Initial
    requests per worker pay the SQL cost; subsequent hits within 30 min are
    free per worker. Process restart clears cache. Stale Make-DB rebuilds
    produce slightly stale random samples for <=30 min — acceptable given
    infrequent Make-DB cadence.
    """
    now = _time.time()
    _cache = _random_pool_cache
    expired = (now - _cache['fetched_at']) > _RANDOM_POOL_TTL
    if _cache['ids'] is None:
        _refresh_random_pool_ids()          # nothing cached: synchronous
    elif expired:
        _refresh_random_pool_async()        # stale-while-revalidate
    all_ids = _cache['ids'] or []
    return random.sample(all_ids, min(target, len(all_ids))) if all_ids else []


def _refresh_random_pool_ids():
    """Fetch every publishable id and store it in the cache (blocking)."""
    with stage('random_pool_sql_refresh'):
        with _db.connection.cursor() as cur:
            cur.execute(
                'SELECT canonical_bld_id FROM canonical_v2_buildings'
                ' WHERE is_publishable = true',
            )
            ids = [row[0] for row in cur.fetchall()]
    _random_pool_cache['ids'] = ids
    _random_pool_cache['fetched_at'] = _time.time()


_random_pool_refreshing = threading.Lock()   # held while a refresher runs


def _refresh_random_pool_async():
    """Start at most one background refresh; the caller keeps the stale list."""
    if not _random_pool_refreshing.acquire(blocking=False):
        return

    def _run():
        try:
            _refresh_random_pool_ids()
        except Exception as exc:
            logger.warning('random pool background refresh failed (%s)', exc)
        finally:
            try:
                _connections.close_all()
            finally:
                _random_pool_refreshing.release()

    try:
        threading.Thread(target=_run, name='random-pool-refresh', daemon=True).start()
    except Exception as exc:
        _random_pool_refreshing.release()
        logger.warning('random pool refresher failed to start (%s)', exc)


def clear_random_pool_cache():
    """Clear the random pool ID cache (for testing). Forces re-fetch."""
    _random_pool_cache['ids'] = None
    _random_pool_cache['fetched_at'] = 0.0


# ── Tier 1 Pool Cache (PERF-3 Step 4) ────────────────────────────────────────
# Caches the (pool_ids, pool_scores) result of create_bounded_pool for the
# same (filters, filter_priority, seed_ids, v_initial) inputs.
# exclude_ids is NOT in the key — it is per-session state (already-exposed cards)
# applied at filter time after cache fetch.
# Per-worker (LocMemCache). Process restart clears. TTL mirrors _RANDOM_POOL_TTL.

_TIER1_POOL_CACHE_TTL = 1800  # 30 min, mirrors random pool TTL


def _tier1_cache_key(filters, filter_priority, seed_ids, v_initial):
    """Stable cache key from the cacheable inputs to create_pool_with_relaxation Tier 1."""
    filters_json = json.dumps(filters or {}, sort_keys=True, default=str)
    fp_json = json.dumps(list(filter_priority or []))
    seeds_json = json.dumps(list(seed_ids or []))
    if v_initial:
        v_hash = hashlib.sha1(
            json.dumps([float(x) for x in v_initial]).encode()
        ).hexdigest()[:12]
    else:
        v_hash = 'none'
    raw = f'{filters_json}|{fp_json}|{seeds_json}|{v_hash}'
    return 'tier1_pool:' + hashlib.sha1(raw.encode()).hexdigest()[:24]


def clear_tier1_pool_cache_key(filters, filter_priority, seed_ids, v_initial=None):
    """Explicitly invalidate a single Tier 1 cache entry (for testing)."""
    cache.delete(_tier1_cache_key(filters, filter_priority, seed_ids, v_initial))


def create_pool_with_relaxation(
    filters, filter_priority, seed_ids,
    exclude_ids=None, target=None, start_tier=1,
    v_initial=None,
):
    """
    Run 3-tier pool creation with relaxation fallback.

    Tier 1: full filter (create_bounded_pool with filters as-is).
    Tier 2: drop geographic + numeric (location_country, year_min, year_max, min_area, max_area).
    Tier 3: random pool (_random_pool(target)).

    exclude_ids: canonical_bld_ids to remove from the result (e.g., already-exposed). Default None.
    start_tier: starting tier (1, 2, or 3). Used by pool exhaustion guard to escalate from
                session's current tier.
    v_initial: optional float list. Only part of the Tier 1 cache key (callers with
               different vectors do not share a cached pool); it does not affect ranking.

    Returns (pool_ids, pool_scores, tier_used).
    Returns ([], {}, 0) if even tier 3 produces no candidates after exclude (unrecoverable).
    """
    if target is None:
        target = RC['bounded_pool_target']
    exclude_set = set(exclude_ids or [])

    # Tier 1 — cache-aware (PERF-3 Step 4)
    # exclude_ids not in key: per-session state applied after cache fetch.
    if start_tier <= 1:
        _t1_key = _tier1_cache_key(filters, filter_priority, seed_ids, v_initial)
        _cached = cache.get(_t1_key)
        if _cached is not None:
            with stage('pool_tier_1_cache_hit'):
                cached_pool_ids, cached_pool_scores = _cached
                filtered_ids = [bid for bid in cached_pool_ids if bid not in exclude_set]
            if filtered_ids:
                filtered_scores = {bid: s for bid, s in cached_pool_scores.items() if bid not in exclude_set}
                return filtered_ids, filtered_scores, 1
        with stage('pool_tier_1_cache_miss', filter_count=len(filters or {})):
            pool_ids, pool_scores = create_bounded_pool(
                filters or {}, filter_priority, seed_ids, target=target,
            )
        cache.set(_t1_key, (pool_ids, dict(pool_scores)), _TIER1_POOL_CACHE_TTL)
        filtered_ids = [bid for bid in pool_ids if bid not in exclude_set]
        if filtered_ids:
            filtered_scores = {bid: s for bid, s in pool_scores.items() if bid not in exclude_set}
            return filtered_ids, filtered_scores, 1

    # Tier 2
    if start_tier <= 2:
        relaxed = {k: v for k, v in (filters or {}).items()
                   if k not in ('location_country', 'location_city', 'year_min', 'year_max', 'min_area', 'max_area')}
        if relaxed and relaxed != (filters or {}):
            relaxed_priority = [k for k in (filter_priority or []) if k in relaxed]
            with stage('pool_tier_2', filter_count=len(relaxed)):
                pool_ids, pool_scores = create_bounded_pool(
                    relaxed, relaxed_priority, seed_ids, target=target,
                )
                filtered_ids = [bid for bid in pool_ids if bid not in exclude_set]
            if filtered_ids:
                filtered_scores = {bid: s for bid, s in pool_scores.items() if bid not in exclude_set}
                return filtered_ids, filtered_scores, 2

    # Tier 3 — random pool (random fallback is relevance-blind)
    with stage('pool_tier_3_random'):
        pool_ids = [bid for bid in _random_pool(target) if bid not in exclude_set]
    if pool_ids:
        return pool_ids, {}, 3
    return [], {}, 0


def _mmr_downsample(relevance, emb_matrix, k, penalty):
    """Greedy MMR selection of k row indices.

    score_i = relevance_i - penalty * max_{j in selected} cos(i, j)
    First pick = highest relevance. Rows of emb_matrix are L2-normalized, so the
    dot product is cosine similarity. Returns indices in selection order.
    """
    n = len(relevance)
    k = min(k, n)
    if k <= 0:
        return []
    relevance = np.asarray(relevance, dtype=np.float64)
    max_sim = np.zeros(n, dtype=np.float64)   # nearest-selected similarity (0 = none yet)
    taken = np.zeros(n, dtype=bool)
    selected = []
    for _ in range(k):
        score = relevance - penalty * max_sim
        score[taken] = -np.inf
        best = int(np.argmax(score))
        selected.append(best)
        taken[best] = True
        sim = _cosine_sim_matrix(emb_matrix, emb_matrix[best:best + 1])[:, 0]
        np.maximum(max_sim, sim, out=max_sim)
    return selected


def create_taste_seeded_pool(v_initial, seed_ids, exclude_ids=None, target=None):
    """
    Promote-to-taste pool: pgvector HNSW neighbours of the Discovery preference
    vector, down-sampled for diversity. Relies on hnsw.iterative_scan=strict_order
    (buildings startup option, settings._HNSW_STARTUP_OPTION) so the post-filtered
    LIMIT returns full rows -- keep BUILDINGS_DB_HOST on the direct endpoint.

    Unlike create_pool_with_relaxation({}, ...), which returns a uniformly random
    pool when no filters are given (the seed / v_initial are ignored), this
    queries the buildings DB ORDER BY embedding <=> v_initial. It does not touch
    the regular search -> session-create pool path.

    Steps:
      1. One HNSW query: top overfetch*target publishable neighbours, excluding
         exclude_ids and seed_ids (already seen in Discovery).
      2. Greedy MMR down-sample of the neighbours so the swipe phase does not
         get a near-duplicate cluster.
      3. A small exploration slice (taste_pool_random_fraction, default 20%) of
         uniformly random publishable buildings (cached id list; their
         embeddings are fetched in the SAME query via UNION ALL), so the swipe
         phase can still discover taste outside the neighbourhood.
      4. Seed injection per create_bounded_pool semantics: seeds prepended with
         score 1.1 (the caller marks them exposed, so they are never served).
      5. Neighbour + random-slice embeddings (binary float4[] transfer) are written
         into the pool-embedding cache, so the caller's
         get_pool_embeddings(pool_ids) is a full cache hit.

    Returns (pool_ids, pool_scores). Raises on SQL failure (caller falls back).
    Total pool size never exceeds target (seeds included) unless seeds alone do.
    """
    if target is None:
        target = RC['bounded_pool_target']
    if v_initial is None or len(v_initial) != 384:
        raise ValueError('create_taste_seeded_pool: v_initial must be a 384-dim vector')

    seed_list = list(dict.fromkeys(seed_ids or []))
    exclude_list = list(dict.fromkeys(list(exclude_ids or []) + seed_list))
    overfetch = max(1, int(RC.get('taste_pool_overfetch', 3)))
    penalty = float(RC.get('taste_pool_mmr_penalty', 1.0))
    random_fraction = min(max(float(RC.get('taste_pool_random_fraction', 0.2)), 0.0), 1.0)
    k_fetch = target * overfetch
    vec_str = _vec_to_pg(v_initial)

    n_pick = max(0, target - len(seed_list))
    n_random = int(round(n_pick * random_fraction))
    n_near = n_pick - n_random

    # Exploration slice candidates are drawn BEFORE the query (cached id list, no
    # SQL) so their embeddings ride in the same round-trip as the HNSW neighbours.
    # A few spare candidates absorb collisions with the near picks (~3% each).
    random_cands = []
    _t_random = 0.0
    if n_random > 0:
        _t0 = _time.perf_counter()
        try:
            sample = _random_pool(2 * n_random + len(exclude_list))
        except Exception as exc:
            logger.warning('create_taste_seeded_pool: random slice failed (%s)', exc)
            sample = []
        _t_random = _time.perf_counter() - _t0
        ex_set = set(exclude_list)
        random_cands = [b for b in dict.fromkeys(sample) if b not in ex_set][
            :n_random + n_random // 4 + 4]

    # Embeddings ship as float4[] in BINARY result format (~1.5 KB/row) instead of
    # vector::text (~8 KB/row): the HNSW scan is ~15 ms server-side, the wire
    # transfer of text embeddings was the whole cost.
    cols = 'canonical_bld_id, embedding::real[]'
    sql = (
        f'(SELECT {cols}, (1 - (embedding <=> %s::vector)) AS relevance, true AS near'
        ' FROM canonical_v2_buildings'
        ' WHERE is_publishable = true'
    )
    params = [vec_str]
    if exclude_list:
        sql += ' AND canonical_bld_id <> ALL(%s::text[])'
        params.append(exclude_list)
    sql += ' ORDER BY embedding <=> %s::vector LIMIT %s)'
    params.extend([vec_str, k_fetch])
    if random_cands:
        sql += (
            f' UNION ALL (SELECT {cols}, (1 - (embedding <=> %s::vector)) AS relevance, false AS near'
            ' FROM canonical_v2_buildings'
            ' WHERE is_publishable = true AND canonical_bld_id = ANY(%s::text[]))'
        )
        params.extend([vec_str, random_cands])

    _t_fetch = _time.perf_counter()
    with stage('taste_pool_hnsw_sql', target=target, k_fetch=k_fetch):
        rows = _db._fetch_rows_binary(sql, params)
    _t_parse = _time.perf_counter()

    ids, rel, embs = [], [], []
    ids_set = set()
    all_embs = {}                     # every parsed row (near + random slice) -> embedding
    for row in rows:
        bid, raw_emb, relevance = row[0], row[1], row[2]
        is_near = row[3] if len(row) > 3 else True
        emb = _parse_embedding_text(raw_emb) if isinstance(raw_emb, str) else (
            _finite_unit_vector(np.asarray(raw_emb, dtype=np.float64)) if raw_emb is not None else None)
        if emb is None:
            continue
        all_embs.setdefault(bid, emb)
        if is_near and bid not in ids_set:
            ids_set.add(bid)
            ids.append(bid)
            rel.append(float(relevance))
            embs.append(emb)

    if not ids:
        # No usable neighbours (e.g. embeddings unparseable): let the caller fall back.
        raise RuntimeError('create_taste_seeded_pool: HNSW query returned no usable neighbours')

    _t_mmr = _time.perf_counter()
    with stage('taste_pool_mmr', n_candidates=len(ids), n_pick=n_pick):
        near_picked = _mmr_downsample(rel, np.stack(embs), n_pick, penalty)
    _t_end = _time.perf_counter()
    logger.info(
        'taste_pool_timing random_pool_ms=%.1f fetch_ms=%.1f parse_ms=%.1f mmr_ms=%.1f rows=%d',
        _t_random * 1000, (_t_parse - _t_fetch) * 1000,
        (_t_mmr - _t_parse) * 1000, (_t_end - _t_mmr) * 1000, len(rows),
    )

    random_ids = []
    if n_random > 0:
        taken = {ids[i] for i in near_picked[:n_near]}
        random_ids = [b for b in random_cands if b not in taken and b in all_embs][:n_random]
    # Random slice came up short -> take more nearest-diverse picks instead.
    near_picked = near_picked[:n_near + (n_random - len(random_ids))]

    pool_ids = [ids[i] for i in near_picked]
    pool_scores = {ids[i]: rel[i] for i in near_picked}
    pool_ids.extend(random_ids)
    pool_ids = list(dict.fromkeys(pool_ids))   # defensive: random slice vs shortfall picks

    # Cache every embedding the pool needs (near picks + random slice) so the
    # caller's get_pool_embeddings(pool_ids) is a full cache hit.
    with _db._cache_lock:
        for bid in pool_ids:
            emb = all_embs.get(bid)
            if emb is not None:
                _emb._building_embedding_cache[bid] = emb
        if len(_emb._building_embedding_cache) > _emb._BUILDING_CACHE_MAX_SIZE:
            excess = len(_emb._building_embedding_cache) - _emb._BUILDING_CACHE_MAX_SIZE
            for old_bid in list(_emb._building_embedding_cache.keys())[:excess]:
                _emb._building_embedding_cache.pop(old_bid, None)

    for sid in reversed(seed_list):
        pool_ids.insert(0, sid)
        pool_scores[sid] = 1.1
    return pool_ids, pool_scores


def create_bounded_pool(filters, filter_priority=None, seed_ids=None, target=None):
    """
    Create a bounded pool of building IDs with weighted scoring.
    Each building matching at least one filter is included, ranked by score.
    Returns tuple: (pool_ids, pool_scores) where pool_scores is {canonical_bld_id: score}.

    Scores are floats in [0, 1] from the CASE-WHEN filter SQL.
    Seeded canonical_bld_ids (if provided) get score 1.1, placing them above max.
    """
    if target is None:
        target = RC['bounded_pool_target']

    if not filters:
        with stage('execute_pool_sql_random', target=target):
            result = _random_pool(target)
        return result, {}

    priority = filter_priority or list(filters.keys())
    n = len(priority)
    weights = {key: n - i for i, key in enumerate(priority)}

    with stage('build_filter_sql', n_filters=len(filters)):
        cases, params, total_weight = _build_score_cases(filters, weights)
    if not cases:
        return _random_pool(target), {}

    # F3: build hard WHERE clauses for required-slate fields (user-explicit intent).
    _slate_clauses, _slate_params = _build_required_slate_where(filters)
    _slate_where_sql = (' AND ' + ' AND '.join(_slate_clauses)) if _slate_clauses else ''

    score_sql = '((' + ' + '.join(cases) + ')::float / ' + str(total_weight) + ')'
    sql = (
        'SELECT canonical_bld_id, (' + score_sql + ') AS relevance_score'
        ' FROM canonical_v2_buildings'
        ' WHERE is_publishable = true'
        + _slate_where_sql
        + ' AND (' + score_sql + ') > 0'
        ' ORDER BY relevance_score DESC, RANDOM()'
        ' LIMIT %s'
    )
    with stage('execute_pool_sql', target=target):
        with _db.connection.cursor() as cur:
            cur.execute(sql, params + _slate_params + params + [target])
            rows = cur.fetchall()

    with stage('process_scores', n_rows=len(rows)):
        pool_ids = [row[0] for row in rows]
        pool_scores = {row[0]: float(row[1]) for row in rows}

    if seed_ids:
        with stage('seed_inject', n_seeds=len(seed_ids)):
            for sid in seed_ids:
                if sid not in pool_scores:
                    pool_ids.insert(0, sid)
                pool_scores[sid] = 1.1

    return pool_ids, pool_scores
