"""An uploaded picture is never orphaned: not overwritten by a provider's, and a
failed removal is written down."""
from unittest.mock import MagicMock

import pytest
from django.contrib.auth.models import User
from django.test import override_settings
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts import storage
from apps.accounts.models import PendingFileDeletion, SocialAccount, UserProfile
from apps.accounts.views.auth import _get_or_create_user

BASE = 'https://pictures.example.com'
OURS = f'{BASE}/avatars/{"a" * 32}.webp'
LOCAL = f'http://testserver/media/avatars/{"b" * 32}.webp'
THEIRS = 'https://lh3.googleusercontent.com/a/new'


@pytest.fixture(autouse=True)
def _storage_settings(settings):
    settings.AVATAR_PUBLIC_BASE_URL = BASE
    settings.AVATAR_R2_ENABLED = True


def _profile(avatar_url, **fields):
    user = User.objects.create_user(username='u', email='u@example.com')
    return UserProfile.objects.create(
        user=user, display_name='u', handle='u', avatar_url=avatar_url, **fields)


def _login(email_verified=True):
    return _get_or_create_user(
        'google', 'g-1', 'u@example.com', 'u', THEIRS, email_verified=email_verified)


@pytest.mark.django_db
@pytest.mark.parametrize('linked', [True, False], ids=['known-social', 'email-match'])
@pytest.mark.parametrize('current, expected', [
    (OURS, OURS), (LOCAL, LOCAL), ('https://lh3.googleusercontent.com/a/old', THEIRS), (None, THEIRS),
])
def test_login_keeps_an_uploaded_picture(linked, current, expected):
    profile = _profile(current)
    if linked:
        SocialAccount.objects.create(user=profile, provider='google', provider_id='g-1')
    assert _login().pk == profile.pk
    profile.refresh_from_db()
    assert profile.avatar_url == expected
    assert SocialAccount.objects.filter(user=profile).count() == 1


@pytest.mark.django_db
@pytest.mark.parametrize('current, expected', [(OURS, OURS), (None, THEIRS)])
def test_guest_promote_keeps_an_uploaded_picture(monkeypatch, current, expected):
    profile = _profile(current, is_guest=True)
    monkeypatch.setattr('apps.accounts.views.auth._exchange_google_code', lambda code: {
        'provider_id': 'g-1', 'email': 'new@example.com', 'display_name': 'n',
        'avatar_url': THEIRS, 'email_verified': True,
    })
    client = APIClient()
    client.credentials(
        HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(profile.user).access_token}')
    response = client.post('/api/v1/auth/promote/', {'code': 'x'}, format='json')
    assert response.status_code == 200
    profile.refresh_from_db()
    assert profile.avatar_url == expected and profile.is_guest is False


@pytest.mark.django_db
def test_failed_removal_leaves_a_row(monkeypatch):
    monkeypatch.setattr(storage, '_delete_r2', MagicMock(side_effect=ConnectionError('down')))
    storage.delete_avatar(OURS)
    row = PendingFileDeletion.objects.get()
    assert (row.storage, row.key) == ('avatar', OURS)


@pytest.mark.django_db
def test_unconfigured_storage_leaves_a_row(settings):
    settings.AVATAR_R2_ENABLED = False
    storage.delete_avatar(OURS)
    assert PendingFileDeletion.objects.get().key == OURS


@pytest.mark.django_db
def test_successful_or_foreign_removal_leaves_none(monkeypatch):
    monkeypatch.setattr(storage, '_delete_r2', MagicMock())
    storage.delete_avatar(OURS)
    storage.delete_avatar(THEIRS)
    assert not PendingFileDeletion.objects.exists()


@pytest.mark.django_db
def test_replacing_a_picture_whose_removal_fails_leaves_a_row(monkeypatch, tmp_path):
    from io import BytesIO

    from django.core.files.uploadedfile import SimpleUploadedFile
    from PIL import Image

    monkeypatch.setattr(storage, '_delete_filesystem', MagicMock(side_effect=OSError('busy')))
    profile = _profile(LOCAL)
    client = APIClient()
    client.force_authenticate(profile.user)
    picture = BytesIO()
    Image.new('RGB', (8, 8)).save(picture, 'PNG')
    upload = SimpleUploadedFile('p.png', picture.getvalue(), content_type='image/png')
    with override_settings(AVATAR_R2_ENABLED=False, MEDIA_ROOT=str(tmp_path)):
        response = client.post('/api/v1/users/me/avatar/', {'avatar': upload}, format='multipart')
    assert response.status_code == 200
    assert PendingFileDeletion.objects.get().key == LOCAL
