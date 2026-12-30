"""raw_query (what the owner typed) reaches the owner only."""
import pytest
from django.contrib.auth.models import User
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.accounts.models import UserProfile
from apps.recommendation.models import Project

pytestmark = pytest.mark.django_db

TYPED = 'a quiet brick house near my parents'


@pytest.fixture
def board():
    cache.clear()
    user = User.objects.create_user(username='owner')
    owner = UserProfile.objects.create(user=user, display_name='owner', handle='owner')
    return Project.objects.create(user=owner, name='b', visibility='public', raw_query=TYPED)


def _client(user=None):
    client = APIClient()
    if user:
        client.force_authenticate(user)
    return client


def _viewer():
    user = User.objects.create_user(username='viewer')
    UserProfile.objects.create(user=user, display_name='viewer', handle='viewer')
    return user


@pytest.mark.parametrize('order', ['owner-first', 'others-first'])
def test_detail_and_its_cache(board, order):
    url = f'/api/v1/projects/{board.project_id}/'
    viewers = [(board.user.user, TYPED), (_viewer(), None), (None, None)]
    if order == 'others-first':
        viewers.reverse()
    for user, expected in viewers * 2:  # the second round is served from the cache
        response = _client(user).get(url)
        assert response.status_code == 200
        assert response.json()['raw_query'] == expected


def test_public_list(board):
    url = f'/api/v1/users/{board.user.user.id}/projects/'
    for user, expected in ((board.user.user, TYPED), (_viewer(), None), (None, None)):
        assert [p['raw_query'] for p in _client(user).get(url).json()['results']] == [expected]
