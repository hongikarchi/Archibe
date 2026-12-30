"""
engine.py -- Recommendation algorithm using pgvector.

All DB access is raw SQL against `canonical_v2_buildings` (owned by Make DB).
Hard rules:
  - Use `canonical_bld_id` everywhere (TEXT PK like 'bld_000344'); never use
    a language-dependent field for identity.
  - Every building query is gated by `is_publishable = true` (39/39,776 rows are
    non-publishable per make-db's `publishability_reasons[]`). _build_filter_sql
    always emits at least this clause.
  - Embeddings are pre-computed VECTOR(384); SentenceTransformers is NOT a
    runtime dep of Make Web.
  - Image URLs are full source-CDN URLs (Divisare/etc.). R2 composition is no
    longer used. `covers_by_type` JSONB allows per-focus cover selection.
"""
import hashlib
import json
import random
import logging
import threading
import time as _time
import numpy as np
from django.conf import settings
from django.core.cache import cache
from django.db import connections as _connections
from sklearn.cluster import KMeans

from .perf_timing import stage
from .engine_vecmath import (  # noqa: F401  (re-export + KEEP-fn bare-call resolution)
    _finite_unit_vector, _parse_embedding_text, _cosine_sim_matrix,
    _silenced_kmeans_fit, _vec_to_pg, _normalize,
)
from .engine_convergence import (  # noqa: F401
    _apply_recency_weights, _weighted_centroid, compute_convergence,
    _recent_like_count, check_convergence, compute_confidence,
)
from .engine_filters import (  # noqa: F401
    _build_filter_sql, _build_required_slate_where, _build_score_cases,
    _build_idf_score_cases, _REQUIRED_SLATE_FIELDS_SET,
)
from .engine_cards import (  # noqa: F401
    _row_to_card, _card_cache_key, _CARD_CACHE_SCHEMA, _CARD_SELECT_COLS,
)


class _EngineConnectionProxy:
    """Thread-local-safe proxy for connections['buildings'].

    All raw SQL in engine.py queries canonical_v2_buildings (Make DB owned).
    Re-resolves connections['buildings'] on every attribute access so
    background threads get their own thread-local wrapper.
    """

    def __getattr__(self, name):
        return getattr(_connections['buildings'], name)


connection = _EngineConnectionProxy()

logger = logging.getLogger('apps.recommendation')

RC = settings.RECOMMENDATION  # shorthand for constants

_building_embedding_cache = {}             # canonical_bld_id (str) -> np.ndarray (384-dim, L2-normalized)
_BUILDING_CACHE_MAX_SIZE = RC.get('pool_embedding_cache_max_size', 5000)  # ~5MB max; configurable via RECOMMENDATION setting
_centroid_cache = {}
# gthread (PERF-ROUND2): request threads in one worker share the two dict caches
# above. Single dict ops are GIL-atomic, but check-then-act sequences (FIFO
# evict, clear-at-20, `in` then `[]`) are not -- serialise the compound mutations.
_cache_lock = threading.Lock()
_AVAILABLE_COLUMNS = None                  # frozenset of column names in canonical_v2_buildings; None = not yet probed

# Per-thread telemetry storage (Finding #17).
# Previously module-level globals; concurrent gunicorn threads would corrupt each
# other's stats. threading.local() gives each request-thread its own copy so reads
# always reflect the call made on THIS thread, not a concurrent request's call.
_telemetry = threading.local()             # attrs: embedding_call_stats, clustering_stats


# ── Schema-probe helpers ──────────────────────────────────────────────────────

