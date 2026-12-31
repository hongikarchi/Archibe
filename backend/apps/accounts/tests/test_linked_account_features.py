"""AI features and uploads need a linked account; reading does not."""
from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth.models import User
from rest_framework.test import APIClient

from apps.accounts.models import UserProfile
from apps.profiles.models import Office
from apps.recommendation.models import Project

VERIFY = {'detail': 'verify_required', 'reason': 'guest_not_allowed'}


def _client(username, is_guest):
    user = User.objects.create_user(username=username, password='x')
    profile = UserProfile.objects.create(user=user, display_name=username, handle=username, is_guest=is_guest)
    client = APIClient()
    client.force_authenticate(user)
    return client, profile


def _board(profile):
    return Project.objects.create(user=profile, name='Board', liked_ids=['bld_000001'])


@pytest.fixture
def paid(settings):
    settings.REPORT_IMAGE_ENABLED = True
    with patch('apps.recommendation.services.generate_persona_report') as report, \
            patch('apps.recommendation.services.generate_persona_image') as image, \
            patch('apps.recommendation.services.build_image_report_from_facts', return_value={'x': 1}), \
            patch('apps.recommendation.views.taste_start.recognize_tags') as tags, \
            patch('apps.works.views._process_work') as work:
        report.return_value = image.return_value = None
        yield report, image, tags, work


@pytest.mark.django_db
@pytest.mark.parametrize('regenerate', [False, True])
def test_unlinked_account_starts_nothing_paid(paid, regenerate):
    client, profile = _client('unlinked', True)
    pk = _board(profile).project_id
    for path, body in [
        (f'/api/v1/projects/{pk}/report/generate/', {'regenerate': regenerate}),
        (f'/api/v1/projects/{pk}/report/generate-image/', {'regenerate': regenerate}),
        ('/api/v1/taste/recognize/', {'text': 'quiet concrete house'}),
        ('/api/v1/works/presign/', {'files': []}),
        ('/api/v1/works/', {'title': 'A'}),
    ]:
        res = client.post(path, body, format='json')
        assert (res.status_code, res.json()) == (403, VERIFY), path
    assert not any(m.called for m in paid)


@pytest.mark.django_db
def test_unlinked_account_still_reads():
    client, profile = _client('unlinked', True)
    assert client.get('/api/v1/works/').status_code == 200
    assert client.get(f'/api/v1/projects/{_board(profile).project_id}/').status_code == 200


@pytest.mark.django_db
def test_linked_account_reaches_the_paid_calls(paid):
    client, profile = _client('linked', False)
    pk = _board(profile).project_id
    client.post(f'/api/v1/projects/{pk}/report/generate/', {}, format='json')
    client.post(f'/api/v1/projects/{pk}/report/generate-image/', {}, format='json')
    assert paid[0].call_count == paid[1].call_count == 1
    assert client.post('/api/v1/works/', {'title': 'A'}, format='json').status_code == 400


@pytest.mark.django_db
def test_naver_sign_in_is_off():
    reply = MagicMock(status_code=200)
    reply.json.return_value = {'response': {'id': 'some-id', 'nickname': 'zz'}}
    with patch('apps.accounts.views.auth.requests.get', return_value=reply):
        res = APIClient().post('/api/v1/auth/social/naver/', {'access_token': 'made-up'}, format='json')
    assert res.status_code == 404
    assert not UserProfile.objects.exists()


@pytest.mark.django_db
def test_account_without_profile_is_refused():
    client = APIClient()
    client.force_authenticate(User.objects.create_user(username='bare', password='x'))
    res = client.post('/api/v1/taste/recognize/', {'text': 'quiet concrete house'}, format='json')
    assert (res.status_code, res.json()) == (403, VERIFY)


@pytest.mark.django_db
def test_office_claim_needs_a_linked_account():
    office = Office.objects.create(name='Office')
    path = f'/api/v1/offices/{office.office_id}/claim/'
    for name, is_guest, status in [('unlinked', True, 403), ('linked', False, 200)]:
        client, _ = _client(name, is_guest)
        assert client.post(path, {'proof_text': 'I work here.'}, format='json').status_code == status


@pytest.mark.django_db
@pytest.mark.parametrize('links,status', [
    ({f'k{i}': '' for i in range(10)}, 200),
    ({f'k{i}': '' for i in range(11)}, 400),
    ({'k' * 41: ''}, 400),
])
def test_external_links_have_a_size(links, status):
    client, _ = _client('linked', False)
    assert client.patch('/api/v1/users/me/', {'external_links': links}, format='json').status_code == status
