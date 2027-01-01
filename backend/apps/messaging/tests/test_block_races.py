"""Block, follow and opening a conversation for one pair at the same time (#506).

Two real connections, so PostgreSQL only. No test leans on timing: one side is held open
in a transaction, and the other runs until it has ended or the server says it waits for
a lock. LIMIT only ends a run that would hang.
"""
import os
import time
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import contextmanager

import pytest
from django.db import connection, connections, transaction
from django.utils import timezone

from apps.accounts.models import UserProfile
from apps.messaging import services
from apps.messaging.models import Block, Conversation
from apps.social import services as social_services
from apps.social.models import UserFollow
from tests.database import ON_POSTGRES

from .conftest import client_for

pytestmark = [
    pytest.mark.skipif(os.environ.get(ON_POSTGRES) != '1', reason='needs PostgreSQL locks'),
    pytest.mark.django_db(transaction=True),
]

LIMIT = 10  # seconds


# -- Two connections ----------------------------------------------------------

class Other:
    """A request running on a connection of its own."""

    def __init__(self, pool, call):
        self._pid = Future()
        self._answer = pool.submit(self._run, call)

    def _run(self, call):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('lock_timeout', %s, false), pg_backend_pid()",
                               [f'{LIMIT}s'])
                self._pid.set_result(cursor.fetchone()[1])
            return call()
        finally:
            with connection.cursor() as cursor:
                cursor.execute('RESET lock_timeout')
            connections.close_all()

    def waits(self):
        """True once it waits for a lock, False once it has ended without waiting."""
        pid = self._pid.result(LIMIT)
        end = time.monotonic() + LIMIT
        while not self._answer.done():
            with connection.cursor() as cursor:
                cursor.execute('SELECT cardinality(pg_blocking_pids(%s))', [pid])
                if cursor.fetchone()[0]:
                    return True
            assert time.monotonic() < end, 'neither ended nor waiting for a lock'
            time.sleep(0.01)
        return False

    def answer(self):
        return self._answer.result(2 * LIMIT)


@contextmanager
def held_open():
    """A transaction here that is still open, and `start(call)` for the other connection.

    It commits before the other thread is joined, so the other side is always let go.
    """
    with ThreadPoolExecutor(1) as pool, transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SELECT set_config('lock_timeout', %s, true)", [f'{LIMIT}s'])
        yield lambda call: Other(pool, call)


def overlap(first, second):
    """`second` runs while `first` is done but not committed. Both answers."""
    with held_open() as start:
        first_answer = first()
        other = start(second)
        other.waits()
    return first_answer, other.answer()


def on_other_connection(call):
    """Run `call` to its end, committed, while the caller is in the middle of something."""
    with ThreadPoolExecutor(1) as pool:
        return Other(pool, call).answer()


# -- The three actions --------------------------------------------------------

def block(who, whom):
    return client_for(who[0]).post(f'/api/v1/users/{whom[0].id}/block/')


def follow(who, whom):
    return client_for(who[0]).post(f'/api/v1/users/{whom[0].id}/follow/')


def open_room(who, whom):
    return client_for(who[0]).post(
        '/api/v1/conversations/', {'peer_user_id': whom[0].id}, format='json')


def lock(profile, **kwargs):
    UserProfile.objects.select_for_update(no_key=True, **kwargs).get(pk=profile.pk)


def assert_only_blocked():
    assert Block.objects.count() == 1
    assert not UserFollow.objects.exists()
    assert not Conversation.objects.filter(closed_at__isnull=True).exists()


@pytest.fixture(params=['actor_blocks', 'target_blocks'])
def sides(request, alice, bob):
    """(blocker, blocked). Alice is always the one who follows or opens the room."""
    return (alice, bob) if request.param == 'actor_blocks' else (bob, alice)


@pytest.fixture(params=['no_room', 'open_room', 'closed_room'])
def room(request, alice, bob):
    """Alice follows Bob, with each state their room can be in beforehand."""
    UserFollow.objects.create(follower=alice[1], following=bob[1])
    if request.param != 'no_room':
        lo, hi = services.pair(alice[1], bob[1])
        Conversation.objects.create(
            user_a=lo, user_b=hi,
            closed_at=timezone.now() if request.param == 'closed_room' else None)
    return request.param


