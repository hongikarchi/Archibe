"""DB-free tests: binary float4[] embedding parse == legacy text parse; random-pool SWR."""
import threading
import time
from unittest.mock import patch

import numpy as np

from apps.recommendation import engine, engine_db, engine_pools


def _vec(seed):
    return np.random.RandomState(seed).randn(384).astype(np.float32)


def test_binary_and_text_parse_paths_equal():
    for seed in range(5):
        v = _vec(seed)
        text = '[' + ','.join(str(x) for x in v) + ']'     # pgvector text form
        old = engine._parse_embedding_text(text)
        new = engine_db._parse_binary_embedding([float(x) for x in v])  # float4[] -> list
        assert old.shape == new.shape == (384,)
        assert np.max(np.abs(old - new)) < 1e-6


def test_binary_parse_rejects_bad_shapes_and_nonfinite():
    assert engine_db._parse_binary_embedding(None) is None
    assert engine_db._parse_binary_embedding([0.1] * 10) is None
    bad = [0.1] * 384
    bad[3] = float('nan')
    assert engine_db._parse_binary_embedding(bad) is None


def test_get_pool_embeddings_uses_binary_fetch():
    engine.clear_pool_embedding_cache()
    v = _vec(1)
    seen = {}

    def fake(sql, params):
        seen['sql'], seen['params'] = sql, params
        return [('B1', [float(x) for x in v])]

    with patch.object(engine_db, '_fetch_rows_binary', fake):
        out = engine.get_pool_embeddings(['B1'])
    assert 'embedding::real[]' in seen['sql'] and 'is_publishable = true' in seen['sql']
    assert seen['params'] == [['B1']]
    assert np.max(np.abs(out['B1'] - v / np.linalg.norm(v))) < 1e-6
    engine.clear_pool_embedding_cache()


def test_random_pool_stale_returns_immediately_and_refreshes_once():
    cache = engine_pools._random_pool_cache
    old = dict(cache)
    cache['ids'] = ['a', 'b', 'c']
    cache['fetched_at'] = time.time() - engine_pools._RANDOM_POOL_TTL - 10
    gate = threading.Event()
    calls = []

    def slow_refresh():
        calls.append(1)
        gate.wait(5)
        cache['ids'] = ['x', 'y']
        cache['fetched_at'] = time.time()

    try:
        with patch.object(engine_pools, '_refresh_random_pool_ids', slow_refresh), \
                patch.object(engine_pools._connections, 'close_all') as close_all:
            first = engine_pools._random_pool(2)
            second = engine_pools._random_pool(2)       # refresher already running
            assert set(first) <= {'a', 'b', 'c'} and set(second) <= {'a', 'b', 'c'}
            gate.set()
            for _ in range(100):
                if not engine_pools._random_pool_refreshing.locked():
                    break
                time.sleep(0.02)
            assert len(calls) == 1
            assert close_all.called
            assert set(engine_pools._random_pool(5)) == {'x', 'y'}
    finally:
        gate.set()
        cache.update(old)


def test_random_pool_refresh_failure_keeps_stale_list():
    cache = engine_pools._random_pool_cache
    old = dict(cache)
    cache['ids'] = ['a']
    cache['fetched_at'] = 0.0
    try:
        with patch.object(engine_pools, '_refresh_random_pool_ids', side_effect=RuntimeError('boom')), \
                patch.object(engine_pools._connections, 'close_all'):
            assert engine_pools._random_pool(3) == ['a']
            for _ in range(100):
                if not engine_pools._random_pool_refreshing.locked():
                    break
                time.sleep(0.02)
        assert not engine_pools._random_pool_refreshing.locked()
        assert cache['ids'] == ['a']
    finally:
        cache.update(old)
