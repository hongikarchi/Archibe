"""
test_contest_interested.py -- people interested in a contest (issue #417, D10).
"""
from datetime import timedelta

import pytest
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.accounts.models import PersonalityProfile, UserProfile
from apps.contests.models import Contest, ContestInterest
from apps.messaging.models import Block

VECTOR = [0.5, -0.5, 0.25, -0.25, 1.0]


def _url(pk):
    return f'/api/v1/contests/{pk}/interested/'


def _make(title='C', days=10, **kwargs):
    defaults = dict(
        title=title,
        organizer='Org',
        source_url='https://example.com/',
        submission_deadline=timezone.now() + timedelta(days=days),
        status=Contest.STATUS_PUBLISHED,
    )
    defaults.update(kwargs)
    return Contest.objects.create(**defaults)


def _assess(profile, opt_in=True):
    PersonalityProfile.objects.create(
        user=profile, type_code='CLON', discovery_opt_in=opt_in,
        **{f'axis_{i}': v for i, v in enumerate(VECTOR, 1)},
    )


def _person(contest, name, *, assessed=True, opt_in=True, active=True):
    user = User.objects.create(username=name, email=f'{name}@example.com', is_active=active)
    profile = UserProfile.objects.create(user=user, display_name=name.capitalize())
    if assessed:
        _assess(profile, opt_in)
    ContestInterest.objects.create(user=profile, contest=contest)
    return profile


def _names(response):
    assert response.status_code == 200
    return [r['display_name'] for r in response.data['results']]


@pytest.fixture(autouse=True)
def _clear_throttle_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.mark.django_db
class TestInterested:
    def test_exact_response(self, auth_client_a):
        c = _make()
        dana = _person(c, 'dana')
        r = auth_client_a.get(_url(c.id))
        assert r.status_code == 200
        assert r.json() == {'results': [{
            'user_id': dana.user_id,
            'display_name': 'Dana',
            'avatar_url': None,
            'type_code': 'CLON',
            'vector': VECTOR,
        }]}

    def test_avatar_url(self, auth_client_a):
        c = _make()
        dana = _person(c, 'dana')
        dana.avatar_url = 'https://example.com/a.png'
        dana.save(update_fields=['avatar_url'])
        r = auth_client_a.get(_url(c.id))
        assert r.data['results'][0]['avatar_url'] == 'https://example.com/a.png'

    def test_user_id_is_django_user_id(self, auth_client_a):
        c = _make()
        user = User.objects.create(id=9001, username='dana', email='dana@example.com')
        profile = UserProfile.objects.create(user=user, display_name='Dana')
        _assess(profile)
        ContestInterest.objects.create(user=profile, contest=c)
        assert profile.pk != user.id
        assert auth_client_a.get(_url(c.id)).data['results'][0]['user_id'] == 9001

    @pytest.mark.parametrize('left_out', [
        {'opt_in': False}, {'assessed': False}, {'active': False},
    ])
    def test_left_out(self, auth_client_a, left_out):
        c = _make()
        _person(c, 'dana')
        _person(c, 'erin', **left_out)
        assert _names(auth_client_a.get(_url(c.id))) == ['Dana']

    def test_requester_left_out(self, auth_client_a, user_a):
        _, me = user_a
        _assess(me)
        c = _make()
        ContestInterest.objects.create(user=me, contest=c)
        _person(c, 'dana')
        assert _names(auth_client_a.get(_url(c.id))) == ['Dana']

    @pytest.mark.parametrize('i_block', [True, False])
    def test_blocked_either_way_read_fresh(self, auth_client_a, user_a, i_block):
        _, me = user_a
        c = _make()
        dana = _person(c, 'dana')
        _person(c, 'erin')
        assert _names(auth_client_a.get(_url(c.id))) == ['Erin', 'Dana']
        blocker, blocked = (me, dana) if i_block else (dana, me)
        Block.objects.create(blocker=blocker, blocked=blocked)
        assert _names(auth_client_a.get(_url(c.id))) == ['Erin']

    @pytest.mark.parametrize('st', [Contest.STATUS_HIDDEN, Contest.STATUS_PENDING])
    def test_404_on_unpublished(self, auth_client_a, st):
        c = _make(status=st)
        _person(c, 'dana')
        assert auth_client_a.get(_url(c.id)).status_code == 404

    def test_404_missing(self, auth_client_a):
        assert auth_client_a.get(_url(999999)).status_code == 404

    def test_401_anonymous(self, anon_client):
        assert anon_client.get(_url(_make().id)).status_code == 401

    def test_403_without_profile(self, auth_client_a, user_a):
        _, me = user_a
        c = _make()
        _person(c, 'dana')
        me.delete()
        r = auth_client_a.get(_url(c.id))
        assert r.status_code == 403
        assert r.data == {'detail': 'Profile not found.'}

    def test_requester_needs_no_assessment(self, auth_client_a, user_a):
        _, me = user_a
        assert not PersonalityProfile.objects.filter(user=me).exists()
        c = _make()
        _person(c, 'dana')
        assert _names(auth_client_a.get(_url(c.id))) == ['Dana']

    def test_nobody(self, auth_client_a):
        r = auth_client_a.get(_url(_make().id))
        assert r.status_code == 200
        assert r.data == {'results': []}

    def test_other_contest_not_included(self, auth_client_a):
        c = _make('one')
        _person(c, 'dana')
        _person(_make('two'), 'erin')
        assert _names(auth_client_a.get(_url(c.id))) == ['Dana']

    def test_open_after_deadline(self, auth_client_a):
        c = _make(days=-3)
        _person(c, 'dana')
        assert _names(auth_client_a.get(_url(c.id))) == ['Dana']

    def test_newest_interest_first_then_id(self, auth_client_a):
        c = _make()
        now = timezone.now()
        for name, age in (('dana', 1), ('erin', 3), ('finn', 2), ('gail', 2)):
            profile = _person(c, name)
            ContestInterest.objects.filter(user=profile).update(
                created_at=now - timedelta(hours=age))
        assert _names(auth_client_a.get(_url(c.id))) == ['Dana', 'Gail', 'Finn', 'Erin']

    def test_cap_50(self, auth_client_a):
        c = _make()
        for i in range(55):
            _person(c, f'p{i}')
        names = _names(auth_client_a.get(_url(c.id)))
        assert len(names) == 50
        assert names[0] == 'P54'
        assert names[-1] == 'P5'

    def test_query_count_constant(self, auth_client_a):
        c = _make()
        _person(c, 'dana')
        auth_client_a.get(_url(c.id))  # warm the auth user cache
        with CaptureQueriesContext(connection) as few:
            auth_client_a.get(_url(c.id))
        for i in range(10):
            _person(c, f'p{i}')
        with CaptureQueriesContext(connection) as many:
            assert len(auth_client_a.get(_url(c.id)).data['results']) == 11
        # requester profile, contest, blocks, people
        assert len(few) == len(many) == 4

    def test_throttle(self, auth_client_a):
        c = _make()
        codes = [auth_client_a.get(_url(c.id)).status_code for _ in range(61)]
        assert codes[:60] == [200] * 60
        assert codes[-1] == 429

    def test_no_email_in_body(self, auth_client_a):
        c = _make()
        _person(c, 'dana')
        body = auth_client_a.get(_url(c.id)).content.decode()
        assert 'Dana' in body
        assert '@' not in body
        assert 'example.com' not in body