def _get_available_columns():
    """Probe canonical_v2_buildings columns once at first successful call. Module-cached
    for process lifetime after a successful probe. Used to build forward-compatible
    SELECT clauses that gracefully degrade when optional columns (e.g. divisare_*)
    are absent from the dev DB schema.

    Thread-safety: two threads racing here is benign — both would issue the same
    idempotent information_schema query and assign the same frozenset. No lock needed.

    Cache policy: only cached on success. On probe failure (DB unreachable, schema
    not ready, etc.) _AVAILABLE_COLUMNS remains None so the next call retries.
    This avoids permanently poisoning the probe state on a transient startup error.

    Returns frozenset of column names, or None if probe failed (caller treats
    None as "include all optional columns" — legacy fail-loud behavior).
    """
    global _AVAILABLE_COLUMNS
    if _AVAILABLE_COLUMNS is not None:
        return _AVAILABLE_COLUMNS
    try:
        with connection.cursor() as cur:
            cur.execute(
                "SELECT column_name FROM information_schema.columns"
                " WHERE table_name = 'canonical_v2_buildings'"
            )
            cols = frozenset(r[0] for r in cur.fetchall())
            if cols:
                _AVAILABLE_COLUMNS = cols
            return _AVAILABLE_COLUMNS
    except Exception:
        # Probe failed — return None; caller will include all optional columns
        # (matches pre-robustness legacy behavior: fail-loud on next real SELECT).
        return None


def _build_select_columns(required, optional=()):
    """Build a comma-separated column list for SELECT.

    `required` columns are always included. `optional` columns are filtered
    against the DB schema (only included when the probe found them present).
    When the probe returns None (failed or schema empty), all candidates are
    included so the real SQL query fails loudly — same as pre-robustness behavior.

    Security note: column names in `cols` come from information_schema (DB-provided
    identifiers) filtered against the caller-supplied `optional` whitelist. No user
    input flows into the SELECT clause; SQL injection is not a concern here.
    """
    cols = _get_available_columns()
    if cols is None:
        # Probe failed or not yet available — include everything (legacy behavior,
        # fail-loud on real SELECT if column absent).
        return ', '.join(list(required) + list(optional))
    # Include all required; filter optional by availability.
    actual = list(required) + [c for c in optional if c in cols]
    return ', '.join(actual)


def clear_available_columns_cache():
    """Reset the schema-probe cache (for testing). Forces re-probe on next call."""
    global _AVAILABLE_COLUMNS
    _AVAILABLE_COLUMNS = None


# ── Helpers ───────────────────────────────────────────────────────────────────

def _dictfetchall(cursor):
    """Return all rows from cursor as list of dicts."""
    cols = [c[0] for c in cursor.description]
    return [dict(zip(cols, row)) for row in cursor.fetchall()]


# ── Public API ────────────────────────────────────────────────────────────────

def get_diverse_random(n=10, filters=None):
    """
    Select n maximally diverse buildings from candidates.
    Uses greedy farthest-point sampling on cosine distance.
    Returns list of ImageCard dicts.
    """
    where, params = _build_filter_sql(filters)
    _required_cols = _CARD_SELECT_COLS
    _optional_cols = ()
    _cols = _build_select_columns(_required_cols, _optional_cols)
    # Two-query pattern: ID-only fetch first (no embedding column, no sort over
    # full corpus), then Python random.sample, then full-row fetch for the sample
    # only.  This avoids an ORDER BY RANDOM() sort over the entire publishable
    # corpus (~39k rows) on unfiltered or lightly-filtered calls.
    # (Audit finding #2.7: stale comment claimed this was already fixed — it wasn't.)
    with connection.cursor() as cur:
        cur.execute(
            f'SELECT canonical_bld_id FROM canonical_v2_buildings {where}',
            params,
        )
        all_ids = [row[0] for row in cur.fetchall()]

    if not all_ids:
        return []

    # Python random.sample — no PG sort over full corpus
    sample_size = min(n * 5, 100, len(all_ids))
    sampled_ids = random.sample(all_ids, sample_size)

    # Second query: fetch full rows for sampled IDs only.
    # Must gate on is_publishable = true: between query 1 and query 2 a row
    # could theoretically be unpublished (per CLAUDE.md every building query gates
    # on is_publishable = true, regardless of how the ID set was obtained).
    with connection.cursor() as cur:
        cur.execute(
            f'SELECT {_cols}, embedding::text FROM canonical_v2_buildings'
            f' WHERE canonical_bld_id = ANY(%s) AND is_publishable = true',
            [sampled_ids],
        )
        rows = _dictfetchall(cur)

    # Postgres ANY(...) returns rows in PK/index order — reorder to match
    # sampled_ids so random.sample order is preserved through to the greedy
    # farthest-point diversification step below.
    rows_by_id = {r['canonical_bld_id']: r for r in rows}
    rows = [rows_by_id[bid] for bid in sampled_ids if bid in rows_by_id]

    if not rows:
        return []

    # Parse embeddings
    vecs = np.array([np.fromstring(row['embedding'].strip('[]'), sep=',', dtype=np.float64)
                     for row in rows])

    # Greedy farthest-point sampling: each step takes the first remaining row with
    # the largest 1 - (min similarity to the selected ones). Similarities are
    # rounded so duplicate embeddings stay exactly tied.
    selected = [0]
    available = np.ones(len(rows), dtype=bool)
    available[0] = False
    min_sim = np.round(vecs @ vecs[0], 12)
    while len(selected) < n and available.any():
        dist = np.where(available, 1.0 - min_sim, -np.inf)
        best = int(np.argmax(dist))
        if dist[best] <= -1.0:               # nothing beats -1: first remaining row
            best = int(np.argmax(available))
        available[best] = False
        selected.append(best)
        min_sim = np.minimum(min_sim, np.round(vecs @ vecs[best], 12))

    return [_row_to_card(rows[i]) for i in selected]


