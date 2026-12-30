"""Fixtures for the admin_dashboard tests. Environment and database: backend/conftest.py."""
import pytest


@pytest.fixture(autouse=True)
def _clear_cache():
    """Throttle counters + stats/github caches live in the cache -- isolate every test."""
    from django.core.cache import cache
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api_client():
    from rest_framework.test import APIClient
    return APIClient()


@pytest.fixture
def admin_client(db, settings):
    from apps.admin_dashboard.testing import make_operator_client
    client, _user = make_operator_client(settings)
    return client
