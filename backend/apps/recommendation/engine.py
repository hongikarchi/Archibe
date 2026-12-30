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

This module is a facade: the code lives in the engine_* modules and callers keep
using `engine.<name>`. Calls between those modules do not pass through here, so a
test that intercepts one must patch the module that defines the name.
"""
from django.conf import settings

from .engine_vecmath import (  # noqa: F401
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
from .engine_db import _dictfetchall, clear_available_columns_cache  # noqa: F401
from .engine_buildings import (  # noqa: F401
    get_building_embedding, get_building_card, get_buildings_by_ids,
    get_building_thumbnails, get_top_k_results,
)
from .engine_search import (  # noqa: F401
    search_by_filters, search_by_filters_scored, get_diverse_random,
)
from .engine_pools import (  # noqa: F401
    _random_pool, clear_random_pool_cache, clear_tier1_pool_cache_key,
    create_pool_with_relaxation, create_taste_seeded_pool, create_bounded_pool,
)
from .engine_embeddings import (  # noqa: F401
    get_pool_embeddings, get_last_embedding_call_stats, clear_pool_embedding_cache,
)
from .engine_taste import (  # noqa: F401
    update_preference_vector, farthest_point_from_pool, clear_centroid_cache,
    compute_taste_centroids, get_last_clustering_stats, get_top_k_mmr,
    taste_ranked_page,
)

RC = settings.RECOMMENDATION  # shorthand for constants
