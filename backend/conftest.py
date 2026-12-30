"""
conftest.py -- pytest fixtures for every backend test.

Sets environment variables before the Django settings import, then picks the test
database (tests/database.py: SQLite, or a local PostgreSQL with TEST_ON_POSTGRES=1).
An app's own tests/conftest.py holds only that app's fixtures.
"""
import os

# Environment variables must be set BEFORE Django settings import.
# DJANGO_SETTINGS_MODULE is NOT in pytest.ini (removed so pytest-django's
# pytest_load_initial_conftests hook does not import settings before this conftest
# module runs). Instead conftest sets it here, then calls django.setup() explicitly.
# With load_dotenv guarded under pytest (settings.py), these setdefaults are the
# sole source of required vars for plain `pytest` runs. CI pre-sets them in the job env.
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
os.environ.setdefault('DJANGO_SECRET_KEY', 'test-secret-key-for-pytest-only-not-production-use')
# settings.py requires DB_* and BUILDINGS_DB_*; SQLite runs do not use them.
os.environ.setdefault('DB_HOST', 'localhost')
os.environ.setdefault('DB_PORT', '5432')
os.environ.setdefault('DB_NAME', 'testdb')
os.environ.setdefault('DB_USER', 'testuser')
os.environ.setdefault('DB_PASSWORD', 'testpass')
os.environ.setdefault('BUILDINGS_DB_HOST', 'localhost')
os.environ.setdefault('BUILDINGS_DB_PORT', '5432')
os.environ.setdefault('BUILDINGS_DB_NAME', 'buildings_testdb')
os.environ.setdefault('BUILDINGS_DB_USER', 'testuser')
os.environ.setdefault('BUILDINGS_DB_PASSWORD', 'testpass')
os.environ.setdefault('DJANGO_DEBUG', 'True')
os.environ.setdefault('DEV_LOGIN_SECRET', 'test_secret_123')
os.environ.setdefault('GEMINI_API_KEY', 'test-gemini-key')

import django  # noqa: E402
import pytest  # noqa: E402 — must follow os.environ.setdefault block (env before Django import)
from django.conf import settings as django_settings  # noqa: E402

from tests.database import configure_test_databases  # noqa: E402

configure_test_databases(django_settings.DATABASES, os.environ)
django.setup()


@pytest.fixture
def user_profile(db):
    """Create a Django User + UserProfile for testing."""
    from django.contrib.auth.models import User
    from apps.accounts.models import UserProfile
    user = User.objects.create_user(
        username='testuser', email='test@test.com', password='testpass123',
    )
    profile = UserProfile.objects.create(user=user, display_name='TestUser', handle='TestUser')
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
def _patch_last_liked_renderable_count():
    """Default the PATCH last-liked guard's buildings lookup to 'every id renders'.

    views.projects._count_renderable queries canonical_v2_buildings (owned by
    Make DB, absent in the test DB) via connections['buildings']. Count every
    queried id as publishable; tests needing other counts patch
    _count_renderable or views.projects.connections themselves.
    """
    from unittest.mock import MagicMock, patch as _patch
    cur = MagicMock()
    state = {}
    cur.execute.side_effect = lambda sql, params: state.__setitem__('n', len(params[0]))
    cur.fetchone.side_effect = lambda: (state.get('n', 0),)
    conn = MagicMock()
    conn.__getitem__.return_value.cursor.return_value.__enter__.return_value = cur
    with _patch('apps.recommendation.views.projects.connections', conn):
        yield


def pytest_configure(config):
    config.addinivalue_line(
        'markers', 'admin_dev_open: keep the local-DEBUG admin bypass live for this test')
    config.addinivalue_line(
        'markers', 'real_consent: keep the consent gate of the AI endpoints live for this test')


@pytest.fixture(autouse=True)
def _admin_dev_open_off(request, monkeypatch):
    """Tests run with DJANGO_DEBUG=True on a local database, which would satisfy
    admin_dev_open() and open the admin gate everywhere. Keep the production gate
    by default; tests of the bypass itself opt in with @pytest.mark.admin_dev_open."""
    if request.node.get_closest_marker('admin_dev_open'):
        return
    monkeypatch.setattr('apps.admin_dashboard.permissions.admin_dev_open', lambda: False)


@pytest.fixture(autouse=True)
def _consent_given(request, monkeypatch):
    """Accounts made by fixtures carry no consent records. Tests of the gate
    itself opt out with @pytest.mark.real_consent."""
    if request.node.get_closest_marker('real_consent'):
        return
    monkeypatch.setattr(
        'apps.accounts.permissions.HasCurrentConsent.has_permission',
        lambda self, request, view: True)


@pytest.fixture(autouse=True)
def _file_removal_inline(monkeypatch):
    """The removal after an account deletion runs on the test's own thread and connection."""
    monkeypatch.setattr('apps.accounts.deletion._in_background', lambda function: function())
