"""Fixtures for the visits tests. Environment and database: backend/conftest.py."""
import pytest


@pytest.fixture(autouse=True)
def _clear_cache():
    """Throttle counters live in the cache -- isolate every test."""
    from django.core.cache import cache
    cache.clear()
    yield
    cache.clear()