def get_building_embedding(canonical_bld_id):
    """Fetch the embedding vector for a single building. Returns list of floats.

    Checks _building_embedding_cache first (populated by get_pool_embeddings).
    Swiped cards are always from the pool, so this is almost always a cache hit.
    Falls back to DB only for edge cases (e.g. cards outside the current pool).
    """
    cached = _building_embedding_cache.get(canonical_bld_id)
    if cached is not None:
        return cached.tolist()

    with connection.cursor() as cur:
        cur.execute(
            'SELECT embedding::text FROM canonical_v2_buildings WHERE canonical_bld_id = %s AND is_publishable = true',
            [canonical_bld_id],
        )
        row = cur.fetchone()
    if not row:
        return None
    embedding = _parse_embedding_text(row[0])
    return embedding.tolist() if embedding is not None else None


_CARD_CACHE_TTL = None   # resolved lazily from RC to avoid import-time RC access


def _card_cache_ttl():
    global _CARD_CACHE_TTL
    if _CARD_CACHE_TTL is None:
        _CARD_CACHE_TTL = RC.get('card_cache_ttl', 3600)
    return _CARD_CACHE_TTL


def get_building_card(canonical_bld_id):
    """Fetch a single building as an ImageCard dict. Results cached per canonical_bld_id."""
    key = _card_cache_key(canonical_bld_id)
    cached = cache.get(key)
    if cached is not None:
        return cached

    _required_cols = _CARD_SELECT_COLS
    _optional_cols = ()
    _cols = _build_select_columns(_required_cols, _optional_cols)
    with connection.cursor() as cur:
        cur.execute(
            f'SELECT {_cols} FROM canonical_v2_buildings WHERE canonical_bld_id = %s AND is_publishable = true',
            [canonical_bld_id],
        )
        rows = _dictfetchall(cur)
    card = _row_to_card(rows[0]) if rows else None
    if card is not None:
        cache.set(key, _row_to_card(rows[0]), _card_cache_ttl())
    return card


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


