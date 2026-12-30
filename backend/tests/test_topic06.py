"""
test_topic06.py -- default clustering path of compute_taste_centroids.

Unit-level (no DB): synthetic embeddings, centroid cache cleared before each test.
"""
import numpy as np
from django.conf import settings

from apps.recommendation.engine import (
    compute_taste_centroids,
    clear_centroid_cache,
)


def _unit_vec(seed, dim=384):
    """Return a deterministic L2-normalised vector."""
    rng = np.random.RandomState(seed)
    v = rng.randn(dim)
    return v / np.linalg.norm(v)


def _like_entry(seed, round_num=1):
    """Build a like_vectors entry dict with a normalised embedding."""
    return {'embedding': _unit_vec(seed).tolist(), 'round': round_num}


class TestDefaultClustering:

    def setup_method(self):
        """Clear centroid cache before each test."""
        clear_centroid_cache()

    def test_multimodal_uses_k2_kmeans(self, monkeypatch):
        """Once multimodal routing is allowed, k=2 KMeans is used."""
        monkeypatch.setitem(settings.RECOMMENDATION, 'min_likes_for_multimodal', 4)

        likes = [_like_entry(i) for i in range(4)]
        centroids, _ = compute_taste_centroids(likes, round_num=4)
        # Default k_clusters=2 and N=4 >= min_likes_for_multimodal => two centroids.
        assert len(centroids) == 2

    def test_n_equals_1_uses_early_return(self):
        centroids, _ = compute_taste_centroids([_like_entry(0)], round_num=1)
        assert len(centroids) == 1
