"""GET /api/v1/users/{id}/ without an account: only the business-card fields."""
from unittest.mock import patch

import pytest
from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import PersonalityProfile, UserProfile
from apps.recommendation.models import Project
from apps.social.models import ArchitectFollow, UserFollow

THUMBS = 'apps.recommendation.engine.get_building_thumbnails'


@pytest.fixture(autouse=True)
def _no_thumbnails():
    with patch(THUMBS, return_value=[]):
        yield


def _profile(name, **fields):
    user = User.objects.create_user(username=name)
    return UserProfile.objects.create(user=user, display_name=name, **fields)


def _client(profile=None):
    client = APIClient()
    if profile is not None:
        client.force_authenticate(profile.user)
    return client


@pytest.fixture
def owner(db):
    """A profile with every field filled, followed and following, one board of each kind."""
    owner = _profile(
        'owner', handle='owner_h', avatar_url='https://cdn.example.com/a.webp',
        role='Designer', onboarding_role='architect', affiliation='SNU',
        bio='private bio', mbti='INTJ', external_links={'email': 'owner@example.com'},
        persona_summary={'persona_type': 'x'}, consent_accepted_at=timezone.now(),
    )
    other = _profile('other')
    UserFollow.objects.create(follower=other, following=owner)
    UserFollow.objects.create(follower=owner, following=other)
    ArchitectFollow.objects.create(follower=owner, architect_id='arch_000001')
    PersonalityProfile.objects.create(
        user=owner, axis_1=0.1, axis_2=0.2, axis_3=0.3, axis_4=0.4, axis_5=0.5,
        type_code='CLON', discovery_opt_in=True,
    )
    Project.objects.create(user=owner, name='public', visibility='public')
    Project.objects.create(user=owner, name='private', visibility='private')
    Project.objects.create(user=owner, name='temp', visibility='public', is_temp=True)
    return owner


def _get(owner, viewer=None):
    response = _client(viewer).get(f'/api/v1/users/{owner.user.id}/')
    assert response.status_code == 200
    return response.json()


def _assert_logged_out(data, owner):
    assert data['user_id'] == owner.user.id
    assert data['display_name'] == 'owner'
    assert data['handle'] == 'owner_h'
    assert data['avatar_url'] == 'https://cdn.example.com/a.webp'
    assert (data['role'], data['onboarding_role'], data['affiliation']) == ('Designer', 'architect', 'SNU')
    assert data['personality'] == {'type_code': 'CLON'}
    assert [b['name'] for b in data['boards']['items']] == ['public']
    assert data['boards']['total_count'] == 1

    assert data['bio'] == ''
    assert data['mbti'] == ''
    assert data['external_links'] == {}
    assert data['persona_summary'] == {}
    assert data['follower_count'] == 0
    assert data['following_count'] == 0
    assert data['saved_studios_count'] == 0


def _assert_full(data):
    assert data['bio'] == 'private bio'
    assert data['mbti'] == 'INTJ'
    assert data['external_links'] == {'email': 'owner@example.com'}
    assert data['persona_summary'] == {'persona_type': 'x'}
    assert data['follower_count'] == 1
    assert data['following_count'] == 1
    assert data['saved_studios_count'] == 1
    assert data['personality'] == {
        'axis_1': 0.1, 'axis_2': 0.2, 'axis_3': 0.3, 'axis_4': 0.4, 'axis_5': 0.5,
        'type_code': 'CLON',
    }


