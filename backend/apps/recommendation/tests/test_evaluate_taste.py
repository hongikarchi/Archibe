"""
test_evaluate_taste.py -- offline taste-evaluation harness (ALGO-ACCURACY-1, #367).

Synthetic embeddings; every buildings-DB helper is patched (no network).
Embeddings are dense 384-d: the engine's centroid cache keys on a few components.
"""
import io
import json
from unittest.mock import MagicMock

import numpy as np
import pytest
from django.core.management import CommandError, call_command

from apps.recommendation import engine
from apps.recommendation.evaluation import corpus, metrics, rankers, replay, simulate
from apps.recommendation.models import AnalysisSession, Project, SwipeEvent
from apps.recommendation.taste_start import matching
from apps.recommendation.taste_start.recognizer import make_tag

DIM = 384


def _unit(vec):
    return vec / np.linalg.norm(vec)


def _world(n=300, n_cluster=60, seed=1):
    """ids -> unit vectors; the first `n_cluster` sit close to one direction, the rest are random."""
    rng = np.random.default_rng(seed)
    base = _unit(rng.normal(size=DIM))
    emb = {}
    for i in range(n):
        noise = _unit(rng.normal(size=DIM))
        emb[f'bld_{i:06d}'] = _unit(base + 0.4 * noise) if i < n_cluster else noise
    return emb


@pytest.fixture
def world(monkeypatch):
    emb = _world()
    ids = list(emb)
    monkeypatch.setattr(engine, 'get_pool_embeddings', lambda wanted: {i: emb[i] for i in wanted if i in emb})
    monkeypatch.setattr(corpus, 'publishable_ids', lambda: sorted(ids))
    monkeypatch.setattr(corpus, 'sample_negatives',
                        lambda n, seed, exclude_ids=(): [i for i in ids if i not in set(exclude_ids)][:n])
    monkeypatch.setattr(matching, 'score_ids', lambda tags, wanted: {i: 1.0 for i in wanted})
    monkeypatch.setattr(matching, 'top_matches',
                        lambda tags, exclude_ids=(), limit=3: [{'canonical_bld_id': i} for i in ids[:limit]])
    monkeypatch.setattr(matching, 'ranked_pool', lambda tags, limit=None, exclude_ids=(): [
        {'canonical_bld_id': i, 'score': 1.0} for i in ids if i not in set(exclude_ids)][:limit])
    return emb


def _session(ids_actions, user_id=1):
    return {'user_id': user_id, 'multimodal_floor': None, 'swipes': ids_actions}


def _db_session(profile, swipes, original_filters=None):
    project = Project.objects.create(user=profile, name='p')
    session = AnalysisSession.objects.create(
        user=profile, project=project,
        original_filters={'selector': 'taste_v2'} if original_filters is None else original_filters)
    for n, (bid, action) in enumerate(swipes):
        SwipeEvent.objects.create(session=session, canonical_bld_id=bid, action=action, idempotency_key=str(n))
    return session


def _counts():
    return (Project.objects.count(), AnalysisSession.objects.count(), SwipeEvent.objects.count())


# -- metrics -------------------------------------------------------------------
def test_percentile_rank_perfect_random_and_ties():
    negatives = [0.1, 0.2, 0.3, 0.4]
    assert metrics.percentile_rank(0.9, negatives) == 0.0
    assert metrics.percentile_rank(0.0, negatives) == 1.0
    assert metrics.percentile_rank(0.25, negatives) == 0.5
    assert metrics.percentile_rank(0.5, [0.5, 0.5]) == 0.5


def test_auc_perfect_reversed_ties_and_empty():
    assert metrics.auc([3, 4], [1, 2]) == 1.0
    assert metrics.auc([1, 2], [3, 4]) == 0.0
    assert metrics.auc([1, 1], [1, 1]) == 0.5
    assert metrics.auc([2, 0], [1]) == 0.5
    assert metrics.auc([], [1]) is None


def test_hit_at():
    negatives = list(range(20))
    assert metrics.hit_at(100, negatives, 10) == 1.0
    assert metrics.hit_at(10.5, negatives, 10) == 1.0     # 9 above -> 10th place
    assert metrics.hit_at(9.5, negatives, 10) == 0.0      # 10 above -> 11th place


