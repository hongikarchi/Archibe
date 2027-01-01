"""
test_theme_font.py -- Theme server-side persistence tests (design-system PR2).
The font column is no longer read or written.

Coverage:
  TestThemePatch          -- PATCH /api/v1/users/me/ valid, invalid; `font` is ignored
  TestThemeMeView         -- GET /api/v1/auth/me/ includes theme
  TestLoginResponseTheme  -- login response user object includes theme
"""
import importlib

import pytest
from django.contrib.auth.models import User
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import UserProfile


def _ensure_dev_login_urls():
    """Reload URL modules so the DEBUG-only dev-login route is registered."""
    from django.conf import settings
    if not settings.DEBUG:
        settings.DEBUG = True
    from django.urls import clear_url_caches
    import apps.accounts.urls
    import config.urls
    importlib.reload(apps.accounts.urls)
    importlib.reload(config.urls)
    clear_url_caches()


# ---------------------------------------------------------------------------
# Fixtures (mirror test_phase13_userprofile.py style)
# ---------------------------------------------------------------------------

@pytest.fixture
def tf_user_and_profile(db):
    """Fresh User + UserProfile for theme tests."""
    user = User.objects.create_user(
        username='tfuser', email='tf@example.com', password='pass123',
    )
    profile = UserProfile.objects.create(user=user, display_name='TF User')
    return user, profile


@pytest.fixture
def tf_auth_client(tf_user_and_profile):
    """Authenticated APIClient for the tf_user_and_profile user."""
    user, _ = tf_user_and_profile
    client = APIClient()
    refresh = RefreshToken.for_user(user)
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')
    return client


# ---------------------------------------------------------------------------
# TestThemePatch
# ---------------------------------------------------------------------------

class TestThemePatch:

    @pytest.mark.django_db
    def test_patch_theme_persisted(self, tf_user_and_profile, tf_auth_client):
        """PATCH with a valid theme returns 200 and it is stored on UserProfile."""
        user, _ = tf_user_and_profile
        response = tf_auth_client.patch(
            '/api/v1/users/me/',
            {'theme': 'ayu-light'},
            format='json',
        )
        assert response.status_code == 200
        # Re-fetch from DB to confirm persistence (not just serializer echo)
        profile = UserProfile.objects.get(user=user)
        assert profile.theme == 'ayu-light'

    @pytest.mark.django_db
    def test_patch_invalid_theme_returns_400(self, tf_user_and_profile, tf_auth_client):
        """PATCH with an unrecognised theme value returns 400."""
        response = tf_auth_client.patch(
            '/api/v1/users/me/',
            {'theme': 'bogus'},
            format='json',
        )
        assert response.status_code == 400

    @pytest.mark.django_db
    def test_patch_font_is_ignored(self, tf_user_and_profile, tf_auth_client):
        """An older client may still send `font`: no error, nothing stored, not echoed."""
        user, _ = tf_user_and_profile
        response = tf_auth_client.patch(
            '/api/v1/users/me/', {'theme': 'ayu-light', 'font': 'noto-serif'}, format='json',
        )
        assert response.status_code == 200
        assert 'font' not in response.json()
        assert UserProfile.objects.get(user=user).font == 'plex'


# ---------------------------------------------------------------------------
# TestThemeMeView
# ---------------------------------------------------------------------------

class TestThemeMeView:

    @pytest.mark.django_db
    def test_me_response_includes_theme(self, tf_user_and_profile, tf_auth_client):
        """GET /api/v1/auth/me/ response body includes the default theme."""
        response = tf_auth_client.get('/api/v1/auth/me/')
        assert response.status_code == 200
        data = response.json()
        assert 'theme' in data
        # Default must match the model default
        assert data['theme'] == 'github-light'
        assert 'font' not in data


# ---------------------------------------------------------------------------
# TestLoginResponseTheme
# ---------------------------------------------------------------------------

class TestLoginResponseTheme:

    @pytest.mark.django_db
    def test_dev_login_response_user_includes_theme(self, db, monkeypatch):
        """POST /api/v1/auth/dev-login/ response user object carries the theme field."""
        _TEST_SECRET = 'pytest_tf_dev_secret'
        _ensure_dev_login_urls()
        monkeypatch.setenv('DEV_LOGIN_SECRET', _TEST_SECRET)
        client = APIClient()
        response = client.post(
            '/api/v1/auth/dev-login/',
            {'secret': _TEST_SECRET},
            format='json',
        )
        assert response.status_code == 200
        data = response.json()
        assert 'user' in data
        user_obj = data['user']
        assert 'theme' in user_obj
        # Defaults: a freshly created dev-login profile uses the model default
        assert user_obj['theme'] == 'github-light'
        assert 'font' not in user_obj
