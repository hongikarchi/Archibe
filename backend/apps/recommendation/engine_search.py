"""
engine_search.py -- filter search and diverse random picks. Re-exported by engine.py.
"""
import logging
import random
import numpy as np
from django.conf import settings

from . import engine_db as _db
from .engine_cards import _row_to_card, _CARD_SELECT_COLS
from .engine_filters import _build_filter_sql, _build_idf_score_cases

logger = logging.getLogger('apps.recommendation')

RC = settings.RECOMMENDATION  # shorthand for constants


def get_diverse_random(n=10, filters=None):
    """
    Select n maximally diverse buildings from candidates.
    Uses greedy farthest-point sampling on cosine distance.
    Returns list of ImageCard dicts.
    """
    where, params = _build_filter_sql(filters)
    _required_cols = _CARD_SELECT_COLS
    _optional_cols = ()
    _cols = _db._build_select_columns(_required_cols, _optional_cols)
    # Two-query pattern: ID-only fetch first (no embedding column, no sort over
    # full corpus), then Python random.sample, then full-row fetch for the sample
    # only.  This avoids an ORDER BY RANDOM() sort over the entire publishable
    # corpus (~39k rows) on unfiltered or lightly-filtered calls.
    # (Audit finding #2.7: stale comment claimed this was already fixed — it wasn't.)
    with _db.connection.cursor() as cur:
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
    with _db.connection.cursor() as cur:
        cur.execute(
            f'SELECT {_cols}, embedding::text FROM canonical_v2_buildings'
            f' WHERE canonical_bld_id = ANY(%s) AND is_publishable = true',
            [sampled_ids],
        )
        rows = _db._dictfetchall(cur)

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


def search_by_filters(filters, limit=20):
    """
    Return buildings matching the given filters dict.
    Used by /inspect/search/ and the QC tooling.
    """
    where, params = _build_filter_sql(filters)
    _required_cols = _CARD_SELECT_COLS
    _optional_cols = ()
    _cols = _db._build_select_columns(_required_cols, _optional_cols)
    # ORDER BY RANDOM() here is intentional: search_by_filters applies a WHERE clause
    # from _build_filter_sql that narrows to a manageable subset before sorting. The
    # user-supplied limit is typically ≤20. (Finding #14a: unfiltered sites replaced;
    # this filtered site left as-is by design.)
    with _db.connection.cursor() as cur:
        cur.execute(
            f'SELECT {_cols} FROM canonical_v2_buildings {where} ORDER BY RANDOM() LIMIT %s',
            params + [limit],
        )
        rows = _db._dictfetchall(cur)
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
        with _db.connection.cursor() as cur:
            cur.execute(sql, params)
            rows = _db._dictfetchall(cur)
    except Exception as exc:
        logger.warning(
            'search_by_filters_scored: CTE query failed (%s); returning empty', exc,
        )
        return []

    return [_row_to_card(r) for r in rows]