def test_summarize_is_seeded_and_handles_empty():
    values = [1, 2, 3, 4, None]
    first = metrics.summarize(values, seed=3)
    assert first == metrics.summarize(values, seed=3)
    assert (first['n'], first['mean'], first['median']) == (4, 2.5, 2.5)
    assert first['ci95'][0] <= 2.5 <= first['ci95'][1]
    assert metrics.summarize([])['mean'] is None


def test_sample_negatives_query_is_publishable_and_seeded(monkeypatch):
    cursor = MagicMock()
    cursor.fetchall.return_value = [('bld_000001',)]
    connection = MagicMock()
    connection.cursor.return_value.__enter__.return_value = cursor
    monkeypatch.setattr(corpus, 'connections', {'buildings': connection})

    assert corpus.sample_negatives(5, 7, ['bld_000002']) == ['bld_000001']
    sql, params = cursor.execute.call_args[0]
    assert 'is_publishable = true' in sql and '= ANY(%s)' in sql
    assert params == [['bld_000002'], '7', 5]


# -- replay --------------------------------------------------------------------
def test_replay_later_likes_like_the_earlier_ones_rank_near_zero():
    rng = np.random.default_rng(5)
    taste = _unit(rng.normal(size=DIM))
    emb = {f'l{i}': _unit(taste + 0.05 * _unit(rng.normal(size=DIM))) for i in range(6)}
    emb.update({f'd{i}': _unit(rng.normal(size=DIM)) for i in range(2)})
    negatives = [f'n{i}' for i in range(200)]
    emb.update({i: _unit(rng.normal(size=DIM)) for i in negatives})
    swipes = [('l0', 'like'), ('l1', 'like'), ('l2', 'like'), ('d0', 'dislike'), ('l3', 'like'),
              ('l4', 'like'), ('d1', 'dislike'), ('l5', 'like')]

    out = replay.evaluate_replay([_session(swipes)], emb, negatives, [3, 100], n_negatives=200)

    centroid = out['3']['rankers']['centroid']
    assert out['3']['n_targets'] == 3
    assert centroid['percentile_rank']['mean'] == 0.0
    assert centroid['hit_at_10']['mean'] == 1.0
    assert centroid['auc']['mean'] == 1.0
    assert out['3']['rankers']['max_centroid']['percentile_rank']['mean'] == 0.0
    assert 0.1 < out['3']['rankers']['random']['percentile_rank']['mean'] < 0.9
    assert out['100']['n_sessions'] == 0     # nothing left to predict


@pytest.mark.django_db
def test_load_sessions_filters(user_profile, other_profile):
    from apps.recommendation.evaluation.loaders import load_sessions
    likes = [(f'bld_{i:06d}', 'like') for i in range(5)]
    _db_session(user_profile, likes)
    _db_session(user_profile, likes)
    _db_session(user_profile, likes, original_filters={})       # legacy session
    _db_session(other_profile, likes[:4])                       # too few likes
    _db_session(other_profile, likes)

    sessions = load_sessions(min_likes=5)
    assert len(sessions) == 3
    assert sessions[0]['swipes'] == likes
    assert len(load_sessions(min_likes=5, max_per_user=1)) == 2
    assert len(load_sessions(min_likes=5, exclude_users=[user_profile.pk])) == 1
    assert sessions[0]['exposed_ids'] == []


# -- simulate ------------------------------------------------------------------
def _persona(emb, kind='single'):
    anchor = emb['bld_000000']
    sims = np.stack(list(emb.values())) @ anchor
    return {'index': 0, 'type': kind, 'anchors': [anchor], 'tau': float(np.quantile(sims, 0.8))}


def test_persona_with_anchor_inside_the_pool_is_captured(world):
    ids = list(world)
    run = simulate.run_persona(
        _persona(world), [], ids[:3], ids, {}, world, ids,
        max_swipes=30, capture_precision=0.7, capture_window=3, seed=0)

    assert run['base_like_rate'] == pytest.approx(0.2)
    for ranker in run['rankers'].values():
        assert ranker['swipes_to_capture'] is not None and ranker['swipes_to_capture'] <= 10
        assert ranker['honest'] is True
    assert run['converged_at'] is not None and run['converged_at'] >= 8
    assert run['pool_exhausted'] is False


def test_run_persona_records_pool_exhaustion(world):
    ids = list(world)
    run = simulate.run_persona(
        _persona(world), [], ids[:3], ids[:5], {}, world, ids,
        max_swipes=30, capture_precision=0.7, capture_window=3, seed=0)
    assert run['pool_exhausted'] is True
    assert run['n_swipes'] == 5