# -- Follow and block ---------------------------------------------------------

def test_block_arrives_while_a_follow_is_open(alice, bob, sides):
    followed, blocked = overlap(lambda: follow(alice, bob), lambda: block(*sides))
    assert (followed.status_code, blocked.status_code) == (201, 201)
    assert_only_blocked()


def test_follow_arrives_while_a_block_is_open(alice, bob, sides):
    blocked, followed = overlap(lambda: block(*sides), lambda: follow(alice, bob))
    assert blocked.status_code == 201
    assert followed.status_code == 400 and followed.data == {'detail': 'unavailable'}
    assert_only_blocked()


def test_block_lands_between_the_follow_check_and_the_write(alice, bob, sides, monkeypatch):
    checked = social_services.can_follow
    blocks = []

    def check_then_block(me, target):
        allowed = checked(me, target)
        if not blocks:
            blocks.append(on_other_connection(lambda: block(*sides)))
        return allowed

    monkeypatch.setattr(social_services, 'can_follow', check_then_block)
    followed = follow(alice, bob)
    assert blocks[0].status_code == 201
    assert followed.status_code == 400 and followed.data == {'detail': 'unavailable'}
    assert_only_blocked()


# -- Opening a room and block -------------------------------------------------

def test_block_arrives_while_a_room_is_being_opened(alice, bob, sides, room):
    opened, blocked = overlap(lambda: open_room(alice, bob), lambda: block(*sides))
    assert opened.status_code == (201 if room == 'no_room' else 200)
    assert blocked.status_code == 201
    assert_only_blocked()


def test_room_is_opened_while_a_block_is_open(alice, bob, sides, room):
    blocked, opened = overlap(lambda: block(*sides), lambda: open_room(alice, bob))
    assert blocked.status_code == 201
    assert opened.status_code == 403 and opened.data == {'detail': 'not_allowed'}
    assert_only_blocked()


def test_block_lands_between_the_room_check_and_the_write(alice, bob, sides, room, monkeypatch):
    open_conversation = services.open_conversation
    blocks = []

    def block_then_open(*args, **kwargs):
        blocks.append(on_other_connection(lambda: block(*sides)))
        return open_conversation(*args, **kwargs)

    monkeypatch.setattr(services, 'open_conversation', block_then_open)
    opened = open_room(alice, bob)
    assert blocks[0].status_code == 201
    assert opened.status_code == 403 and opened.data == {'detail': 'not_allowed'}
    assert_only_blocked()


# -- The locks themselves -----------------------------------------------------

@pytest.mark.parametrize('action', [block, follow, open_room])
@pytest.mark.parametrize('lower_acts', [True, False])
def test_the_lower_profile_is_locked_first(alice, bob, action, lower_acts):
    """One order everywhere, whoever acts: two of these can never wait for each other."""
    lower, higher = sorted((alice, bob), key=lambda person: person[1].pk)
    actor, target = (lower, higher) if lower_acts else (higher, lower)
    if action is open_room:
        UserFollow.objects.create(follower=actor[1], following=target[1])
    with held_open() as start:
        lock(lower[1])
        other = start(lambda: action(actor, target))
        assert other.waits()
        lock(higher[1], nowait=True)  # fails if the waiting side holds it already
    assert other.answer().status_code == 201


@pytest.mark.parametrize('action', [block, follow, open_room])
def test_rows_that_point_to_the_profile_do_not_wait(alice, bob, carol, action):
    """Somebody else's new follow, message and so on only needs the profile to stay."""
    if action is open_room:
        UserFollow.objects.create(follower=alice[1], following=bob[1])
    with held_open() as start:
        assert action(alice, bob).status_code == 201
        other = start(lambda: UserFollow.objects.create(follower=carol[1], following=bob[1]))
        assert not other.waits()
    other.answer()
