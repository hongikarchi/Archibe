"""Guards on social sign-in (#579): staff accounts, Kakao's address flags, throttles (#384)."""
from unittest.mock import MagicMock

import pytest
from django.contrib.auth.models import User
from django.db import IntegrityError
from rest_framework.test import APIClient

from apps.accounts.models import SocialAccount, UserProfile
from apps.accounts.views import auth

KAKAO_URI = 'http://localhost:5173/auth/kakao/callback'
ADDRESS = 'person@example.com'


def _account(is_staff, email=ADDRESS):
    user = User.objects.create_user(username='existing', email=email, is_staff=is_staff)
    return UserProfile.objects.create(user=user, handle='existing', display_name='existing')


@pytest.fixture
def kakao(monkeypatch, settings):
    """Sign in with Kakao; Kakao's own answers are faked at the HTTP level."""
    settings.KAKAO_REDIRECT_URIS = [KAKAO_URI]

    def login(**account):
        account = {'email': ADDRESS, 'is_email_verified': True, 'is_email_valid': True, **account}
        me = {'id': 777, 'kakao_account': {k: v for k, v in account.items() if v is not None}}
        monkeypatch.setattr(auth.requests, 'post', lambda *a, **k: MagicMock(
            status_code=200, json=lambda: {'access_token': 't'}))
        monkeypatch.setattr(auth.requests, 'get', lambda *a, **k: MagicMock(
            status_code=200, json=lambda: me))
        return APIClient().post(
            '/api/v1/auth/social/kakao/', {'code': 'c', 'redirect_uri': KAKAO_URI}, format='json')
    return login


def _assert_refused(response):
    assert response.status_code == 403
    assert response.json() == {'detail': 'use_google'}
    assert not SocialAccount.objects.filter(provider='kakao').exists()


@pytest.mark.django_db
class TestStaffAccount:
    @pytest.mark.parametrize('email', [ADDRESS, 'Person@Example.com'])
    def test_kakao_is_sent_to_google(self, kakao, email):
        _account(is_staff=True, email=email)
        _assert_refused(kakao())
        assert User.objects.count() == 1

    def test_kakao_is_sent_to_google_after_a_lost_race(self, kakao, monkeypatch):
        """The staff account appears between the look-up and the retry."""
        def lose(*args):
            _account(is_staff=True)
            raise IntegrityError('handle taken')
        monkeypatch.setattr(auth, '_create_social_user', lose)
        _assert_refused(kakao())

    def test_an_existing_kakao_link_still_works(self, kakao):
        profile = _account(is_staff=True)
        SocialAccount.objects.create(provider='kakao', provider_id='777', user=profile)
        r = kakao()
        assert r.status_code == 200
        assert r.json()['user']['user_id'] == profile.user_id

    def test_google_links(self, monkeypatch):
        profile = _account(is_staff=True)
        monkeypatch.setattr(auth, '_exchange_google_code', lambda code: {
            'provider_id': 'g1', 'email': ADDRESS, 'email_verified': True,
            'display_name': '', 'avatar_url': ''})
        r = APIClient().post('/api/v1/auth/social/google/', {'code': 'c'}, format='json')
        assert r.status_code == 200
        assert r.json()['user']['user_id'] == profile.user_id
        assert SocialAccount.objects.get(provider='google').user == profile


@pytest.mark.django_db
class TestKakaoAddress:
    def test_verified_and_valid_links_an_ordinary_account(self, kakao):
        profile = _account(is_staff=False)
        r = kakao()
        assert r.status_code == 200
        assert r.json()['user']['user_id'] == profile.user_id
        assert SocialAccount.objects.get(provider='kakao').user == profile

    @pytest.mark.parametrize('flags', [
        {'is_email_valid': False},
        {'is_email_verified': False},
        {'is_email_valid': None},  # None = the field is absent
        {'is_email_verified': None},
    ])
    def test_otherwise_a_new_account_without_the_address(self, kakao, flags):
        profile = _account(is_staff=False)
        r = kakao(**flags)
        assert r.status_code == 200
        created = SocialAccount.objects.get(provider='kakao').user
        assert created != profile
        assert created.user.email == ''


@pytest.mark.django_db
class TestThrottles:
    @pytest.mark.parametrize('path, limit, let_through', [
        ('social/google', 30, 400),
        ('social/kakao', 30, 400),
        ('social/naver', 30, 404),  # switched off
        ('token/refresh', 120, 400),
    ])
    def test_rate_per_address(self, path, limit, let_through):
        def post(address):
            # Empty body: refused with let_through until the limit.
            return APIClient().post(f'/api/v1/auth/{path}/', {}, format='json',
                                    HTTP_X_FORWARDED_FOR=address).status_code

        assert {post('203.0.113.7') for _ in range(limit)} == {let_through}
        assert post('203.0.113.7') == 429
        assert post('198.51.100.4') == let_through

    def test_each_has_a_count_of_its_own(self):
        views = (auth.GoogleLoginView, auth.KakaoLoginView, auth.NaverLoginView, auth.TokenRefreshView)
        assert len({t.scope for v in views for t in v.throttle_classes}) == 4
