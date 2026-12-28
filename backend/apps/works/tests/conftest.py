"""Fixtures for the works tests. Environment and database: backend/conftest.py."""
import pytest


@pytest.fixture(autouse=True)
def _clear_throttle_counts():
    from django.core.cache import cache
    cache.clear()
