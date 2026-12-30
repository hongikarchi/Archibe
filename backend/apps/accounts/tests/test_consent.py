"""Consent: onboarding, POST /auth/consent/, and the consent_required flag."""
import pytest
from django.conf import settings
from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import ConsentRecord, UserProfile

ONBOARDING = '/api/v1/auth/onboarding/'
CONSENT = '/api/v1/auth/consent/'
ME = '/api/v1/auth/me/'
AGREE = {'consent_accepted': True, 'age_confirmed': True, 'consent_policy_version': '2.0'}


def _account(username='u1', **fields):
    user = User.objects.create_user(username=username)
    profile = UserProfile.objects.create(user=user, display_name=username, **fields)
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(user).access_token}')
    return profile, client


def _records(profile):
    return sorted(ConsentRecord.objects.filter(user=profile).values_list('kind', 'policy_version'))


BOTH = [('age_18', '2.0'), ('terms', '2.0')]

BAD_BODIES = [
    ({'consent_accepted': False}, 'consent_required'),
    ({'consent_accepted': 'true'}, 'consent_required'),
    ({'age_confirmed': None}, 'age_required'),
    ({'age_confirmed': False}, 'age_required'),
    ({'age_confirmed': 'true'}, 'age_required'),
    ({'consent_policy_version': None}, 'policy_outdated'),
    ({'consent_policy_version': '1.0'}, 'policy_outdated'),
]


def test_policy_version():
    assert settings.CONSENT_POLICY_VERSION == '2.0'
    assert settings.REPORT_RETENTION_DAYS == 3 * 365


@pytest.mark.django_db
class TestOnboarding:
    BODY = {'handle': 'my_id', 'onboarding_role': 'student', **AGREE}

    @pytest.mark.parametrize('change, detail', BAD_BODIES)
    def test_refused_and_nothing_written(self, change, detail):
        profile, client = _account()
        body = {k: v for k, v in {**self.BODY, **change}.items() if v is not None}
        response = client.post(ONBOARDING, body, format='json')
        assert (response.status_code, response.data['detail']) == (400, detail)
        profile.refresh_from_db()
        assert profile.consent_accepted_at is None and profile.handle is None
        assert _records(profile) == []

    def test_writes_both_records(self):
        profile, client = _account()
        response = client.post(ONBOARDING, self.BODY, format='json')
        assert response.status_code == 200
        assert response.data['consent_required'] is False
        assert response.data['onboarding_required'] is False
        assert _records(profile) == BOTH
        profile.refresh_from_db()
        assert profile.consent_policy_version == '2.0'

    def test_record_failure_rolls_the_profile_back(self, monkeypatch):
        profile, client = _account()

        def boom(_profile):
            raise RuntimeError('boom')
        monkeypatch.setattr('apps.accounts.views.auth.record_consent', boom)
        with pytest.raises(RuntimeError):
            client.post(ONBOARDING, self.BODY, format='json')
        profile.refresh_from_db()
        assert profile.consent_accepted_at is None and profile.handle is None


@pytest.mark.django_db
class TestConsentRequired:
    def test_old_account(self):
        _, client = _account(consent_accepted_at=timezone.now(), consent_policy_version='1.0')
        data = client.get(ME).data
        assert data['consent_required'] is True and data['onboarding_required'] is False

    def test_not_onboarded(self):
        _, client = _account()
        data = client.get(ME).data
        assert data['consent_required'] is False and data['onboarding_required'] is True

    @pytest.mark.parametrize('kinds, version, required', [
        (['terms'], '2.0', True),
        (['age_18'], '2.0', True),
        (['terms', 'age_18'], '1.0', True),
        (['terms', 'age_18'], '2.0', False),
    ])
    def test_needs_both_records_of_the_current_version(self, kinds, version, required):
        profile, client = _account(consent_accepted_at=timezone.now())
        for kind in kinds:
            ConsentRecord.objects.create(user=profile, kind=kind, policy_version=version)
        assert client.get(ME).data['consent_required'] is required

    def test_new_version_asks_again_and_keeps_the_old_records(self, settings):
        profile, client = _account(consent_accepted_at=timezone.now())
        client.post(CONSENT, AGREE, format='json')
        settings.CONSENT_POLICY_VERSION = '3.0'
        assert client.get(ME).data['consent_required'] is True
        response = client.post(CONSENT, {**AGREE, 'consent_policy_version': '3.0'}, format='json')
        assert response.data['consent_required'] is False
        assert len(_records(profile)) == 4

    def test_register_stays_as_it_was_and_then_needs_consent(self):
        response = APIClient().post('/api/v1/auth/register/', {
            'id': 'newid', 'password': 'Secur3P@ssw0rd!', 'consent_accepted': True}, format='json')
        assert response.status_code == 201
        assert response.data['user']['consent_required'] is True


@pytest.mark.django_db
class TestConsentEndpoint:
    def _old(self):
        return _account(consent_accepted_at=timezone.now() - timezone.timedelta(days=30),
                        consent_policy_version='1.0')

    @pytest.mark.parametrize('change, detail', BAD_BODIES)
    def test_refused(self, change, detail):
        profile, client = self._old()
        body = {k: v for k, v in {**AGREE, **change}.items() if v is not None}
        response = client.post(CONSENT, body, format='json')
        assert (response.status_code, response.data['detail']) == (400, detail)
        assert _records(profile) == []
        profile.refresh_from_db()
        assert profile.consent_policy_version == '1.0'

    def test_records_then_is_idempotent(self):
        profile, client = self._old()
        before = profile.consent_accepted_at
        response = client.post(CONSENT, AGREE, format='json')
        assert response.status_code == 200 and response.data['consent_required'] is False
        profile.refresh_from_db()
        first = profile.consent_accepted_at
        assert first > before and profile.consent_policy_version == '2.0'

        assert client.post(CONSENT, AGREE, format='json').status_code == 200
        profile.refresh_from_db()
        assert profile.consent_accepted_at == first
        assert _records(profile) == BOTH

    def test_onboarding_required(self):
        profile, client = _account()
        response = client.post(CONSENT, AGREE, format='json')
        assert (response.status_code, response.data['detail']) == (409, 'onboarding_required')
        assert _records(profile) == []

    def test_anonymous(self):
        assert APIClient().post(CONSENT, AGREE, format='json').status_code == 401
