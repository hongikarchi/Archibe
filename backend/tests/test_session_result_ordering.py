"""
test_session_result_ordering.py -- the session result returns the engine's top-K
in the engine's order, from a single fetch.
"""
from unittest.mock import MagicMock

import pytest
from django.conf import settings

from apps.recommendation import engine
from apps.recommendation.models import AnalysisSession, Project

IDS = [f'B{i:05d}' for i in range(5)]


def _cards():
    return [{'canonical_bld_id': bid, 'name': f'Building {bid}', 'metadata': {}} for bid in IDS]


def _make_session(user_profile, like_vectors):
    project = Project.objects.create(
        user=user_profile,
        name='Result Ordering',
        liked_ids=[{'id': IDS[0], 'intensity': 1.0}],
    )
    return AnalysisSession.objects.create(
        user=user_profile,
        project=project,
        status='completed',
        like_vectors=like_vectors,
        preference_vector=[0.1] * 384,
        exposed_ids=[],
    )


@pytest.mark.django_db
def test_with_like_vectors_single_mmr_fetch_in_order(user_profile, auth_client, monkeypatch):
    monkeypatch.setitem(settings.RECOMMENDATION, 'top_k_results', 5)
    mmr = MagicMock(return_value=_cards())
    monkeypatch.setattr(engine, 'get_top_k_mmr', mmr)
    session = _make_session(user_profile, [{'embedding': [1.0] + [0.0] * 383, 'round': 1}])

    resp = auth_client.get(f'/api/v1/analysis/sessions/{session.session_id}/result/')

    assert resp.status_code == 200
    assert [c['canonical_bld_id'] for c in resp.json()['predicted_images']] == IDS
    mmr.assert_called_once()
    assert mmr.call_args.kwargs['k'] == 5


@pytest.mark.django_db
def test_without_like_vectors_uses_pref_vector_results(user_profile, auth_client, monkeypatch):
    top_k = MagicMock(return_value=_cards())
    monkeypatch.setattr(engine, 'get_top_k_results', top_k)
    session = _make_session(user_profile, [])

    resp = auth_client.get(f'/api/v1/analysis/sessions/{session.session_id}/result/')

    assert resp.status_code == 200
    assert [c['canonical_bld_id'] for c in resp.json()['predicted_images']] == IDS
    top_k.assert_called_once()
