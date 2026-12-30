"""Discovery centroids are built from the 50 most recent likes (#545 D3)."""
from datetime import timedelta
from unittest.mock import patch

import numpy as np
import pytest
from django.core.cache import cache
from django.utils import timezone

from apps.recommendation.caches import get_or_build_discovery_centroids
from apps.recommendation.models import Project


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


def _board(profile, name, ids, age_days):
    project = Project.objects.create(
        user=profile, name=name,
        liked_ids=[{'id': bid, 'intensity': 1.0} for bid in ids],
    )
    # created_at is auto_now_add, so set it explicitly to fix the board order.
    Project.objects.filter(pk=project.pk).update(
        created_at=timezone.now() - timedelta(days=age_days),
    )


def _build(profile):
    """Run the builder; return (ids requested, like_vectors passed to clustering)."""
    def embeddings(ids):
        # The first component identifies the building inside like_vectors.
        return {bid: np.array([float(bid.split('_')[1])]) for bid in ids}

    with patch('apps.recommendation.engine.get_pool_embeddings', side_effect=embeddings) as emb, \
         patch('apps.recommendation.engine.compute_taste_centroids',
               return_value=([np.array([1.0])], None)) as compute:
        get_or_build_discovery_centroids(profile)
    return emb.call_args.args[0], compute.call_args.args[0]


def _ids(start, stop):
    return [f'bld_{n}' for n in range(start, stop)]


@pytest.mark.django_db
def test_keeps_the_50_newest_likes_in_chronological_order(user_profile):
    # A higher number is a later like. Each list is append-ordered.
    _board(user_profile, 'old', _ids(0, 30), age_days=3)
    _board(user_profile, 'middle', _ids(30, 55), age_days=2)
    _board(user_profile, 'new', _ids(55, 75), age_days=1)

    requested, like_vectors = _build(user_profile)

    # All of 'new' and 'middle', only the 5 newest likes of 'old'.
    assert requested == _ids(25, 75)
    assert [lv['embedding'][0] for lv in like_vectors] == list(range(25, 75))
    assert [lv['round'] for lv in like_vectors] == list(range(50))


@pytest.mark.django_db
def test_keeps_every_like_at_or_under_the_cap(user_profile):
    # bld_1 is liked in both boards and counts twice.
    _board(user_profile, 'old', _ids(0, 3), age_days=2)
    _board(user_profile, 'new', ['bld_1', 'bld_3'], age_days=1)

    requested, like_vectors = _build(user_profile)

    assert requested == ['bld_0', 'bld_1', 'bld_2', 'bld_1', 'bld_3']
    assert [lv['round'] for lv in like_vectors] == list(range(5))
