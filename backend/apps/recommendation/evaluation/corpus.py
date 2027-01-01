"""Thin, read-only loaders over the buildings DB."""
import random

import numpy as np
from django.db import connections

from .. import engine

# Well below the engine's FIFO embedding cache, so one request cannot evict itself.
_CHUNK = 1000


def sample_negatives(n, seed, exclude_ids=()):
    """`n` publishable building ids in a pseudo-random order fixed by `seed`."""
    with connections['buildings'].cursor() as cur:
        cur.execute(
            'SELECT canonical_bld_id FROM canonical_v2_buildings'
            ' WHERE is_publishable = true AND NOT (canonical_bld_id = ANY(%s))'
            ' ORDER BY md5(canonical_bld_id || %s), canonical_bld_id'
            ' LIMIT %s',
            [list(exclude_ids), str(seed), int(n)],
        )
        return [row[0] for row in cur.fetchall()]


def publishable_ids():
    """Every publishable building id, in id order (the base of all seeded draws)."""
    with connections['buildings'].cursor() as cur:
        cur.execute(
            'SELECT canonical_bld_id FROM canonical_v2_buildings'
            ' WHERE is_publishable = true ORDER BY canonical_bld_id')
        return [row[0] for row in cur.fetchall()]


def seeded_sample(ids, n, key, exclude_ids=()):
    """`n` of `ids` minus `exclude_ids`, drawn by a generator seeded with `key`."""
    excluded = set(exclude_ids)
    rest = [i for i in ids if i not in excluded]
    return random.Random(key).sample(rest, min(n, len(rest)))


class EmbeddingStore:
    """Per-run embedding dict on top of `engine.get_pool_embeddings` (publishable only).

    The engine cache is FIFO-bounded and may evict ids a large run still needs, so
    every embedding is kept here for the life of the process.
    """

    def __init__(self):
        self._emb = {}

    def _fetch(self, ids):
        for bid, vec in engine.get_pool_embeddings(ids).items():
            self._emb[bid] = np.asarray(vec, dtype=float)

    def get(self, ids):
        """{id: vector} for the ids that have one."""
        missing = [i for i in dict.fromkeys(ids) if i not in self._emb]
        for lo in range(0, len(missing), _CHUNK):
            chunk = missing[lo:lo + _CHUNK]
            self._fetch(chunk)
            evicted = [i for i in chunk if i not in self._emb]
            if evicted:
                self._fetch(evicted)
        return {i: self._emb[i] for i in ids if i in self._emb}