def test_tags_for_picks_one_per_axis_among_matches(monkeypatch):
    matched = {('style', 'Minimalist'), ('material', 'concrete'), ('material', 'wood')}
    monkeypatch.setattr(matching, 'score_ids',
                        lambda tags, ids: {ids[0]: 1.0 if tags[0].key in matched else 0.0})
    vocab_tags = [make_tag('style', 'Minimalist'), make_tag('style', 'Brutalist'),
                  make_tag('material', 'concrete'), make_tag('material', 'wood')]
    for seed in range(10):
        tags = simulate._tags_for('bld_000000', vocab_tags, np.random.default_rng(seed))
        assert 1 <= len(tags) <= 2
        assert len({t.axis for t in tags}) == len(tags)
        assert all(t.key in matched for t in tags)


@pytest.mark.django_db
def test_simulation_is_deterministic_and_writes_nothing(world, user_profile):
    _db_session(user_profile, [('bld_000000', 'like')])
    before = _counts()
    first = simulate.run_simulation(personas=2, n_negatives=120, seed=4)
    second = simulate.run_simulation(personas=2, n_negatives=120, seed=4)

    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    assert set(first['results']) == set(simulate.PERSONA_TYPES)
    assert set(first['results']['single']) == {'with', 'without'}
    assert first['results']['noisy']['with']['n'] == 2
    assert _counts() == before


# -- command -------------------------------------------------------------------
def _run(*args):
    out = io.StringIO()
    call_command('evaluate_taste', *args, stdout=out, stderr=io.StringIO())
    return out.getvalue()


@pytest.mark.django_db
def test_command_replay_json_and_text(world, user_profile):
    _db_session(user_profile, [(f'bld_{i:06d}', 'like') for i in range(8)])
    before = _counts()
    args = ('--mode', 'replay', '--negatives', '50', '--prefixes', '3,5')
    data = json.loads(_run(*args, '--json'))

    assert data['n_sessions'] == 1
    assert data['sessions_per_user'] == {str(user_profile.pk): 1}
    assert data['prefixes']['5']['n_targets'] == 3
    assert data == json.loads(_run(*args, '--json'))
    assert 'Sessions per user' in _run(*args)
    assert _counts() == before


@pytest.mark.django_db
def test_command_replay_with_no_sessions(world):
    assert json.loads(_run('--mode', 'replay', '--json'))['n_sessions'] == 0


def test_command_simulate_json_and_text(world):
    args = ('--mode', 'simulate', '--personas', '1', '--negatives', '120', '--tags', 'without')
    data = json.loads(_run(*args, '--json'))
    assert set(data['results']['dual']) == {'without'}
    assert 'Caveats' in _run(*args)


# -- fix cycle 1 ----------------------------------------------------------------
def test_corpus_draw_is_ordered_publishable_and_seeded(monkeypatch):
    cursor = MagicMock()
    cursor.fetchall.return_value = [(f'bld_{i:06d}',) for i in range(50)]
    connection = MagicMock()
    connection.cursor.return_value.__enter__.return_value = cursor
    monkeypatch.setattr(corpus, 'connections', {'buildings': connection})

    ids = corpus.publishable_ids()
    sql = cursor.execute.call_args[0][0]
    assert 'is_publishable = true' in sql and 'ORDER BY canonical_bld_id' in sql
    first = corpus.seeded_sample(ids, 10, '0:1', exclude_ids=ids[:5])
    assert first == corpus.seeded_sample(ids, 10, '0:1', exclude_ids=ids[:5])
    assert not set(first) & set(ids[:5])


def test_mmr_order_matches_the_engine_result_page(monkeypatch):
    from apps.recommendation import engine_taste
    rng = np.random.default_rng(11)
    base = _unit(rng.normal(size=DIM))
    matrix = np.stack([_unit(base + 1.5 * _unit(rng.normal(size=DIM))) for _ in range(40)])
    matrix[12] = matrix[33]                                   # duplicate building
    likes = [{'embedding': _unit(base + 0.5 * _unit(rng.normal(size=DIM))), 'round': i} for i in range(12)]
    centroids, center = engine.compute_taste_centroids(likes, 12)
    assert len(centroids) == 2

    k = 6
    nearest = np.argsort(-(matrix @ center), kind='stable')[:k * 3]
    assert {12, 33} <= set(nearest.tolist())                  # both reach the re-ranked head
    rows = [{'canonical_bld_id': int(i), 'embedding': '[' + ','.join(repr(float(x)) for x in matrix[i]) + ']'}
            for i in nearest]
    db = MagicMock()
    db._dictfetchall.return_value = rows
    monkeypatch.setattr(engine_taste, '_db', db)
    monkeypatch.setattr(engine_taste, '_row_to_card', lambda row: row['canonical_bld_id'])
    monkeypatch.setattr(engine_taste, '_centroid_cache', {})

    page = engine.get_top_k_mmr(likes, [], k=k, round_num=12)
    order = rankers.mmr_order(matrix, centroids, center, k, engine_taste.RC['mmr_penalty'])

    assert list(order[:k]) == page
    assert {12, 33} <= set(order[:k * 3].tolist())
    assert list(order).index(12) != list(order).index(33)
    assert sorted(order) == list(range(40))