def get_top_k_results(pref_vector, exposed_ids, k=None):
    """
    Query top-k buildings by cosine similarity to preference vector.
    Excludes exposed_ids. Returns list of ImageCard dicts.
    """
    if k is None:
        k = RC['top_k_results']

    params = []
    if exposed_ids:
        placeholders = ','.join(['%s'] * len(exposed_ids))
        exclude_sql = f'WHERE is_publishable = true AND canonical_bld_id NOT IN ({placeholders})'
        params = list(exposed_ids)
    else:
        exclude_sql = 'WHERE is_publishable = true'

    _required_cols = _CARD_SELECT_COLS
    _optional_cols = ()
    _cols = _build_select_columns(_required_cols, _optional_cols)
    if not pref_vector:
        # No preference yet — return random sample.
        # Two-query pattern (Finding #14a): fetch IDs only (no SELECT *), sample in Python,
        # then fetch full rows by sampled IDs. Avoids ORDER BY RANDOM() full-corpus sort
        # on ~39k rows which forces a sequential scan + sort pass.
        with connection.cursor() as cur:
            cur.execute(
                f'SELECT canonical_bld_id FROM canonical_v2_buildings {exclude_sql}',
                params,
            )
            all_ids = [row[0] for row in cur.fetchall()]
        sampled_ids = random.sample(all_ids, min(k, len(all_ids))) if all_ids else []
        if sampled_ids:
            placeholders2 = ','.join(['%s'] * len(sampled_ids))
            with connection.cursor() as cur:
                cur.execute(
                    f'SELECT {_cols} FROM canonical_v2_buildings'
                    f' WHERE canonical_bld_id IN ({placeholders2}) AND is_publishable = true',
                    sampled_ids,
                )
                rows = _dictfetchall(cur)
            # Postgres IN (...) returns rows in PK/index order, not sampled_ids order.
            # Re-sort by sampled_ids so each refresh presents rows in a different sequence.
            rows_by_id = {r['canonical_bld_id']: r for r in rows}
            rows = [rows_by_id[bid] for bid in sampled_ids if bid in rows_by_id]
        else:
            rows = []
    else:
        vec_str = _vec_to_pg(pref_vector)
        with connection.cursor() as cur:
            cur.execute(
                f'SELECT {_cols} FROM canonical_v2_buildings {exclude_sql} '
                f'ORDER BY embedding <=> %s::vector LIMIT %s',
                params + [vec_str, k],
            )
            rows = _dictfetchall(cur)

    return [_row_to_card(r) for r in rows]


def get_buildings_by_ids(canonical_bld_ids):
    """Fetch multiple buildings by ID list. Returns list of ImageCard dicts.

    Cache-aware: checks per-building cache first, DB-fetches only uncached IDs,
    stores newly fetched cards, then merges preserving input order.
    """
    if not canonical_bld_ids:
        return []

    # Phase 1: cache lookup. Cache stores focus-less base cards; callers can
    # derive per-focus covers from covers_by_type without another DB round-trip.
    card_map = {}
    miss_ids = []
    for bid in canonical_bld_ids:
        cached = cache.get(_card_cache_key(bid))
        if cached is not None:
            card_map[bid] = cached
        else:
            miss_ids.append(bid)

    # Phase 2: batch DB fetch for cache misses only
    if miss_ids:
        placeholders = ','.join(['%s'] * len(miss_ids))
        _required_cols = _CARD_SELECT_COLS
        _optional_cols = ()
        _cols = _build_select_columns(_required_cols, _optional_cols)
        with connection.cursor() as cur:
            cur.execute(
                f'SELECT {_cols} FROM canonical_v2_buildings WHERE canonical_bld_id IN ({placeholders}) AND is_publishable = true',
                miss_ids,
            )
            rows = _dictfetchall(cur)

        ttl = _card_cache_ttl()
        for row in rows:
            card = _row_to_card(row)
            card_map[row['canonical_bld_id']] = card
            cache.set(_card_cache_key(row['canonical_bld_id']), _row_to_card(row), ttl)

    # Phase 3: restore input order
    return [card_map[bid] for bid in canonical_bld_ids if bid in card_map]


_THUMB_CACHE_KEY_PREFIX = 'thumb:'


