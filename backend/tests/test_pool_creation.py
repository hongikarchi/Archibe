"""
test_pool_creation.py -- pool creation: filter SQL path, tier-3 fallback, and the
session-create response when no query is sent.
"""
from unittest.mock import patch, MagicMock

import numpy as np
import pytest

from apps.recommendation.engine import create_bounded_pool, create_pool_with_relaxation


def test_filter_path_runs_case_when_sql():
    """With filters, the CASE-WHEN filter SQL runs (no full-text ranking)."""
    cursor = MagicMock()
    cursor.__enter__ = lambda s: s
    cursor.__exit__ = MagicMock(return_value=False)
    cursor.fetchall.return_value = [('B00001', 0.9), ('B00002', 0.5)]

    with patch('apps.recommendation.engine_db.connection') as mock_conn:
        mock_conn.cursor.return_value = cursor
        pool_ids, pool_scores = create_bounded_pool(
            {'program': 'Museum'}, ['program'], None, target=10,
        )

    assert pool_ids == ['B00001', 'B00002']
    executed_sql = cursor.execute.call_args[0][0]
    assert 'plainto_tsquery' not in executed_sql
    assert 'ts_rank_cd' not in executed_sql
    assert '<=>' not in executed_sql
    assert 'program = %s' in executed_sql


def test_empty_tiers_fall_back_to_random_pool():
    """Tier 3 (random) is used when the filtered tiers return nothing."""
    with patch('apps.recommendation.engine_pools.create_bounded_pool', return_value=([], {})), \
         patch('apps.recommendation.engine_pools._random_pool', return_value=['B00001']) as mock_rand:
        pool_ids, _, tier = create_pool_with_relaxation({}, [], [], target=10)

    mock_rand.assert_called_once_with(10)
    assert pool_ids == ['B00001']
    assert tier == 3


@pytest.mark.django_db
def test_session_creation_without_query_stores_no_q_text(auth_client):
    from apps.recommendation.models import AnalysisSession

    fake_pool = [f'B{str(i).zfill(5)}' for i in range(1, 11)]
    fake_embeddings = {}
    for i, bid in enumerate(fake_pool):
        v = np.random.RandomState(i).randn(384)
        fake_embeddings[bid] = v / np.linalg.norm(v)

    def _mock_farthest(pool_ids, exposed_ids, pool_embs):
        s = set(exposed_ids)
        return next((bid for bid in pool_ids if bid not in s), None)

    _V = 'apps.recommendation.views.engine'
    with patch(f'{_V}.get_diverse_random',
               side_effect=lambda n=10, **kw: [{'canonical_bld_id': b} for b in fake_pool[:n]]), \
         patch(f'{_V}._random_pool', side_effect=lambda t: fake_pool[:t]), \
         patch(f'{_V}.get_pool_embeddings', return_value=fake_embeddings), \
         patch(f'{_V}.farthest_point_from_pool', side_effect=_mock_farthest), \
         patch(f'{_V}.get_building_card',
               side_effect=lambda bid: {'building_id': bid, 'name_en': bid,
                                        'project_name': '', 'image_url': '',
                                        'url': None, 'gallery': [],
                                        'gallery_drawing_start': 0, 'metadata': {}}):
        resp = auth_client.post('/api/v1/analysis/sessions/', {'filters': {}}, format='json')

    assert resp.status_code == 201
    session = AnalysisSession.objects.get(session_id=resp.data['session_id'])
    assert session.original_q_text is None