def test_first_capture_needs_a_full_window():
    assert simulate.first_capture([0.9, 0.1, 0.8, 0.9, 0.7, 0.1], 0.7, 3) == 3
    assert simulate.first_capture([None, 0.9, 0.9, 0.1, 0.9], 0.7, 3) is None
    assert simulate.first_capture([None, 0.9], 0.7, 1) == 2


def test_both_tag_variants_are_judged_on_one_candidate_set(world, monkeypatch):
    calls = []
    real = simulate.run_persona

    def record(persona, tags, start_ids, pool_ids, pool_scores, embeddings, candidate_ids, *args):
        calls.append((persona['index'], persona['type'], bool(tags), set(pool_ids), tuple(candidate_ids)))
        return real(persona, tags, start_ids, pool_ids, pool_scores, embeddings, candidate_ids, *args)

    monkeypatch.setattr(simulate, 'run_persona', record)
    out = simulate.run_simulation(personas=1, n_negatives=20, max_swipes=5)

    by_kind = {}
    for _, kind, tagged, pool_ids, candidate_ids in calls:
        by_kind.setdefault(kind, {})[tagged] = (pool_ids, candidate_ids)
    for variants in by_kind.values():
        assert variants[True][1] == variants[False][1]
        assert variants[True][0] | variants[False][0] <= set(variants[True][1])
    for cells in out['results'].values():
        assert cells['with']['base_like_rate'] == cells['without']['base_like_rate']


def test_personas_without_matching_tags_are_left_out_of_the_with_cell(world, monkeypatch):
    monkeypatch.setattr(matching, 'score_ids', lambda tags, wanted: {})
    args = ('--mode', 'simulate', '--personas', '2', '--negatives', '120', '--max-swipes', '4')
    data = json.loads(_run(*args, '--json'))

    assert data['personas_without_matching_tags'] == 2
    assert data['results']['single']['with']['n'] == 0
    assert data['results']['single']['without']['n'] == 2
    assert set(data['results']['single']['without']['rankers']) == {'mmr', 'centroid'}
    assert 'personas_without_matching_tags: 2' in _run(*args)
    assert data['results']['single']['without_tagged_only']['n'] == 0
    assert 'without (tagged personas only)' in _run(*args)


@pytest.mark.parametrize('args', [
    ('--seed', '-1'), ('--min-likes', '0'), ('--max-per-user', '0'),
    ('--capture-precision', '0'), ('--capture-precision', '1.1'), ('--capture-window', '0'),
])
def test_command_rejects_bad_arguments(args):
    with pytest.raises(CommandError):
        _run('--mode', 'simulate', *args)


def test_tagged_only_without_cell_matches_the_with_persona_set(world, monkeypatch):
    first = list(world)[0]
    monkeypatch.setattr(matching, 'score_ids',
                        lambda tags, wanted: {i: 0.0 if i == first else 1.0 for i in wanted})
    out = simulate.run_simulation(personas=2, n_negatives=120, max_swipes=4)

    assert out['personas_without_matching_tags'] == 1
    cells = out['results']['single']
    assert (cells['with']['n'], cells['without']['n'], cells['without_tagged_only']['n']) == (1, 2, 1)


def test_command_rejects_one_negative_for_simulate(monkeypatch):
    with pytest.raises(CommandError):
        _run('--mode', 'simulate', '--negatives', '1')

    def too_few(**kwargs):
        raise ValueError('not enough publishable buildings with embeddings')

    monkeypatch.setattr(simulate, 'run_simulation', too_few)
    with pytest.raises(CommandError, match='not enough publishable'):
        _run('--mode', 'simulate')
