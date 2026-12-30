"""
engine_embeddings.py -- per-building embedding cache and pool-embedding reads.
Re-exported by engine.py.
"""
from django.conf import settings

from . import engine_db as _db
from .perf_timing import stage

RC = settings.RECOMMENDATION  # shorthand for constants


_building_embedding_cache = {}             # canonical_bld_id (str) -> np.ndarray (384-dim, L2-normalized)
_BUILDING_CACHE_MAX_SIZE = RC.get('pool_embedding_cache_max_size', 5000)  # ~5MB max; configurable via RECOMMENDATION setting


def get_pool_embeddings(pool_ids):
    """
    IMP-7: Per-building-id cached embeddings. Partial-miss -> fetch only missing.

    Cache key is canonical_bld_id (str), NOT frozenset(pool_ids). Prior frozenset key
    caused full cache invalidation on every pool escalation (A4 guard adds new IDs
    -> new frozenset -> new key). Per-building-id cache is stable: escalation only
    ADDs new IDs; previously cached building embeddings are always retained.

    Returns:
        dict mapping canonical_bld_id -> np.ndarray (shape=(384,), L2-normalized).

    Side effects:
        Sets thread-local _telemetry.embedding_call_stats for SwipeView §6 telemetry.
        Caller reads via get_last_embedding_call_stats() after the call.
    """
    if not pool_ids:
        _db._telemetry.embedding_call_stats = {'requested': 0, 'cache_hits': 0, 'cache_misses': 0}
        return {}

    with stage('embeddings_partition', pool_size=len(pool_ids)):
        missing_ids = [bid for bid in pool_ids if bid not in _building_embedding_cache]

    if missing_ids:
        with stage('embeddings_sql', n=len(missing_ids)):
            rows = _db._fetch_rows_binary(
                'SELECT canonical_bld_id, embedding::real[] FROM canonical_v2_buildings'
                ' WHERE canonical_bld_id = ANY(%s::text[]) AND is_publishable = true',
                [list(missing_ids)],
            )

        with stage('embeddings_parse_normalize', n=len(rows)):
            parsed = []
            for row in rows:
                embedding = _db._parse_binary_embedding(row[1])
                if embedding is not None:
                    parsed.append((row[0], embedding))

            # Insert + FIFO eviction as one critical section: unlocked, two threads
            # could both compute `excess` and delete the same keys (KeyError).
            with _db._cache_lock:
                for bid, embedding in parsed:
                    _building_embedding_cache[bid] = embedding
                # FIFO eviction when cache exceeds max size (Python 3.7+ dict preserves insertion order)
                if len(_building_embedding_cache) > _BUILDING_CACHE_MAX_SIZE:
                    excess = len(_building_embedding_cache) - _BUILDING_CACHE_MAX_SIZE
                    for old_bid in list(_building_embedding_cache.keys())[:excess]:
                        _building_embedding_cache.pop(old_bid, None)

    # Record stats for §6 swipe telemetry (most-recent call on this thread; overwritten per call)
    _db._telemetry.embedding_call_stats = {
        'requested': len(pool_ids),
        'cache_hits': len(pool_ids) - len(missing_ids),
        'cache_misses': len(missing_ids),
    }

    with stage('embeddings_assemble', n=len(pool_ids)):
        # .get() not `in` + `[]`: a concurrent thread's eviction between the two
        # would raise KeyError.
        assembled = {}
        for bid in pool_ids:
            vec = _building_embedding_cache.get(bid)
            if vec is not None:
                assembled[bid] = vec
        return assembled


def get_last_embedding_call_stats():
    """Return stats dict for the most recent get_pool_embeddings call on THIS thread.
    Returns None if not called yet in this thread (threading.local default)."""
    stats = getattr(_db._telemetry, 'embedding_call_stats', None)
    return dict(stats) if stats else None


def clear_pool_embedding_cache():
    """Clear the per-building-id embedding cache (for testing)."""
    with _db._cache_lock:
        _building_embedding_cache.clear()