@pytest.mark.django_db
class TestLoggedOutProfile:
    def test_only_the_approved_fields_carry_values(self, owner):
        data = _get(owner)
        _assert_logged_out(data, owner)
        assert set(data) == set(_get(owner, _profile('viewer')))

    def test_opted_out_hides_the_type(self, owner):
        PersonalityProfile.objects.filter(user=owner).update(discovery_opt_in=False)
        assert _get(owner)['personality'] is None

    def test_logged_in_other_user_gets_everything(self, owner):
        data = _get(owner, _profile('viewer'))
        _assert_full(data)
        assert [b['name'] for b in data['boards']['items']] == ['public']

    def test_cache_keeps_logged_out_and_logged_in_apart(self, owner):
        viewer = _profile('viewer')
        _assert_logged_out(_get(owner), owner)
        _assert_full(_get(owner, viewer))
        _assert_logged_out(_get(owner), owner)
        _assert_full(_get(owner, viewer))

    def test_account_without_profile_never_shares_the_logged_out_entry(self, owner):
        client = APIClient()
        client.force_authenticate(User.objects.create_user(username='noprofile'))
        url = f'/api/v1/users/{owner.user.id}/'
        _assert_logged_out(_get(owner), owner)
        _assert_full(client.get(url).json())
        _assert_logged_out(_get(owner), owner)


@pytest.mark.django_db
class TestHiddenProfiles:
    def test_deactivated_account_is_404_for_everyone(self, owner):
        viewer = _profile('viewer')
        url = f'/api/v1/users/{owner.user.id}/'
        # Cached before the deactivation: the check runs before the cache read.
        _get(owner)
        _get(owner, viewer)
        User.objects.filter(pk=owner.user.pk).update(is_active=False)
        assert _client().get(url).status_code == 404
        assert _client(viewer).get(url).status_code == 404
        assert _client(viewer).get(f'{url}projects/').status_code == 404

    def test_no_consent_is_404_only_without_an_account(self, owner):
        url = f'/api/v1/users/{owner.user.id}/'
        _get(owner)
        UserProfile.objects.filter(pk=owner.pk).update(consent_accepted_at=None)
        assert _client().get(url).status_code == 404
        assert _get(owner, _profile('viewer'))['display_name'] == 'owner'

    def test_guest_without_consent_still_sees_themselves(self, db):
        guest = _profile('guest', is_guest=True, consent_accepted_at=None)
        assert _get(guest, guest)['user_id'] == guest.user.id
        assert _client().get(f'/api/v1/users/{guest.user.id}/').status_code == 404


@pytest.mark.django_db
class TestLoggedOutLimits:
    def test_logged_out_reads_are_limited_per_address(self, owner):
        url = f'/api/v1/users/{owner.user.id}/'
        client = _client()
        codes = [client.get(url, REMOTE_ADDR='10.0.0.1').status_code for _ in range(61)]
        assert codes == [200] * 60 + [429]
        assert client.get(url, REMOTE_ADDR='10.0.0.2').status_code == 200

    def test_logged_in_reads_are_not_limited(self, owner):
        client = _client(_profile('viewer'))
        url = f'/api/v1/users/{owner.user.id}/'
        assert {client.get(url).status_code for _ in range(61)} == {200}

    @pytest.mark.parametrize('page, served', [('999999999999999999999', 1000), ('1001', 1000), ('-5', 1)])
    def test_boards_page_is_clamped(self, owner, page, served):
        response = _client().get(f'/api/v1/users/{owner.user.id}/?boards_page={page}&boards_page_size=999')
        assert response.status_code == 200
        assert (response.json()['boards']['page'], response.json()['boards']['page_size']) == (served, 50)


@pytest.mark.django_db
class TestLoginRequired:
    PROJECT_PATHS = ('', 'reactors/', 'recommendations/', 'recommended_architects/')

    def test_board_endpoints_refuse_logged_out_callers(self, owner):
        board = Project.objects.get(user=owner, name='public')
        urls = [f'/api/v1/projects/{board.pk}/{path}' for path in self.PROJECT_PATHS]
        urls.append(f'/api/v1/users/{owner.user.id}/projects/')
        viewer = _client(_profile('viewer'))
        for url in urls:
            # Signed-in first, so a cached payload exists when the logged-out call comes.
            assert viewer.get(url).status_code == 200, url
            assert _client().get(url).status_code == 401, url
