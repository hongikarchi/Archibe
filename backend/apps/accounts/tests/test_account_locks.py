"""Account deletion against requests that run at the same time.

Two real connections, so PostgreSQL only (TEST_ON_POSTGRES=1); the helpers and their
rules are those of apps/messaging/tests/test_block_races.py.
"""
import os

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.deletion import delete_account
from apps.accounts.models import ConsentRecord, UserProfile
from apps.messaging import services
from apps.messaging.models import Conversation, Message
from apps.messaging.tests.conftest import client_for, make_user
from apps.messaging.tests.test_block_races import held_open
from apps.recommendation.models import SessionEvent
from tests.database import ON_POSTGRES

pytestmark = [
    pytest.mark.skipif(os.environ.get(ON_POSTGRES) != '1', reason='needs PostgreSQL locks'),
    pytest.mark.django_db(transaction=True),
]


@pytest.fixture(autouse=True)
def _on(settings):
    settings.MESSAGING_ENABLED = True
    settings.FOLLOW_ENABLED = True
    settings.WORKS_R2_ENABLED = False
    settings.AVATAR_R2_ENABLED = False


def _pair():
    leaver, peer = make_user('leaver')[1], make_user('peer')[1]
    conv, _ = services.open_conversation(leaver, peer)
    return leaver, peer, conv


def test_a_message_sent_during_the_deletion_is_refused():
    leaver, peer, conv = _pair()
    client = client_for(peer.user)
    url = f'/api/v1/conversations/{conv.pk}/messages/'
    with held_open() as start:
        delete_account(leaver)
        other = start(lambda: client.post(url, {'body': 'hi'}, format='json').status_code)
        assert other.waits()
    assert other.answer() == 403
    assert Message.objects.count() == 0


def test_deletion_waits_for_the_leavers_own_message():
    """The send holds the conversation and only then needs the profile: no deadlock."""
    leaver, _, conv = _pair()
    with held_open() as start:
        Conversation.objects.select_for_update().get(pk=conv.pk)
        other = start(lambda: delete_account(leaver))
        assert other.waits()
        Message.objects.create(conversation=conv, sender=leaver, body='last words')
    other.answer()
    assert Message.objects.get().sender_id is None
    assert not UserProfile.objects.filter(pk=leaver.pk).exists()


def test_no_conversation_is_opened_with_a_leaving_account():
    leaver, peer = make_user('leaver')[1], make_user('peer')[1]
    with held_open() as start:
        # delete_account reloads the row, so `leaver` still carries its pk afterwards
        stale = UserProfile.objects.get(pk=leaver.pk)
        delete_account(leaver)
        other = start(lambda: services.open_conversation(peer, stale))
        assert other.waits()
    assert other.answer() == (None, False)
    assert Conversation.objects.count() == 0


def test_nothing_new_can_be_attached_while_deleting():
    leaver = make_user('leaver')[1]
    stale = UserProfile.objects.get(pk=leaver.pk)

    def attach():
        try:
            with transaction.atomic():
                SessionEvent.objects.create(user=stale, event_type='image_load')
        except IntegrityError:
            return 'refused'
        return 'attached'

    with held_open() as start:
        delete_account(leaver)
        other = start(attach)
        assert other.waits()
    assert other.answer() == 'refused'
    assert SessionEvent.objects.count() == 0


def test_two_consents_at_once_write_one_pair_of_records():
    profile = make_user('leaver')[1]
    UserProfile.objects.filter(pk=profile.pk).update(consent_accepted_at=timezone.now())
    client = client_for(profile.user)
    body = {'consent_accepted': True, 'age_confirmed': True, 'consent_policy_version': '2.0'}
    with held_open() as start:
        assert client.post('/api/v1/auth/consent/', body, format='json').status_code == 200
        other = start(lambda: client.post('/api/v1/auth/consent/', body, format='json').status_code)
        assert other.waits()
    assert other.answer() == 200
    assert ConsentRecord.objects.count() == 2