def get_building_thumbnails(canonical_bld_ids):
    """Lightweight thumbnail-only fetch for board/profile card display.

    Returns [{'canonical_bld_id': str, 'image_url': str}] preserving input order.
    Use this when you need just the thumbnail URL (Profile board cards, Discovery
    feed cards, etc.) and NOT the full ImageCard payload.

    Cache namespace ``thumb:<bid>`` — separate from full-card cache to avoid
    cross-contamination. TTL matches card cache.

    COALESCE priority mirrors _row_to_card fallback chain:
      display_cover_url -> cover_image_url_default -> covers_by_type->>'exterior'
    (skipping all_images[0] to avoid JSONB array extraction overhead; callers
    filter out empty-string thumbnails via ``if image_map.get(bid)``).
    """
    if not canonical_bld_ids:
        return []

    out = {}
    miss_ids = []
    for bid in canonical_bld_ids:
        cached = cache.get(f'{_THUMB_CACHE_KEY_PREFIX}{bid}')
        if cached is not None:
            out[bid] = cached
        else:
            miss_ids.append(bid)

    if miss_ids:
        placeholders = ','.join(['%s'] * len(miss_ids))
        with connection.cursor() as cur:
            cur.execute(
                f'SELECT canonical_bld_id,'
                f'   COALESCE('
                f'     display_cover_url,'
                f'     cover_image_url_default,'
                f"     covers_by_type->>'exterior',"
                f"     ''"
                f'   ) AS image_url'
                f' FROM canonical_v2_buildings'
                f' WHERE canonical_bld_id IN ({placeholders}) AND is_publishable = true',
                miss_ids,
            )
            rows = _dictfetchall(cur)

        ttl = _card_cache_ttl()
        for row in rows:
            thumb = {
                'canonical_bld_id': row['canonical_bld_id'],
                'image_url': row.get('image_url') or '',
            }
            out[row['canonical_bld_id']] = thumb
            cache.set(f'{_THUMB_CACHE_KEY_PREFIX}{row["canonical_bld_id"]}', thumb, ttl)

    return [out[bid] for bid in canonical_bld_ids if bid in out]


def search_by_filters(filters, limit=20):
    """
    Return buildings matching the given filters dict.
    Used by /inspect/search/ and the QC tooling.
    """
    where, params = _build_filter_sql(filters)
    _required_cols = _CARD_SELECT_COLS
    _optional_cols = ()
    _cols = _build_select_columns(_required_cols, _optional_cols)
    # ORDER BY RANDOM() here is intentional: search_by_filters applies a WHERE clause
    # from _build_filter_sql that narrows to a manageable subset before sorting. The
    # user-supplied limit is typically ≤20. (Finding #14a: unfiltered sites replaced;
    # this filtered site left as-is by design.)
    with connection.cursor() as cur:
        cur.execute(
            f'SELECT {_cols} FROM canonical_v2_buildings {where} ORDER BY RANDOM() LIMIT %s',
            params + [limit],
        )
        rows = _dictfetchall(cur)
    return [_row_to_card(r) for r in rows]


