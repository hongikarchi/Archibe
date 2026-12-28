"""Fixtures for the accounts tests. Environment and database: backend/conftest.py."""
import pytest


@pytest.fixture
def user_profile(db):
    """Create a Django User + UserProfile for testing."""
    from django.contrib.auth.models import User
    from apps.accounts.models import UserProfile
    user = User.objects.create_user(
        username='testuser', email='test@test.com', password='testpass123',
    )
    profile = UserProfile.objects.create(user=user, display_name='Test User')
    return profile


@pytest.fixture
def auth_client(user_profile):
    """APIClient with JWT Bearer token for the test user."""
    from rest_framework.test import APIClient
    from rest_framework_simplejwt.tokens import RefreshToken
    client = APIClient()
    refresh = RefreshToken.for_user(user_profile.user)
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
    return client


@pytest.fixture
def api_client():
    """Unauthenticated APIClient."""
    from rest_framework.test import APIClient
    return APIClient()


@pytest.fixture(autouse=True)
def _clear_throttle_counts():
    from django.core.cache import cache
    cache.clear()
