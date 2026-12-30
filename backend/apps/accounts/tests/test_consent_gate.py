"""Every endpoint that sends user data to an outside AI requires the current consent."""
import uuid

import pytest
from django.contrib.auth.models import User
from rest_framework.response import Response
from rest_framework.test import APIClient

from apps.accounts.consent import record_consent
from apps.accounts.models import ConsentRecord, UserProfile
from apps.recommendation.models import Project

pytestmark = [pytest.mark.django_db, pytest.mark.real_consent]

BLOCKED = {'detail': 'consent_required'}
URLS = [
    '/api/v1/taste/recognize/',
    '/api/v1/analysis/sessions/',
    '/api/v1/projects/{project}/report/generate/',
    '/api/v1/projects/{project}/report/generate-image/',
    '/api/v1/works/presign/',
    '/api/v1/works/',
]


@pytest.fixture(autouse=True)
def _no_session_work(monkeypatch):
    """Past the gate, session creation reads the buildings DB (absent here)."""
    monkeypatch.setattr(
        'apps.recommendation.services.session_service.create_session',
        lambda *args: Response({}, status=201))


@pytest.fixture
def me():
    user = User.objects.create_user(username='me', email='me@example.com')
    return UserProfile.objects.create(user=user, display_name='me', handle='me')


def _post(profile, url):
    client = APIClient()
    client.force_authenticate(profile.user)
    project = Project.objects.filter(user=profile).first()
    project_id = project.project_id if project else uuid.uuid4()
    return client.post(url.format(project=project_id), {}, format='json')


def _blocked(response):
    return response.status_code == 403 and response.json() == BLOCKED


@pytest.mark.parametrize('url', URLS)
class TestGate:
    def test_refused_without_consent(self, me, url):
        Project.objects.create(user=me, name='b')
        assert _blocked(_post(me, url))

    def test_refused_with_only_one_record(self, me, url, settings):
        ConsentRecord.objects.create(
            user=me, kind='terms', policy_version=settings.CONSENT_POLICY_VERSION)
        assert _blocked(_post(me, url))

    def test_refused_with_an_older_version(self, me, url):
        for kind in ConsentRecord.KINDS:
            ConsentRecord.objects.create(user=me, kind=kind, policy_version='1.0')
        assert _blocked(_post(me, url))

    def test_passes_with_consent(self, me, url):
        record_consent(me)
        response = _post(me, url)
        assert not _blocked(response)
        assert response.status_code not in (401, 403)

    def test_anonymous_is_still_401(self, url):
        response = APIClient().post(url.format(project=uuid.uuid4()), {}, format='json')
        assert response.status_code == 401


def test_listing_works_needs_no_consent(me):
    client = APIClient()
    client.force_authenticate(me.user)
    assert client.get('/api/v1/works/').status_code == 200
