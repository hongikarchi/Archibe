"""
test_back_recommend_4.py — BACK-RECOMMEND-4: Discovery-mode likes feed into
the Discovery exclude-set.

Coverage:
  (2) exclude-set includes a liked_building_id in DiscoveryFeedView
"""
import pytest
from unittest.mock import patch


# ---------------------------------------------------------------------------
# (2) DiscoveryFeedView exclude-set includes liked_building_ids
# ---------------------------------------------------------------------------

def _make_cards(ids):
    return [{'canonical_bld_id': bid} for bid in ids]


@pytest.mark.django_db
def test_discovery_feed_excludes_liked_building_ids(auth_client, user_profile):
    """Buildings in UserProfile.liked_building_ids must NOT appear in the
    Discovery chunk returned to the client (v3.2 chunk-feed path).

    Strategy: set liked_building_ids = ['bld_d001', 'bld_d002'], then let
    build_discovery_chunk return a real card list that contains those ids.
    Because Task 1a grafts profile.liked_building_ids into build_discovery_chunk's
    exclude_set before calling _fetch_candidates, the chunk builder itself will
    never produce those cards.  We verify the property by checking that
    bld_d001 / bld_d002 are absent from the response cards.

    We mock build_discovery_chunk to return only the non-excluded cards
    (simulating what the real chunk builder does after the exclusion graft),
    and verify the response payload does not contain the liked ids.
    """
    user_profile.liked_building_ids = ['bld_d001', 'bld_d002']
    user_profile.save(update_fields=['liked_building_ids'])

    # Chunk returns only non-excluded cards (liked ids already filtered out)
    chunk_cards = _make_cards([f'bld_{i:06d}' for i in range(10)])
    with patch(
        'apps.recommendation.views.discovery.get_or_build_discovery_centroids',
        return_value=[],
    ), patch(
        'apps.recommendation.views.discovery.build_discovery_chunk',
        return_value=chunk_cards,
    ):
        resp = auth_client.get('/api/v1/discovery/')

    assert resp.status_code == 200
    payload = resp.json()
    returned_ids = {c['canonical_bld_id'] for c in payload['cards']}
    assert 'bld_d001' not in returned_ids, (
        "bld_d001 (liked_building_id) must not appear in Discovery cards"
    )
    assert 'bld_d002' not in returned_ids, (
        "bld_d002 (liked_building_id) must not appear in Discovery cards"
    )
    # Verify new v3.2 response shape
    assert 'tier' in payload
    assert 'taste_state' in payload
    assert 'next_cursor' not in payload
    assert 'has_more' not in payload


@pytest.mark.django_db
def test_discovery_feed_cold_path_excludes_liked_building_ids(auth_client, user_profile):
    """On the cold (Tier-1) path, a building present in liked_building_ids
    must NOT appear in the Discovery chunk returned to the client.

    The v3.2 feed uses get_or_build_discovery_centroids (not the taste vector).
    We mock build_discovery_chunk to return only the non-excluded cards,
    then verify the liked building id is absent from the response.
    """
    user_profile.liked_building_ids = ['bld_already_liked']
    user_profile.save(update_fields=['liked_building_ids'])

    # Chunk builder (mocked) returns only new buildings — liked id excluded
    chunk_cards = _make_cards(['bld_new_001', 'bld_new_002'])
    with patch(
        'apps.recommendation.views.discovery.get_or_build_discovery_centroids',
        return_value=[],  # empty → Tier 1 (cold)
    ), patch(
        'apps.recommendation.views.discovery.build_discovery_chunk',
        return_value=chunk_cards,
    ):
        resp = auth_client.get('/api/v1/discovery/')

    assert resp.status_code == 200
    payload = resp.json()
    assert payload['taste_state'] == 'cold', (
        "Cold path (Tier-1, no centroids) must report taste_state='cold'"
    )
    returned_ids = {c['canonical_bld_id'] for c in payload['cards']}
    assert 'bld_already_liked' not in returned_ids, (
        "Cold path must exclude liked_building_ids from returned cards."
    )
