"""
engine_buildings.py -- per-building reads: embedding, cards, thumbnails, top-k.
Re-exported by engine.py.
"""
import random
from django.conf import settings
from django.core.cache import cache

from . import engine_db as _db
from . import engine_embeddings as _emb
from .engine_cards import _row_to_card, _card_cache_key, _CARD_SELECT_COLS
from .engine_vecmath import _parse_embedding_text, _vec_to_pg

RC = settings.RECOMMENDATION  # shorthand for constants


def get_building_embedding(canonical_bld_id):
    """Fetch the embedding vector for a single building. Returns list of floats.

    Checks _building_embedding_cache first (populated by get_pool_embeddings).
    Swiped cards are always from the pool, so this is almost always a cache hit.
    Falls back to DB only for edge cases (e.g. cards outside the current pool).
    """
    cached = _emb._building_embedding_cache.get(canonical_bld_id)
    if cached is not None:
        return cached.tolist()

    with _db.connection.cursor() as cur:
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
    _cols = _db._build_select_columns(_required_cols, _optional_cols)
    with _db.connection.cursor() as cur:
        cur.execute(
            f'SELECT {_cols} FROM canonical_v2_buildings WHERE canonical_bld_id = %s AND is_publishable = true',
            [canonical_bld_id],
        )
        rows = _db._dictfetchall(cur)
    card = _row_to_card(rows[0]) if rows else None
    if card is not None:
        cache.set(key, _row_to_card(rows[0]), _card_cache_ttl())
    return card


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
        _cols = _db._build_select_columns(_required_cols, _optional_cols)
        with _db.connection.cursor() as cur:
            cur.execute(
                f'SELECT {_cols} FROM canonical_v2_buildings WHERE canonical_bld_id IN ({placeholders}) AND is_publishable = true',
                miss_ids,
            )
            rows = _db._dictfetchall(cur)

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
        with _db.connection.cursor() as cur:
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
            rows = _db._dictfetchall(cur)

        ttl = _card_cache_ttl()
        for row in rows:
            thumb = {
                'canonical_bld_id': row['canonical_bld_id'],
                'image_url': row.get('image_url') or '',
            }
            out[row['canonical_bld_id']] = thumb
            cache.set(f'{_THUMB_CACHE_KEY_PREFIX}{row["canonical_bld_id"]}', thumb, ttl)

    return [out[bid] for bid in canonical_bld_ids if bid in out]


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
    _cols = _db._build_select_columns(_required_cols, _optional_cols)
    if not pref_vector:
        # No preference yet — return random sample.
        # Two-query pattern (Finding #14a): fetch IDs only (no SELECT *), sample in Python,
        # then fetch full rows by sampled IDs. Avoids ORDER BY RANDOM() full-corpus sort
        # on ~39k rows which forces a sequential scan + sort pass.
        with _db.connection.cursor() as cur:
            cur.execute(
                f'SELECT canonical_bld_id FROM canonical_v2_buildings {exclude_sql}',
                params,
            )
            all_ids = [row[0] for row in cur.fetchall()]
        sampled_ids = random.sample(all_ids, min(k, len(all_ids))) if all_ids else []
        if sampled_ids:
            placeholders2 = ','.join(['%s'] * len(sampled_ids))
            with _db.connection.cursor() as cur:
                cur.execute(
                    f'SELECT {_cols} FROM canonical_v2_buildings'
                    f' WHERE canonical_bld_id IN ({placeholders2}) AND is_publishable = true',
                    sampled_ids,
                )
                rows = _db._dictfetchall(cur)
            # Postgres IN (...) returns rows in PK/index order, not sampled_ids order.
            # Re-sort by sampled_ids so each refresh presents rows in a different sequence.
            rows_by_id = {r['canonical_bld_id']: r for r in rows}
            rows = [rows_by_id[bid] for bid in sampled_ids if bid in rows_by_id]
        else:
            rows = []
    else:
        vec_str = _vec_to_pg(pref_vector)
        with _db.connection.cursor() as cur:
            cur.execute(
                f'SELECT {_cols} FROM canonical_v2_buildings {exclude_sql} '
                f'ORDER BY embedding <=> %s::vector LIMIT %s',
                params + [vec_str, k],
            )
            rows = _db._dictfetchall(cur)

    return [_row_to_card(r) for r in rows]
