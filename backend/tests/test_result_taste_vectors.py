"""Result page ranked by building_taste_vectors (text + photographs + city): off by default, and safe without data."""
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest
from django.conf import settings

import apps.recommendation.views  # noqa: F401 -- import-order guard (services<->views cycle when run alone)
from apps.recommendation import engine
from apps.recommendation.services import hydration, session_service

TEXT, TASTE = [1.0] + [0.0] * 383, [1.0] + [0.0] * 447


def _ranking_call(stored):
    """What build_predicted_cards asks the ranking for, with `stored` = {table: {building: vector}}."""
    session = SimpleNamespace(
        like_vectors=[{'id': 'B1', 'round': 3}, {'id': 'B2', 'round': 4}],
        exposed_ids=['B1', 'B2'], current_round=5, multimodal_floor=None, preference_vector=TEXT,
    )

    def fetch(ids, column='embedding', table='canonical_v2_buildings'):
        return {b: v for b, v in stored.get(table, {}).items() if b in ids}

    with patch.object(hydration, '_batch_fetch_embeddings', side_effect=fetch) as fetched, \
            patch.object(engine, 'get_top_k_mmr', return_value=[]) as ranking:
        session_service.build_predicted_cards(session)
    return ranking.call_args, [c.args[2] for c in fetched.call_args_list if len(c.args) > 2]


@pytest.fixture(autouse=True)
def _empty_cache():
    from django.core.cache import cache
    cache.clear()
    engine.clear_centroid_cache()


BOTH = {'canonical_v2_buildings': {'B1': TEXT, 'B2': TEXT}, 'building_taste_vectors': {'B2': TASTE}}


def test_off_by_default_never_reads_the_new_table():
    call, tables = _ranking_call(BOTH)
    assert call.args[0] == [{'embedding': TEXT, 'round': 3}, {'embedding': TEXT, 'round': 4}]
    assert call.kwargs['taste'] is False
    assert tables == []


def test_on_uses_the_likes_that_have_a_taste_vector(monkeypatch):
    monkeypatch.setitem(settings.RECOMMENDATION, 'result_taste_vectors_enabled', True)
    call, _ = _ranking_call(BOTH)
    assert call.args[0] == [{'embedding': TASTE, 'round': 4}]
    assert call.kwargs['taste'] is True


def test_on_without_taste_vectors_ranks_as_today(monkeypatch):
    monkeypatch.setitem(settings.RECOMMENDATION, 'result_taste_vectors_enabled', True)
    call, _ = _ranking_call({'canonical_v2_buildings': BOTH['canonical_v2_buildings']})
    assert len(call.args[0]) == 2
    assert call.kwargs['taste'] is False


@pytest.mark.parametrize('taste, expected', [(False, ['A', 'C']), (True, ['A', 'B'])])
def test_ranking_reads_its_own_table_and_penalty(taste, expected, monkeypatch):
    """B is nearer than C but almost the same as A: the strong penalty skips it, the weak one keeps it."""
    monkeypatch.setitem(settings.RECOMMENDATION, 'mmr_penalty', 0.9)
    monkeypatch.setitem(settings.RECOMMENDATION, 'result_taste_mmr_penalty', 0.1)
    rows = []
    for name, angle in (('A', 0.1), ('B', 0.2), ('C', -0.5)):
        vector = np.zeros(448 if taste else 384)
        vector[:2] = np.cos(angle), np.sin(angle)
        rows.append((name, '[' + ','.join(map(str, vector)) + ']'))
    asked = []

    class Cursor:
        description = [('canonical_bld_id',), ('embedding',)]
        __enter__ = lambda self: self  # noqa: E731
        __exit__ = lambda self, *exc: False  # noqa: E731
        execute = lambda self, sql, params: asked.append(sql)  # noqa: E731
        fetchall = lambda self: rows  # noqa: E731

    monkeypatch.setattr(engine, 'connection', SimpleNamespace(cursor=Cursor))
    monkeypatch.setattr(engine, '_row_to_card', lambda row: row['canonical_bld_id'])
    likes = [{'embedding': TASTE if taste else TEXT, 'round': 1}]
    assert engine.get_top_k_mmr(likes, ['X'], k=2, round_num=1, taste=taste) == expected
    assert ('building_taste_vectors' in asked[0]) is taste


def test_a_stored_taste_vector_is_read_at_its_own_length():
    text = '[' + ','.join(['2'] + ['0'] * 447) + ']'
    cursor = SimpleNamespace(execute=lambda *a: None, fetchall=lambda: [('B1', text)])
    connection = SimpleNamespace(cursor=lambda: nullcontext(cursor))
    session = SimpleNamespace(like_vectors=[{'id': 'B1', 'round': 3}])
    with patch.object(hydration, 'connections', {'buildings': connection}):
        assert hydration.taste_like_vectors(session) == [{'embedding': TASTE, 'round': 3}]
