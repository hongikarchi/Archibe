"""Discovery draft board names (issue #688): the builder, the predicate, and the
flows that recognise a draft by its name.
"""
from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest
from django.utils import timezone

from apps.recommendation.discovery_feed import create_discovery_draft
from apps.recommendation.draft_name import build_draft_name, is_discovery_draft_name
from apps.recommendation.models import Project
from apps.recommendation.views.discovery import _resolve_promote_draft


@pytest.mark.parametrize('hour, ko, en', [
    (0, '새벽', 'early morning'), (5, '새벽', 'early morning'),
    (6, '아침', 'morning'), (10, '아침', 'morning'),
    (11, '낮', 'afternoon'), (16, '낮', 'afternoon'),
    (17, '저녁', 'evening'), (20, '저녁', 'evening'),
    (21, '밤', 'night'), (23, '밤', 'night'),
])
def test_name_by_hour_and_language(hour, ko, en):
    at = datetime(2027, 1, 2, hour, 59)
    assert build_draft_name(at, 'ko', []) == f'1월 2일 {ko}의 탐색'
    assert build_draft_name(at, 'en', []) == f'Jan 2 {en} finds'


@pytest.mark.parametrize('language, base', [
    ('ko', '12월 31일 밤의 탐색'), ('en', 'Dec 31 night finds'),
])
def test_taken_name_gets_a_number(language, base):
    at = datetime(2027, 12, 31, 22)
    assert build_draft_name(at, language, [base]) == f'{base} 2'
    assert build_draft_name(at, language, [base, f'{base} 2']) == f'{base} 3'
    assert is_discovery_draft_name(f'{base} 3')


def test_every_built_name_is_recognised():
    for month in range(1, 13):
        for hour in range(24):
            for language in ('ko', 'en'):
                name = build_draft_name(datetime(2027, month, 28, hour), language, [])
                assert is_discovery_draft_name(name), name


@pytest.mark.parametrize('name', [
    '1월 2일 밤의 탐색 기록', '나의 1월 2일 밤의 탐색', '1월 2일 밤의 탐색2', '1월의 탐색',
    'My night finds', 'Jan 2 night finds and more', 'January 2 night finds',
])
def test_near_miss_user_names_are_not_drafts(name):
    assert not is_discovery_draft_name(name)


@pytest.mark.django_db
def test_draft_takes_the_user_language_and_skips_taken_names(user_profile):
    user_profile.language = 'en'
    user_profile.save(update_fields=['language'])
    with patch.object(timezone, 'now', return_value=timezone.make_aware(datetime(2027, 1, 2, 22))):
        first = create_discovery_draft(user_profile)
        second = create_discovery_draft(user_profile)
    assert (first.name, second.name) == ('Jan 2 night finds', 'Jan 2 night finds 2')


def _like(client, bld_id, **extra):
    cursor = MagicMock()
    cursor.__enter__ = lambda s: s
    cursor.__exit__ = MagicMock(return_value=False)
    cursor.fetchone.return_value = (1,)
    with patch('apps.recommendation.views.discovery._dj_connections') as conns:
        conns.__getitem__.return_value.cursor.return_value = cursor
        res = client.post('/api/v1/discovery/feedback/',
                          {'canonical_bld_id': bld_id, 'action': 'like', **extra}, format='json')
    assert res.status_code == 200
    return res.json()


@pytest.mark.django_db
def test_second_like_with_draft_id_stays_on_new_form_board(auth_client, user_profile):
    draft_id = _like(auth_client, 'bld_000001')['draft_id']
    # Past the reuse window: only the id can bring the like back to this board.
    Project.objects.filter(pk=draft_id).update(created_at=timezone.now() - timedelta(hours=1))
    second = _like(auth_client, 'bld_000002', draft_id=draft_id)
    assert (second['draft_id'], second['draft_like_count']) == (draft_id, 2)
    assert Project.objects.filter(user=user_profile).count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize('name', [
    '1월 2일 밤의 탐색', 'Jan 2 night finds 2', 'discovery_260604_1430',
])
def test_promote_without_draft_id_finds_the_draft(user_profile, name):
    draft = Project.objects.create(user=user_profile, name=name)
    Project.objects.create(user=user_profile, name='My night finds')   # newer, not a draft
    assert _resolve_promote_draft(user_profile, None) == draft