def search_by_filters_scored(
    filters, raw_query, filter_priority=None, limit=20,
    topk=None,
):
    """LLM-SEARCH-RANK-1: 2-stage bounded CTE ranking (tag-score topK + BM25 rerank).

    Replaces the old 3-tier relaxation ladder with a single pure-soft
    ranked query:
      1. scored CTE: is_publishable=true gate + IDF-weighted tag-score per row.
      2. topk CTE:   ORDER BY tag_score DESC LIMIT K  (arithmetic sort, fast).
      3. reranked CTE: BM25 ts_rank_cd on topK rows only (tsvector over ~200 rows).
      4. Final SELECT: ORDER BY (tag_score + w_bm25*bm25_score) DESC LIMIT limit.

    is_publishable=true is the ONLY hard gate (D3 decision: pure soft scoring).
    No hard filter on program, location, material, style etc.

    Performance: tsvector is computed only on K rows (not 37k) because scored CTE
    narrows the candidate set first via arithmetic tag-score, which uses no index
    but is O(N) scan — same cost as a count query and ~10-50ms on 2.6k publishable rows.

    raw_query safety: empty or whitespace-only raw_query produces plainto_tsquery
    with zero lexemes → bm25_score = 0 for all rows → graceful no-op.

    Args:
        filters:         filter dict (may include atmosphere/color_tone/typology_primary).
        raw_query:       first user text verbatim (used for BM25).
        filter_priority: ordered list of axis names (highest priority first).
        limit:           number of cards to return (default 20).
        topk:            K for tag-score narrowing before BM25 (default from RC).

    Returns:
        list of ImageCard dicts (may be shorter than limit if corpus is small).
    """
    from .caches import get_corpus_tag_df  # local import avoids circular at module load

    # Read tuneable hyperparams from RC (with safe defaults)
    _topk = topk if topk is not None else RC.get('llm_search_topk', 200)
    w_bm25 = float(RC.get('llm_search_w_bm25', 8.0))
    priority_boost = float(RC.get('llm_search_priority_boost', 0.25))
    idf_ceiling = float(RC.get('llm_search_idf_ceiling', 3.0))
    _base_weights = dict(RC.get('llm_search_base_weights', {
        'program': 10.0, 'typology_primary': 6.0,
        'location_country': 5.0, 'location_city': 5.0,
        'material': 4.0, 'style': 4.0,
        'atmosphere': 3.0, 'color_tone': 2.0,
        'architectural_elements': 4.0,
        'year_min': 1.0, 'year_max': 1.0,
    }))
    # Pass IDF ceiling + priority boost + top-priority multiplier as sentinel keys
    # (won't appear in allowlist checks -- no axis name collision)
    _base_weights['_idf_ceiling'] = idf_ceiling
    _base_weights['_priority_boost'] = priority_boost
    _base_weights['_top_priority_multiplier'] = float(
        RC.get('llm_search_top_priority_multiplier', 4.0)
    )

    bm25_dict = 'simple'  # multilingual-safe tsvector dictionary (no stemming)

    # Get IDF map for the corpus (cached 24h)
    idf_map = get_corpus_tag_df()

    # Build IDF-weighted tag-score CASE WHEN expressions
    cases, score_params, _total_w = _build_idf_score_cases(
        filters or {}, _base_weights, idf_map, filter_priority or [],
    )

    # SELECT columns (same set as search_by_filters)
    _required_cols = _CARD_SELECT_COLS
    # Build tag_score expression; fall back to constant 0 when no cases
    if cases:
        tag_score_expr = '(' + ' + '.join(cases) + ')::float'
    else:
        tag_score_expr = '0::float'

    # Sanitize raw_query: plainto_tsquery is safe but empty string → zero lexemes → bm25 0
    _raw_query = (raw_query or '').strip()

    # CTE SQL construction
    # scored: full publishable corpus, tag_score computed per row
    # topk: narrow to K best by tag_score (arithmetic sort, fast, no tsvector)
    # reranked: BM25 on topK rows only
    # final: combine scores, order, limit
    sql = (
        'WITH scored AS ('
        '  SELECT {cols},'
        '         ({tag_score_expr}) AS tag_score'
        '  FROM canonical_v2_buildings'
        '  WHERE is_publishable = true'
        '),'
        'topk AS ('
        '  SELECT * FROM scored'
        '  ORDER BY tag_score DESC'
        '  LIMIT {topk}'
        '),'
        'reranked AS ('
        '  SELECT *,'
        '    ts_rank_cd('
        '      to_tsvector(%s, COALESCE(visual_description, \'\') || \' \' ||'
        '                  COALESCE(array_to_string(material_visual, \' \'), \'\')'
        '      ),'
        '      plainto_tsquery(%s, %s)'
        '    ) AS bm25_score'
        '  FROM topk'
        ')'
        'SELECT {cols_final},'
        '       tag_score,'
        '       bm25_score,'
        '       (tag_score + {w_bm25}::float * bm25_score) AS final_score'
        ' FROM reranked'
        ' ORDER BY final_score DESC'
        ' LIMIT %s'
    ).format(
        cols=', '.join(_required_cols),
        tag_score_expr=tag_score_expr,
        topk=int(_topk),
        cols_final=', '.join(_required_cols),
        w_bm25=float(w_bm25),
    )

    params = score_params + [bm25_dict, bm25_dict, _raw_query, int(limit)]

    try:
        with connection.cursor() as cur:
            cur.execute(sql, params)
            rows = _dictfetchall(cur)
    except Exception as exc:
        logger.warning(
            'search_by_filters_scored: CTE query failed (%s); returning empty', exc,
        )
        return []

    return [_row_to_card(r) for r in rows]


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
        with connection.cursor() as cur:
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


