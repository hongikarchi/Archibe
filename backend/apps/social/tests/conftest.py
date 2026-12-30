"""Fixtures for the social tests. Environment and database: backend/conftest.py."""
import pytest


def _make_user_and_profile(username, email):
    """Helper: create a Django User + UserProfile."""
    from django.contrib.auth.models import User
    from apps.accounts.models import UserProfile
    user = User.objects.create_user(username=username, email=email, password='testpass123')
    profile = UserProfile.objects.create(user=user, display_name=username.capitalize())
    return user, profile


def _auth_client(user):
    """Helper: return authenticated APIClient for a given user."""
    from rest_framework.test import APIClient
    from rest_framework_simplejwt.tokens import RefreshToken
    client = APIClient()
    refresh = RefreshToken.for_user(user)
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
    return client


@pytest.fixture(autouse=True)
def _clear_cache():
    """Feed candidate cache + throttle counters live in the cache; isolate tests."""
    from django.core.cache import cache
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def user_a(db):
    user, profile = _make_user_and_profile('alice', 'alice@example.com')
    return user, profile


@pytest.fixture
def user_b(db):
    user, profile = _make_user_and_profile('bob', 'bob@example.com')
    return user, profile


@pytest.fixture
def user_c(db):
    user, profile = _make_user_and_profile('carol', 'carol@example.com')
    return user, profile


@pytest.fixture
def auth_client_a(user_a):
    user, _ = user_a
    return _auth_client(user)


@pytest.fixture
def auth_client_b(user_b):
    user, _ = user_b
    return _auth_client(user)


@pytest.fixture
def anon_client():
    from rest_framework.test import APIClient
    return APIClient()
