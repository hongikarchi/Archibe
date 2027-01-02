"""Fixtures for the recommendation tests. Environment and database: backend/conftest.py."""
from unittest.mock import patch

import pytest


@pytest.fixture
def user_profile(db):
    from django.contrib.auth.models import User
    from apps.accounts.models import UserProfile
    user = User.objects.create_user(
        username='testuser', email='test@test.com', password='testpass123',
    )
    profile = UserProfile.objects.create(user=user, display_name='Test User')
    return profile


@pytest.fixture
def other_profile(db):
    from django.contrib.auth.models import User
    from apps.accounts.models import UserProfile
    user = User.objects.create_user(
        username='otheruser', email='other@test.com', password='testpass123',
    )
    profile = UserProfile.objects.create(user=user, display_name='Other User')
    return profile


@pytest.fixture
def auth_client(user_profile):
    from rest_framework.test import APIClient
    from rest_framework_simplejwt.tokens import RefreshToken
    client = APIClient()
    refresh = RefreshToken.for_user(user_profile.user)
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
    return client


@pytest.fixture
def other_auth_client(other_profile):
    from rest_framework.test import APIClient
    from rest_framework_simplejwt.tokens import RefreshToken
    client = APIClient()
    refresh = RefreshToken.for_user(other_profile.user)
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
    return client


@pytest.fixture
def api_client():
    from rest_framework.test import APIClient
    return APIClient()


@pytest.fixture
def admin_client(db, settings):
    """Full IsAdminOperator user (ADMIN-DASH-1): staff + allow-listed + Google + non-guest."""
    from apps.admin_dashboard.testing import make_operator_client
    client, _user = make_operator_client(settings)
    return client


@pytest.fixture
def mocked_report_keeps_its_name():
    """The view names a report from tags (test_persona_name.py). For tests about
    what happens to a name afterwards, the mocked report's own name stays."""
    with patch('apps.recommendation.views.reports.persona_name_for'), \
         patch('apps.recommendation.views.reports.apply_persona_name'):
        yield


@pytest.fixture(autouse=True)
def _promote_prefetch_off_by_default(monkeypatch):
    """Keep the promote-prefetch background thread out of unrelated tests.

    test_promote_prefetch.py re-enables it explicitly.
    """
    from django.conf import settings
    monkeypatch.setitem(
        settings.RECOMMENDATION, 'discovery_promote_prefetch_enabled', False,
    )


@pytest.fixture(autouse=True)
def _fresh_tag_set_cache():
    """No matching snapshot / tag set may leak between tests."""
    from apps.recommendation.taste_start import matching
    matching.clear_tag_set_cache()
    yield
    matching.clear_tag_set_cache()