def _fetch_rows_binary(sql, params):
    """Run a read-only query on the buildings connection with BINARY result format.

    Django's cursor is a psycopg ClientCursor, which cannot return binary
    results, so a plain psycopg.Cursor (server-side binding) is opened on the
    same pooled connection. Used to pull embeddings as float4[] without the
    ~5x text-encoding blow-up of vector::text. Params use normal %s placeholders.
    """
    import psycopg
    with connection.cursor():            # makes sure the connection is open
        raw = psycopg.Cursor(connection.connection)
        try:
            raw.execute(sql, params, binary=True, prepare=False)
            return raw.fetchall()
        finally:
            raw.close()


def _parse_binary_embedding(raw):
    """float4[] (binary fetch) or legacy vector text -> unit vector, or None."""
    if raw is None:
        return None
    if isinstance(raw, str):
        return _parse_embedding_text(raw)
    return _finite_unit_vector(np.asarray(raw, dtype=np.float64))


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
        rows = _fetch_rows_binary(sql, params)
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
    with _cache_lock:
        for bid in pool_ids:
            emb = all_embs.get(bid)
            if emb is not None:
                _building_embedding_cache[bid] = emb
        if len(_building_embedding_cache) > _BUILDING_CACHE_MAX_SIZE:
            excess = len(_building_embedding_cache) - _BUILDING_CACHE_MAX_SIZE
            for old_bid in list(_building_embedding_cache.keys())[:excess]:
                _building_embedding_cache.pop(old_bid, None)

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
        with connection.cursor() as cur:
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
        _telemetry.embedding_call_stats = {'requested': 0, 'cache_hits': 0, 'cache_misses': 0}
        return {}

    with stage('embeddings_partition', pool_size=len(pool_ids)):
        missing_ids = [bid for bid in pool_ids if bid not in _building_embedding_cache]

    if missing_ids:
        with stage('embeddings_sql', n=len(missing_ids)):
            rows = _fetch_rows_binary(
                'SELECT canonical_bld_id, embedding::real[] FROM canonical_v2_buildings'
                ' WHERE canonical_bld_id = ANY(%s::text[]) AND is_publishable = true',
                [list(missing_ids)],
            )

        with stage('embeddings_parse_normalize', n=len(rows)):
            parsed = []
            for row in rows:
                embedding = _parse_binary_embedding(row[1])
                if embedding is not None:
                    parsed.append((row[0], embedding))

            # Insert + FIFO eviction as one critical section: unlocked, two threads
            # could both compute `excess` and delete the same keys (KeyError).
            with _cache_lock:
                for bid, embedding in parsed:
                    _building_embedding_cache[bid] = embedding
                # FIFO eviction when cache exceeds max size (Python 3.7+ dict preserves insertion order)
                if len(_building_embedding_cache) > _BUILDING_CACHE_MAX_SIZE:
                    excess = len(_building_embedding_cache) - _BUILDING_CACHE_MAX_SIZE
                    for old_bid in list(_building_embedding_cache.keys())[:excess]:
                        _building_embedding_cache.pop(old_bid, None)

    # Record stats for §6 swipe telemetry (most-recent call on this thread; overwritten per call)
    _telemetry.embedding_call_stats = {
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
    stats = getattr(_telemetry, 'embedding_call_stats', None)
    return dict(stats) if stats else None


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
    stats = getattr(_telemetry, 'clustering_stats', None)
    return dict(stats) if stats else None


def clear_pool_embedding_cache():
    """Clear the per-building-id embedding cache (for testing)."""
    with _cache_lock:
        _building_embedding_cache.clear()


def clear_centroid_cache():
    """Clear the centroid cache (for testing)."""
    with _cache_lock:
        _centroid_cache.clear()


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


def _centroid_cache_put(cache_key, result):
    """Clear-at-20 + insert as one critical section (thread-safe under gthread)."""
    with _cache_lock:
        if len(_centroid_cache) > 20:
            _centroid_cache.clear()
        _centroid_cache[cache_key] = result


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
            _telemetry.clustering_stats = dict(cached_stats)
            return centroids, global_centroid
        # 2-tuple legacy cache hit: recompute stats minimally (len(centroids) is available)
        centroids, global_centroid = result
        _telemetry.clustering_stats = {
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
        _telemetry.clustering_stats = stats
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
        _telemetry.clustering_stats = stats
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
    _telemetry.clustering_stats = stats
    result = (centroids, global_centroid, stats)
    _centroid_cache_put(cache_key, result)
    return centroids, global_centroid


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
    _cols = _build_select_columns(_required_cols, _optional_cols)
    with connection.cursor() as cur:
        cur.execute(
            f'SELECT {_cols}, embedding::text FROM canonical_v2_buildings {exclude_sql} '
            f'ORDER BY embedding <=> %s::vector LIMIT %s',
            params + [vec_str, k * 3],
        )
        rows = _dictfetchall(cur)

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


def compute_user_taste_vector(profile):
    """
    Aggregate the user's taste vector as the weighted mean embedding of liked
    building IDs across all their Projects.

    Returns:
        np.ndarray (384,) normalized, or None if no liked embedding is found.
    """
    from .models import Project

    # 2026-05-27 perf: recent-50 cap to bound get_pool_embeddings cold cost.
    # Order projects oldest→newest; append per-list entries in order; take last 50
    # so the slice contains the most-recently-liked buildings across all projects.
    liked_records = Project.objects.filter(user=profile, is_temp=False).order_by('updated_at').values_list('liked_ids', flat=True)
    all_likes = []  # (bid, intensity) oldest→newest across projects
    for liked_ids in liked_records:
        for entry in (liked_ids or []):
            if isinstance(entry, dict):
                bid = entry.get('id')
                if not isinstance(bid, str):
                    continue
                try:
                    intensity = float(entry.get('intensity', 1.0))
                except (TypeError, ValueError):
                    intensity = 1.0
            elif isinstance(entry, str):
                bid, intensity = entry, 1.0
            else:
                continue
            all_likes.append((bid, intensity))

    # BACK-RECOMMEND-4: Discovery-mode likes (UserProfile.liked_building_ids) also
    # shape taste. Stored newest-first; reversed → oldest→newest so they sit at the
    # recent end of all_likes (matches the recent-50 cap semantics). Binary like → intensity 1.0.
    # Recency caveat: a power-user with >50 Discovery likes will push Project likes out of
    # the [-50:] window — flagged for algorithm owner; minimal-additive for now.
    for bid in reversed(profile.liked_building_ids or []):
        if isinstance(bid, str):
            all_likes.append((bid, 1.0))

    if not all_likes:
        return None

    # Cap to recent 50 (newest at end after order_by('updated_at') ASC + per-list append order).
    weighted = all_likes[-50:]

    seen = set()
    ordered_ids = []
    intensities = {}
    for bid, intensity in weighted:
        if bid not in seen:
            ordered_ids.append(bid)
            intensities[bid] = intensity
            seen.add(bid)
        else:
            # Keep first-seen occurrence to avoid duplicate amplification.
            intensities[bid] = max(intensities[bid], intensity)

    embeddings = get_pool_embeddings(ordered_ids)
    if not embeddings:
        return None

    agg = np.zeros(384, dtype=np.float64)
    total_weight = 0.0
    for bid in ordered_ids:
        emb = embeddings.get(bid)
        if emb is None:
            continue
        weight = intensities.get(bid, 1.0)
        if not isinstance(weight, (int, float)) or weight <= 0:
            weight = 1.0
        agg += np.asarray(emb) * float(weight)
        total_weight += float(weight)

    if total_weight <= 0:
        return None

    normalized = _normalize((agg / total_weight).tolist())
    return np.array(normalized, dtype=np.float64)


def taste_ranked_page(v_taste, exclude_ids, limit, offset):
    """
    Cosine-rank all buildings against v_taste, skipping exclude_ids,
    and return one page.
    """
    _required_cols = _CARD_SELECT_COLS
    _optional_cols = ()
    _cols = _build_select_columns(_required_cols, _optional_cols)

    exclude = [bid for bid in (exclude_ids or []) if isinstance(bid, str)]
    try:
        with connection.cursor() as cur:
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
            rows = _dictfetchall(cur)
    except Exception as exc:
        logger.warning('taste_ranked_page: pgvector query failed (%s)', exc)
        return []

    return [_row_to_card(r) for r in rows]
